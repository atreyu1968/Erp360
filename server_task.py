"""Unattended foreground entry point for Windows Task Scheduler or a service manager."""
import argparse
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path
import admin

LOG_NAME=re.compile(r'server-\d{8}T\d{6}Z-\d{6}\.log')
LOG_KEEP=30

def prune_logs(folder,keep=LOG_KEEP):
    # Only finished, exactly named logs; ignore active, unrelated and linked files.
    files=sorted(p for p in folder.iterdir() if LOG_NAME.fullmatch(p.name) and not p.is_symlink() and p.is_file())
    for old in files[:-keep]:old.unlink()

RUN_NAME=re.compile(r'server-(\d{8}T\d{6}Z-\d{6})\.(log|running)')
EXIT_LINE=re.compile(rb'ERP360 salida: (-?\d{1,10})')

def history(root,occupied=None,limit=30):
    """Summarize bounded log evidence, never return log messages or paths."""
    if type(limit) is not int or not 1<=limit<=100:raise ValueError('Límite: 1–100')
    folder=Path(root)/'logs'
    if folder.is_symlink():raise RuntimeError('Carpeta de registros inválida')
    entries=[]
    if folder.is_dir():
        for p in folder.iterdir():
            match=RUN_NAME.fullmatch(p.name)
            if not match or p.is_symlink() or not p.is_file():continue
            try:started=datetime.datetime.strptime(match[1],'%Y%m%dT%H%M%SZ-%f').replace(tzinfo=datetime.timezone.utc)
            except ValueError:continue
            entries.append((started,p,match[2]))
    total=len(entries)
    recent=[]
    for started,p,kind in sorted(entries,key=lambda x:(x[0],x[2]),reverse=True)[:limit]:
        item={'started_utc':started.isoformat(),'state':'unknown','exit_code':None}
        if kind=='running':
            item['state']='unconfirmed_exit' if occupied is False else 'open_or_interrupted'
        else:
            try:
                # Read only a bounded tail, never load a potentially enormous log.
                with p.open('rb') as stream:
                    stream.seek(max(0,p.stat().st_size-4096))
                    lines=stream.read(4096).splitlines()
                match=EXIT_LINE.fullmatch(lines[-1]) if lines else None
                if match:
                    code=int(match[1])
                    item['exit_code']=code
                    item['state']='completed' if code==0 else 'failed'
                else:item['state']='missing_exit_marker'
            except OSError:item['state']='unreadable'
        recent.append(item)
    return {'total_matching_logs':total,'examined':len(recent),'recent':recent,
            'counts':{key:sum(i['state']==key for i in recent) for key in
                      ('completed','failed','unconfirmed_exit','open_or_interrupted','missing_exit_marker','unreadable')},
            'scope':'unattended-and-service-log-evidence',
            'limitations':'No acredita causa, duración, integridad de datos ni identidad de proceso. Los registros abiertos no prueban un cierre inesperado.'}

def main():
    parser=argparse.ArgumentParser(description='ERP360 servidor autónomo con registro local')
    parser.add_argument('--target',type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument('--service-managed',action='store_true',help='Canal privado de parada del servicio Windows')
    args=parser.parse_args()
    root=args.target.expanduser().resolve()
    folder=root/'logs'
    folder.mkdir(parents=True,exist_ok=True)
    if folder.is_symlink():raise RuntimeError('Carpeta de registros inválida')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ-%f')
    final=folder/('server-'+stamp+'.log')
    path=final.with_suffix('.running')
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as log:
        print('ERP360 inicio autónomo UTC '+stamp,file=log,flush=True)
        try:
            cfg=admin.network(root)
            if args.service_managed and cfg['host']=='0.0.0.0' and not admin.tls_config(root):
                raise ValueError('El servicio LAN requiere HTTPS configurado.')
            cmd=admin.command(root,'start','--managed' if args.service_managed else '--unattended','--host',cfg['host'],'--port',cfg['port'],*admin.tls_args(root))
            rc=subprocess.run(cmd,cwd=root,stdin=None if args.service_managed else subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONUNBUFFERED':'1'}).returncode
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
            print('Error de arranque: '+str(e),file=log,flush=True)
            rc=1
        print('ERP360 salida: '+str(rc),file=log,flush=True)
    if final.exists() or final.is_symlink():raise RuntimeError('Registro final ya existe')
    os.replace(path,final)
    try:prune_logs(folder)
    except OSError as e:print('No se pudo aplicar conservación de registros: '+str(e),file=sys.stderr)
    return rc

if __name__=='__main__':raise SystemExit(main())
