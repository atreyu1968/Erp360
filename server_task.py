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

def main():
    parser=argparse.ArgumentParser(description='ERP360 servidor autónomo con registro local')
    parser.add_argument('--target',type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument('--service-managed',action='store_true',help='Canal privado de parada del servicio Windows')
    args=parser.parse_args()
    root=args.target.expanduser().resolve()
    cfg=admin.network(root)
    folder=root/'logs'
    folder.mkdir(parents=True,exist_ok=True)
    if folder.is_symlink():raise RuntimeError('Carpeta de registros inválida')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ-%f')
    final=folder/('server-'+stamp+'.log')
    path=final.with_suffix('.running')
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as log:
        print('ERP360 inicio autónomo UTC '+stamp,file=log,flush=True)
        if args.service_managed and cfg['host']=='0.0.0.0' and not admin.tls_config(root):
            print('El servicio LAN requiere HTTPS configurado.',file=log,flush=True)
            rc=1
            cmd=None
        else:
            cmd=admin.command(root,'start','--managed' if args.service_managed else '--unattended','--host',cfg['host'],'--port',cfg['port'],*admin.tls_args(root))
        try:
            if cmd is not None:
                rc=subprocess.run(cmd,cwd=root,stdin=None if args.service_managed else subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONUNBUFFERED':'1'}).returncode
        except OSError as e:
            print('Error de arranque: '+str(e),file=log,flush=True)
            rc=1
        print('ERP360 salida: '+str(rc),file=log,flush=True)
    if final.exists() or final.is_symlink():raise RuntimeError('Registro final ya existe')
    os.replace(path,final)
    try:prune_logs(folder)
    except OSError as e:print('No se pudo aplicar conservación de registros: '+str(e),file=sys.stderr)
    return rc

if __name__=='__main__':raise SystemExit(main())
