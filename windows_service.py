"""Explicit native Windows service build/registration; no automatic ACL changes."""
import argparse
import hashlib
import os
import subprocess
import sys
from pathlib import Path
import deploy

def service_name(root):
    key=os.path.normcase(str(Path(root).resolve()))
    return 'ERP360Local-'+hashlib.sha256(key.encode('utf-8')).hexdigest()[:16]

def compiler():
    windows=Path(os.environ['WINDIR'])
    for family in ('Framework64','Framework'):
        p=windows/'Microsoft.NET'/family/'v4.0.30319'/'csc.exe'
        if p.is_file():return p
    raise RuntimeError('No se encuentra el compilador de .NET Framework 4.x')

def build(root):
    root=Path(root).resolve()
    source=root/'ERP360Service.cs'
    output=root/'ERP360Service.exe'
    if output.exists():raise RuntimeError('Ya existe el ejecutable; no se sobrescribe')
    subprocess.run([str(compiler()),'/nologo','/target:exe','/reference:System.ServiceProcess.dll','/out:'+str(output),str(source)],check=True)
    return output

def registration(root,python):
    root=Path(root).resolve()
    executable=root/'ERP360Service.exe'
    python=Path(python).resolve()
    if not executable.is_file() or not python.is_file():raise ValueError('Compila el servicio y selecciona un Python accesible para la cuenta del servicio')
    name=service_name(root)
    binary=subprocess.list2cmdline([str(executable),name,str(root),str(python)])
    return ['sc.exe','create',name,'binPath=',binary,'start=','delayed-auto','obj=','NT AUTHORITY\\LocalService','DisplayName=','ERP360 Local '+name[-8:]]

def main():
    parser=argparse.ArgumentParser(description='ERP360 servicio nativo Windows (experimental)')
    parser.add_argument('action',choices=['build','register','status','start','stop','remove'])
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--python',type=Path,default=Path(sys.executable))
    parser.add_argument('--confirm',action='store_true')
    a=parser.parse_args()
    try:
        if os.name!='nt':raise RuntimeError('Solo disponible en Windows')
        root=a.target.expanduser().resolve()
        deploy.active(root)
        name=service_name(root)
        if a.action=='status':subprocess.run(['sc.exe','query',name],check=True)
        elif not a.confirm:raise RuntimeError('Se requiere confirmación explícita')
        elif a.action in ('build','register','remove'):
            with deploy.locked(root):
                if a.action=='build':print(build(root),flush=True)
                elif a.action=='register':subprocess.run(registration(root,a.python),check=True)
                else:subprocess.run(['sc.exe','delete',name],check=True)
        else:
            subprocess.run(['sc.exe',a.action,name],check=True)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print('ERP360:',e,file=sys.stderr);return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
