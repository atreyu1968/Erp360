"""Install using a private full CPython runtime and a local wheelhouse."""
import argparse
import os
import shutil
import sqlite3
import subprocess
import sys
import uuid
from pathlib import Path

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--target',type=Path,required=True)
    a=parser.parse_args()
    if sys.version_info[:3]!=(3,14,11) or sqlite3.sqlite_version!='3.55.0':
        raise RuntimeError('Runtime de laboratorio no verificado')
    source=Path(__file__).resolve().parent
    target=a.target.resolve()
    if not (source/'runtime'/'python.exe').is_file() or not (source/'wheels').is_dir():
        raise RuntimeError('Paquete autónomo incompleto')
    runtime=target/'runtimes'/('python314-'+uuid.uuid4().hex)
    runtime.parent.mkdir(parents=True,exist_ok=True)
    shutil.copytree(source/'runtime',runtime)
    python=runtime/'python.exe'
    env={**os.environ,'ERP360_OFFLINE_WHEELS':str(source/'wheels'),'PYTHONIOENCODING':'utf-8'}
    subprocess.run([str(python),'-I','-c','import tkinter,sqlite3,venv,sys; assert sys.version_info[:3]==(3,14,11) and sqlite3.sqlite_version=='3.55.0''],check=True,env=env)
    subprocess.run([str(python),'-I',str(source/'deploy.py'),'install','--target',str(target)],check=True,env=env)
    # Keep every runtime referenced by a versioned virtual environment. The
    # distribution can be uninstalled without removing those runtimes.
    pointer=target/'runtime-path.txt'
    tmp=target/('runtime-path-'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(str(python)+'\n',encoding='utf-8')
    os.replace(tmp,pointer)
    print('Entorno autónomo instalado:',python,flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
