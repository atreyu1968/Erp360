"""Explicit native Windows service build/registration; no automatic ACL changes."""
import argparse
import hashlib
import json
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

def configuration_checks(root, values, arguments, state, task_present=None):
    """Fixed-field configuration assessment; not an effective ACL evaluation."""
    root=Path(root).resolve()
    expected=[str(root/'ERP360Service.exe'),service_name(root),str(root)]
    def same_path(a,b):
        return os.path.normcase(os.path.abspath(a))==os.path.normcase(os.path.abspath(b))
    valid_args=(len(arguments)==4 and same_path(arguments[0],expected[0])
                and arguments[1]==expected[1] and same_path(arguments[2],expected[2])
                and os.path.isabs(arguments[3]))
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
    from windows_task import task_name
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
    task=subprocess.run(['schtasks.exe','/Query','/TN',task_name(root)],capture_output=True,timeout=15)
    task_present=True if task.returncode==0 else None
    return configuration_checks(root,values,arguments,state,task_present)

def main():
    parser=argparse.ArgumentParser(description='ERP360 servicio nativo Windows (experimental)')
    parser.add_argument('action',choices=['build','register','status','start','stop','remove','diagnose'])
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--python',type=Path,default=Path(sys.executable))
    parser.add_argument('--confirm',action='store_true')
    a=parser.parse_args()
    try:
        if os.name!='nt':raise RuntimeError('Solo disponible en Windows')
        root=a.target.expanduser().resolve()
        deploy.active(root)
        name=service_name(root)
        if a.action=='diagnose':print(json.dumps(diagnose(root),ensure_ascii=True,indent=2))
        elif a.action=='status':subprocess.run(['sc.exe','query',name],check=True)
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
