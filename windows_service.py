"""Explicit native Windows service build/registration; no automatic ACL changes."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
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

def command_matches(root,arguments):
    """Identify this installation's SCM command, never resolve relative paths."""
    root=Path(root).resolve()
    expected=[str(root/'ERP360Service.exe'),service_name(root),str(root)]
    def same_path(a,b):
        return os.path.isabs(a) and os.path.normcase(os.path.normpath(a))==os.path.normcase(os.path.normpath(b))
    return (len(arguments)==4 and all(isinstance(a,str) for a in arguments)
            and same_path(arguments[0],expected[0]) and arguments[1]==expected[1]
            and same_path(arguments[2],expected[2]) and os.path.isabs(arguments[3]))

def registered_command_matches(root):
    """Check identity independently of task scheduling, ACLs and HTTP health."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Services'+'\\'+service_name(root)) as key:
        raw=winreg.QueryValueEx(key,'ImagePath')[0]
    return command_matches(root,windows_arguments(raw))

def configuration_checks(root, values, arguments, state, task_present=None):
    """Fixed-field configuration assessment; not an effective ACL evaluation."""
    root=Path(root).resolve()
    valid_args=command_matches(root,arguments)
    account=values.get('ObjectName','')
    local_service=isinstance(account,str) and account.casefold() in ('nt authority\\localservice','nt authority\\local service','localservice')
    automatic=values.get('Start')==2 and values.get('DelayedAutoStart')==1
    binary_exists=(root/'ERP360Service.exe').is_file()
    interpreter_exists=valid_args and Path(arguments[3]).is_file()
    return {'registered':True,'scm_state':state,'local_service_account':local_service,
            'delayed_automatic_start':automatic,'expected_command':valid_args,
            'service_binary_present':binary_exists,'interpreter_present':bool(interpreter_exists),
            'logon_task_present':task_present,
            'configuration_matches':bool(local_service and automatic and valid_args and binary_exists and interpreter_exists),
            'acl_review_required':True,'http_health_verified':False,
            'commercial_clearance':False}

def windows_arguments(raw):
    import ctypes
    from ctypes import wintypes
    if not isinstance(raw,str) or not raw.strip():return []
    parse=ctypes.windll.shell32.CommandLineToArgvW
    parse.argtypes=[wintypes.LPCWSTR,ctypes.POINTER(ctypes.c_int)]
    parse.restype=ctypes.POINTER(wintypes.LPWSTR)
    free=ctypes.windll.kernel32.LocalFree
    free.argtypes=[wintypes.HLOCAL];free.restype=wintypes.HLOCAL
    count=ctypes.c_int()
    args=parse(raw,ctypes.byref(count))
    if not args:raise OSError('No se pudo interpretar ImagePath')
    try:return [args[i] for i in range(count.value)]
    finally:free(ctypes.cast(args,wintypes.HLOCAL))

def scm_state(name):
    import ctypes
    from ctypes import wintypes
    class Status(ctypes.Structure):
        _fields_=[(key,wintypes.DWORD) for key in ('type','state','accepted','win32_exit','service_exit','checkpoint','wait_hint')]
    api=ctypes.WinDLL('advapi32',use_last_error=True)
    api.OpenSCManagerW.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR,wintypes.DWORD]
    api.OpenSCManagerW.restype=wintypes.HANDLE
    api.OpenServiceW.argtypes=[wintypes.HANDLE,wintypes.LPCWSTR,wintypes.DWORD]
    api.OpenServiceW.restype=wintypes.HANDLE
    api.QueryServiceStatus.argtypes=[wintypes.HANDLE,ctypes.POINTER(Status)]
    api.QueryServiceStatus.restype=wintypes.BOOL
    api.CloseServiceHandle.argtypes=[wintypes.HANDLE]
    api.CloseServiceHandle.restype=wintypes.BOOL
    manager=api.OpenSCManagerW(None,None,1)
    if not manager:raise ctypes.WinError(ctypes.get_last_error())
    try:
        service=api.OpenServiceW(manager,name,4)
        if not service:
            error=ctypes.get_last_error()
            if error==1060:return 'not_registered'
            raise ctypes.WinError(error)
        try:
            status=Status()
            if not api.QueryServiceStatus(service,ctypes.byref(status)):raise ctypes.WinError(ctypes.get_last_error())
            return {1:'stopped',2:'start_pending',3:'stop_pending',4:'running',5:'continue_pending',6:'pause_pending',7:'paused'}.get(status.state,'unknown')
        finally:api.CloseServiceHandle(service)
    finally:api.CloseServiceHandle(manager)

def diagnose(root):
    """Query service configuration and state, without changing SCM or ACL."""
    import winreg
    root=Path(root).resolve()
    name=service_name(root)
    state=scm_state(name)
    if state=='not_registered':
        return {'registered':False,'scm_state':state,'acl_review_required':True,'commercial_clearance':False}
    values={}
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'SYSTEM\CurrentControlSet\Services'+'\\'+name) as key:
        for field in ('ImagePath','ObjectName','Start','DelayedAutoStart'):
            try:values[field]=winreg.QueryValueEx(key,field)[0]
            except FileNotFoundError:pass
    arguments=windows_arguments(values.get('ImagePath',''))
    # Task Scheduler query failure does not prove absence (permissions, etc.).
    task_present=logon_task_present(root)
    return configuration_checks(root,values,arguments,state,task_present)

def logon_task_present(root):
    from windows_task import task_name
    task=subprocess.run(['schtasks.exe','/Query','/TN',task_name(root)],capture_output=True,timeout=15)
    return True if task.returncode==0 else None

def require_task_review(root,acknowledged):
    if logon_task_present(root) is True:
        raise RuntimeError('Existe una tarea de inicio de sesión; retírala antes de usar el servicio')
    if not acknowledged:
        raise RuntimeError('No se puede confirmar ausencia de tareas: revisa el Programador y usa --ack-task-review')

def check_server_config(root):
    from admin import network,tls_config,tls_args
    cfg=network(root)
    if cfg['host']=='0.0.0.0' and not tls_config(root):
        raise RuntimeError('El servicio LAN requiere HTTPS configurado')
    tls_args(root)

def wait_state(name,wanted,timeout,query=scm_state,clock=time.monotonic,pause=time.sleep):
    deadline=clock()+timeout
    while True:
        state=query(name)
        if state==wanted:return
        if state in ('not_registered','unknown') and wanted!='not_registered':
            raise RuntimeError('Estado del servicio no disponible: '+state)
        if wanted=='running' and state=='stopped':
            raise RuntimeError('El servicio se ha detenido durante el arranque; consulta los registros')
        if clock()>=deadline:
            raise TimeoutError('No se confirmó el estado '+wanted+'; no se fuerza el proceso')
        pause(min(1,max(0,deadline-clock())))

def wait_unlocked(root,timeout=30):
    deadline=time.monotonic()+timeout
    while True:
        try:
            with deploy.locked(root):return
        except RuntimeError:
            if time.monotonic()>=deadline:
                raise TimeoutError('SCM detenido pero instalación ocupada; no realizar mantenimiento')
            time.sleep(1)

def manage_service(root,action,python,ack_task_review=False):
    """Explicit local operation; no process termination or recovery policy changes."""
    name=service_name(root)
    state=scm_state(name)
    if action=='register':
        if state!='not_registered':raise RuntimeError('Ya existe un servicio; no se sustituye')
        require_task_review(root,ack_task_review)
        check_server_config(root)
        with deploy.locked(root):
            subprocess.run(registration(root,python),check=True,timeout=30)
        print('Servicio registrado; revisa permisos antes de iniciar.',flush=True)
    elif action=='start':
        if state!='stopped':raise RuntimeError('Solo se puede iniciar un servicio detenido')
        report=diagnose(root)
        if not report.get('configuration_matches'):raise RuntimeError('Configuración del servicio no válida; consulta el diagnóstico')
        require_task_review(root,ack_task_review)
        check_server_config(root)
        # Release maintenance lock before SCM launches the worker, which acquires it.
        with deploy.locked(root):pass
        subprocess.run(['sc.exe','start',name],check=True,timeout=60)
        wait_state(name,'running',90)
        print('SCM en ejecución; comprobar respuesta HTTPS y bloqueo antes de utilizar ERP360.',flush=True)
    elif action=='stop':
        if state not in ('stopped','running','paused','stop_pending'):
            raise RuntimeError('Estado no admite parada controlada: '+state)
        if not registered_command_matches(root):
            raise RuntimeError('Identidad del comando no coincide; revisar manualmente el servicio')
        if state=='stopped':
            wait_unlocked(root)
        elif state in ('running','paused','stop_pending'):
            if state!='stop_pending':subprocess.run(['sc.exe','stop',name],check=True,timeout=60)
            wait_state(name,'stopped',480)
            wait_unlocked(root)
        print('SCM detenido y bloqueo libre en el instante de comprobación.',flush=True)
    elif action=='remove':
        if state!='stopped':raise RuntimeError('Detén el servicio y comprueba su estado antes de retirarlo')
        with deploy.locked(root):
            if scm_state(name)!='stopped':raise RuntimeError('El estado del servicio ha cambiado')
            if not registered_command_matches(root):
                raise RuntimeError('Identidad del comando no coincide; revisar manualmente el servicio')
            subprocess.run(['sc.exe','delete',name],check=True,timeout=30)
        print('Retirada solicitada; comprobar que desaparece de SCM. Datos conservados.',flush=True)
    else:raise ValueError('Acción no admitida')

def main():
    parser=argparse.ArgumentParser(description='ERP360 servicio nativo Windows (experimental)')
    parser.add_argument('action',choices=['build','register','status','start','stop','remove','diagnose'])
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--python',type=Path,default=Path(sys.executable))
    parser.add_argument('--confirm',action='store_true')
    parser.add_argument('--ack-task-review',action='store_true',help='Confirma revisión manual del Programador de tareas')
    a=parser.parse_args()
    try:
        if os.name!='nt':raise RuntimeError('Solo disponible en Windows')
        root=a.target.expanduser().resolve()
        deploy.active(root)
        name=service_name(root)
        if a.action=='diagnose':print(json.dumps(diagnose(root),ensure_ascii=True,indent=2))
        elif a.action=='status':subprocess.run(['sc.exe','query',name],check=True)
        elif not a.confirm:raise RuntimeError('Se requiere confirmación explícita')
        elif (root/'portable.json').is_file():raise RuntimeError('Portable no admite servicios Windows')
        elif a.action=='build':
            with deploy.locked(root):
                if scm_state(name)!='not_registered':raise RuntimeError('Retira el servicio antes de compilar')
                print(build(root),flush=True)
        else:manage_service(root,a.action,a.python,a.ack_task_review)
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print('ERP360:',e,file=sys.stderr);return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
