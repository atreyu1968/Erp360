"""Install using a private full CPython runtime and a local wheelhouse."""
import argparse
import os
import json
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
    if not (source/'windows-cp314-security.lock').is_file():
        raise RuntimeError('Falta el bloqueo de dependencias del laboratorio')
    # Validate wheel bytes before copying a new runtime or changing target state.
    subprocess.run([sys.executable,'-I',str(source/'dependency_lock.py'),
        '--lock',str(source/'windows-cp314-security.lock'),'--wheelhouse',str(source/'wheels')],check=True,timeout=180)
    active_path=target/'active.json'
    previous=json.loads(active_path.read_text(encoding='utf-8')) if active_path.is_file() else None
    runtime=target/'runtimes'/('python314-'+uuid.uuid4().hex)
    runtime.parent.mkdir(parents=True,exist_ok=True)
    shutil.copytree(source/'runtime',runtime)
    python=runtime/'python.exe'
    env={**os.environ,'ERP360_OFFLINE_WHEELS':str(source/'wheels'),'PYTHONIOENCODING':'utf-8'}
    subprocess.run([str(python),'-I','-c',"import tkinter,sqlite3,venv,sys; assert sys.version_info[:3]==(3,14,11) and sqlite3.sqlite_version=='3.55.0'"],check=True,env=env)
    subprocess.run([str(python),'-I',str(source/'deploy.py'),'install','--target',str(target)],check=True,env=env)
    active=json.loads(active_path.read_text(encoding='utf-8'))
    if active.get('version')!='0.11.0-beta.3-lab.5' or active.get('schema')!=112 or (previous and previous.get('release')==active.get('release')):
        raise RuntimeError('No se activó la nueva versión de laboratorio')
    release=target/'releases'/active['release']
    active_python=release/'.venv'/'Scripts'/'python.exe'
    subprocess.run([str(active_python),'-I','-c',"import sys,sqlite3,pip; assert sys.version_info[:3]==(3,14,11) and sqlite3.sqlite_version=='3.55.0' and pip.__version__=='26.3.1'"],check=True,env=env)
    # Keep every runtime referenced by a versioned virtual environment. The
    # distribution can be uninstalled without removing those runtimes.
    pointer=target/'runtime-path.txt'
    tmp=target/('runtime-path-'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(str(python)+'\n',encoding='utf-8')
    os.replace(tmp,pointer)
    print('Entorno autónomo instalado:',python,flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
