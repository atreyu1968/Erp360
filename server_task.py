"""Unattended foreground entry point for Windows Task Scheduler or a service manager."""
import argparse
import datetime
import os
import subprocess
import sys
from pathlib import Path
import admin

def main():
    parser=argparse.ArgumentParser(description='ERP360 servidor autónomo con registro local')
    parser.add_argument('--target',type=Path,default=Path(__file__).resolve().parent)
    args=parser.parse_args()
    root=args.target.expanduser().resolve()
    cfg=admin.network(root)
    folder=root/'logs'
    folder.mkdir(parents=True,exist_ok=True)
    if folder.is_symlink():raise RuntimeError('Carpeta de registros inválida')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ-%f')
    path=folder/('server-'+stamp+'.log')
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as log:
        print('ERP360 inicio autónomo UTC '+stamp,file=log,flush=True)
        cmd=admin.command(root,'start','--unattended','--host',cfg['host'],'--port',cfg['port'])
        try:
            rc=subprocess.run(cmd,cwd=root,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'PYTHONIOENCODING':'utf-8','PYTHONUNBUFFERED':'1'}).returncode
        except OSError as e:
            print('Error de arranque: '+str(e),file=log,flush=True)
            return 1
        print('ERP360 salida: '+str(rc),file=log,flush=True)
        return rc

if __name__=='__main__':raise SystemExit(main())
