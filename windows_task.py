"""Opt-in Windows logon scheduled task; current user, no stored password or elevation."""
import argparse
import csv
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
import deploy

NS='http://schemas.microsoft.com/windows/2004/02/mit/task'
SID=re.compile(r'S-1-(?:\d+-)+\d+')
ET.register_namespace('',NS)

def task_name(root):
    key=os.path.normcase(str(Path(root).resolve()))
    return 'ERP360-Local-'+hashlib.sha256(key.encode('utf-8')).hexdigest()[:16]

def task_xml(root,sid,python):
    if not SID.fullmatch(sid):raise ValueError('SID de usuario inválido')
    root=Path(root).resolve()
    python=Path(python).resolve()
    if not python.is_file() or not (root/'server_task.py').is_file():raise ValueError('No se encuentra el intérprete o servidor instalado')
    node=ET.Element('{'+NS+'}Task',{'version':'1.4'})
    def add(parent,key,value=None,**attrs):
        x=ET.SubElement(parent,'{'+NS+'}'+key,attrs)
        if value is not None:x.text=value
        return x
    registration=add(node,'RegistrationInfo')
    add(registration,'Description','ERP360 Local: servidor al iniciar sesión; instalación '+str(root))
    triggers=add(node,'Triggers')
    trigger=add(triggers,'LogonTrigger')
    add(trigger,'Enabled','true');add(trigger,'UserId',sid);add(trigger,'Delay','PT30S')
    principals=add(node,'Principals')
    principal=add(principals,'Principal',id='ERP360User')
    add(principal,'UserId',sid);add(principal,'LogonType','InteractiveToken');add(principal,'RunLevel','LeastPrivilege')
    settings=add(node,'Settings')
    for key,value in [('MultipleInstancesPolicy','IgnoreNew'),('DisallowStartIfOnBatteries','false'),('StopIfGoingOnBatteries','false'),('AllowHardTerminate','false'),('StartWhenAvailable','true'),('Enabled','true'),('ExecutionTimeLimit','PT0S')]:
        add(settings,key,value)
    actions=add(node,'Actions',Context='ERP360User');action=add(actions,'Exec')
    add(action,'Command',str(python))
    add(action,'Arguments',subprocess.list2cmdline([str(root/'server_task.py'),'--target',str(root)]))
    add(action,'WorkingDirectory',str(root))
    return ET.tostring(node,encoding='utf-16',xml_declaration=True)

def current_sid():
    r=subprocess.run(['whoami.exe','/user','/fo','csv','/nh'],capture_output=True,check=True)
    # The SID contains ASCII only; decode the native output without depending on account name encoding.
    values=re.findall(rb'S-1-(?:\d+-)+\d+',r.stdout)
    if len(values)!=1:raise RuntimeError('No se pudo identificar la cuenta de Windows')
    return values[0].decode('ascii')

def manage(root,action,confirm=False):
    if os.name!='nt':raise RuntimeError('El Programador de tareas solo está disponible en Windows')
    root=Path(root).resolve();deploy.active(root)
    name=task_name(root)
    if action=='status':
        subprocess.run(['schtasks.exe','/Query','/TN',name],check=True)
        return
    if not confirm:raise RuntimeError('Se requiere confirmación explícita')
    with deploy.locked(root):
        if action=='register':
            from windows_service import scm_state,service_name
            if scm_state(service_name(root))!='not_registered':
                raise RuntimeError('Existe un servicio Windows; no combines ambos mecanismos de inicio')
            data=task_xml(root,current_sid(),sys.executable)
            with tempfile.TemporaryDirectory(prefix='erp360-task-') as tmp:
                xml=Path(tmp)/'task.xml';xml.write_bytes(data)
                subprocess.run(['schtasks.exe','/Create','/TN',name,'/XML',str(xml)],check=True,stdin=subprocess.DEVNULL)
            print('Inicio de sesión registrado:',name,flush=True)
        elif action=='remove':
            subprocess.run(['schtasks.exe','/Delete','/TN',name,'/F'],check=True)
            print('Inicio de sesión eliminado:',name,flush=True)
        else:raise ValueError('Acción desconocida')

def main():
    parser=argparse.ArgumentParser(description='ERP360 inicio de sesión en Windows')
    parser.add_argument('action',choices=['register','remove','status'])
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--confirm',action='store_true')
    a=parser.parse_args()
    try:manage(a.target,a.action,a.confirm)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print('ERP360:',e,file=sys.stderr);return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
