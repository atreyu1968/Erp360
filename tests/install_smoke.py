"""Exercise installation and upgrade in a disposable directory on Windows/Linux."""
import json, os, sqlite3, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from deploy import locked, database

def run(script,action,target,check=True):
    return subprocess.run([sys.executable,str(script),action,'--target',str(target)],check=check,cwd=ROOT)
with tempfile.TemporaryDirectory(prefix='erp360-install-') as tmp:
    target=Path(tmp)/'ERP360 con espacios'
    run(ROOT/'deploy.py','install',target)
    active=target/'active.json'
    first=json.loads(active.read_text(encoding='utf-8'))
    release=target/'releases'/first['release']
    python=release/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    assert python.is_file()
    assert not list(release.glob('update_*.py')), 'Experimental updater leaked into installation'
    assert not (target/'update-ui-lab.json').exists()
    assert not database(target).exists()
    env={**os.environ,'ERP_DB':str(database(target))}
    subprocess.run([str(python),'-c',"import app; app.init(); c=app.sqlite3.connect(app.DB); c.execute(\"INSERT INTO companies(name,tax_id,region) VALUES('Conservar','X','IGIC')\"); c.commit(); c.close()"],cwd=release,env=env,check=True)
    with locked(target):
        assert run(ROOT/'deploy.py','install',target,False).returncode!=0
    run(ROOT/'deploy.py','install',target)
    second=json.loads(active.read_text(encoding='utf-8'))
    assert first['release']!=second['release']
    assert release.is_dir()
    with sqlite3.connect(database(target)) as c:
        assert c.execute('SELECT name FROM companies').fetchone()[0]=='Conservar'
    c.close()
    assert list((target/'backups').glob('*.sqlite3'))
    run(target/'deploy.py','check',target)
    run(target/'deploy.py','backup',target)
    backup=sorted((target/'backups').glob('*.sqlite3'))[-1]
    recovered=Path(tmp)/'Recuperación verificada'/'erp.sqlite3'
    def recover(source,output,check=True):
        return subprocess.run([sys.executable,str(target/'deploy.py'),'recover','--target',str(target),'--source',str(source),'--output',str(output)],check=check,cwd=ROOT)
    recover(backup,recovered)
    with sqlite3.connect(recovered) as c:
        assert c.execute('SELECT name FROM companies').fetchone()[0]=='Conservar'
        assert c.execute('PRAGMA user_version').fetchone()[0]==second['schema']
    c.close()
    original=recovered.read_bytes()
    assert recover(backup,recovered,False).returncode!=0
    assert recovered.read_bytes()==original
    assert recover(backup,database(target),False).returncode!=0
    assert recover(database(target),Path(tmp)/'live-copy.sqlite3',False).returncode!=0
    incompatible=Path(tmp)/'old.sqlite3'
    with sqlite3.connect(incompatible) as c:
        c.execute('PRAGMA user_version=1')
    c.close()
    assert recover(incompatible,Path(tmp)/'incompatible.sqlite3',False).returncode!=0
    assert not (Path(tmp)/'incompatible.sqlite3').exists()
    with locked(target):
        assert recover(backup,Path(tmp)/'locked.sqlite3',False).returncode!=0
    assert not (Path(tmp)/'locked.sqlite3').exists()
    with sqlite3.connect(database(target)) as c:
        assert c.execute('SELECT name FROM companies').fetchone()[0]=='Conservar'
    c.close()
    # Restore a real ERP backup into a second clean installation. The original
    # installation and the recovery source must remain unchanged.
    replacement=Path(tmp)/'ERP360 servidor sustituto'
    run(ROOT/'deploy.py','install',replacement)
    assert not database(replacement).exists()
    source_bytes=backup.read_bytes()
    transfer=[sys.executable,str(replacement/'deploy.py'),'restore-new','--target',str(replacement),'--source',str(backup)]
    assert subprocess.run(transfer,check=False,cwd=ROOT).returncode!=0
    assert not database(replacement).exists()
    subprocess.run(transfer+['--confirm-restore'],check=True,cwd=ROOT)
    run(replacement/'deploy.py','check',replacement)
    from contextlib import closing
    with closing(sqlite3.connect(database(replacement))) as c:
        assert c.execute('SELECT name FROM companies').fetchone()[0]=='Conservar'
        assert c.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM hr_portal_sessions').fetchone()[0]==0
    assert backup.read_bytes()==source_bytes
    assert subprocess.run(transfer+['--confirm-restore'],check=False,cwd=ROOT).returncode!=0
    assert not (replacement/'server-config.json').exists()
    assert not (replacement/'tls-config.json').exists()
    # Policy is disabled until the administrator explicitly enables it.
    from deploy import backup_due, policy, active as active_release
    from datetime import datetime, timezone, timedelta
    rel,meta=active_release(target)
    assert policy(target)=={'interval_hours':0,'keep':14}
    assert backup_due(target,rel,meta,policy(target)) is None
    cmd=[sys.executable,str(target/'deploy.py'),'backup-policy','--target',str(target)]
    subprocess.run(cmd+['--interval-hours','24','--keep','2'],check=True,cwd=ROOT)
    assert policy(target)=={'interval_hours':24,'keep':2}
    assert subprocess.run(cmd+['--keep','1'],check=False,cwd=ROOT).returncode!=0
    assert policy(target)['keep']==2
    now=datetime(2025,1,1,tzinfo=timezone.utc)
    manual=set((target/'backups').glob('*.sqlite3'))
    first_auto=backup_due(target,rel,meta,policy(target),now)
    assert first_auto.is_file()
    assert backup_due(target,rel,meta,policy(target),now+timedelta(hours=1)) is None
    other=first_auto.parent/'manual-protegida.sqlite3'
    other.write_bytes(b'protected')
    second_auto=backup_due(target,rel,meta,policy(target),now+timedelta(days=1))
    third_auto=backup_due(target,rel,meta,policy(target),now+timedelta(days=2))
    assert not first_auto.exists() and second_auto.is_file() and third_auto.is_file()
    assert other.read_bytes()==b'protected'
    assert all(p.is_file() for p in manual)
    subprocess.run(cmd+['--interval-hours','0'],check=True,cwd=ROOT)
    assert backup_due(target,rel,meta,policy(target),now+timedelta(days=3)) is None
    # Restore a known backup, keep the current data in a separate preventive
    # snapshot, and use that snapshot to reverse the restore.
    from contextlib import closing
    with closing(sqlite3.connect(database(target))) as c:
        c.execute("UPDATE companies SET name='Cambio posterior'")
        c.commit()
    def restore(source,confirm=True,check=True):
        cmd=[sys.executable,str(target/'deploy.py'),'restore','--target',str(target),'--source',str(source)]
        if confirm:cmd.append('--confirm-restore')
        return subprocess.run(cmd,check=check,cwd=ROOT)
    def company_name(path):
        with closing(sqlite3.connect(path)) as c:return c.execute('SELECT name FROM companies').fetchone()[0]
    prior=set((target/'backups').glob('*.sqlite3'))
    assert restore(backup,False,False).returncode!=0
    assert restore(incompatible,True,False).returncode!=0
    assert restore(database(target),True,False).returncode!=0
    with locked(target):
        assert restore(backup,True,False).returncode!=0
    assert company_name(database(target))=='Cambio posterior'
    assert set((target/'backups').glob('*.sqlite3'))==prior
    restore(backup)
    assert company_name(database(target))=='Conservar'
    preventive=set((target/'backups').glob('*.sqlite3'))-prior
    assert len(preventive)==1
    old=preventive.pop()
    assert company_name(old)=='Cambio posterior'
    with closing(sqlite3.connect(database(target))) as c:
        assert c.execute('SELECT COUNT(*) FROM sessions').fetchone()[0]==0
        assert c.execute('SELECT COUNT(*) FROM hr_portal_sessions').fetchone()[0]==0
    restore(old)
    assert company_name(database(target))=='Cambio posterior'
    run(target/'deploy.py','check',target)
    # The installed GUI controller can be exercised without a display.
    import admin
    assert (target/'admin.py').is_file() and (target/'ADMINISTRAR_WINDOWS.bat').is_file()
    info=admin.status(target)
    assert info['schema']==112 and info['database_exists'] and not info['occupied']
    assert info['policy']['interval_hours']==0
    diagnostic=admin.diagnostic_snapshot(target)
    assert diagnostic['schema']==112 and diagnostic['database_exists']
    assert diagnostic['runtime_audit_available'] and diagnostic['installation_inventory_present']
    assert diagnostic['free_disk_bytes']>=0
    assert diagnostic['network_mode']=='local' and diagnostic['tls_configured'] is False
    assert diagnostic['manual_or_preupdate_backups']>=1
    assert str(target) not in json.dumps(diagnostic)
    report_path=target/'diagnostic-test.json'
    admin.export_diagnostic(report_path,diagnostic)
    assert json.loads(report_path.read_text(encoding='utf-8'))==diagnostic
    try:admin.export_diagnostic(report_path,diagnostic)
    except FileExistsError:pass
    else:raise AssertionError('Se sobrescribió un informe')
    report_path.unlink()
    audit_cmd=admin.command(target,'runtime-audit')
    audit=subprocess.run(audit_cmd,check=True,capture_output=True,text=True,cwd=ROOT)
    assert json.loads(audit.stdout)['environment_ok']
    with locked(target):
        assert admin.status(target)['occupied']
        assert admin.diagnostic_snapshot(target)['maintenance_lock_occupied']
    cmd=admin.command(target,'check')
    assert cmd==[sys.executable,str(target.resolve()/'deploy.py'),'check','--target',str(target.resolve())]
    subprocess.run(cmd,check=True,cwd=ROOT)
    try:admin.command(target,'unknown')
    except ValueError:pass
    else:raise AssertionError('Acción desconocida aceptada')
    # Real managed HTTP process, using a local ephemeral port and private stdin.
    import socket,time
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    admin.save_network(target,'127.0.0.1',port)
    assert admin.network(target)=={'host':'127.0.0.1','port':port}
    with locked(target):
        try:admin.save_network(target,'127.0.0.1',8000)
        except RuntimeError:pass
        else:raise AssertionError('Configuración con bloqueo aceptada')
    with subprocess.Popen(admin.command(target,'start','--managed','--host','127.0.0.1','--port',port),cwd=target,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT,encoding='utf-8') as server:
        try:
            deadline=time.monotonic()+45
            while not admin.probe(port) and server.poll() is None and time.monotonic()<deadline:time.sleep(.25)
            assert server.poll() is None and admin.probe(port)
            assert admin.status(target)['occupied']
        finally:
            if server.poll() is None:
                server.stdin.write('STOP\n');server.stdin.flush();server.stdin.close()
                server.wait(timeout=45)
        assert server.returncode==0
    assert not admin.status(target)['occupied']
    assert not admin.probe(port)
    # Autonomous process has no stdin controller and leaves a persistent log.
    assert (target/'server_task.py').is_file() and (target/'SERVIDOR_WINDOWS.bat').is_file()
    assert run(target/'deploy.py','stop-unattended',target,False).returncode!=0
    with subprocess.Popen([sys.executable,str(target/'server_task.py'),'--target',str(target)],cwd=target,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT) as server:
        try:
            deadline=time.monotonic()+45
            while not admin.probe(port) and server.poll() is None and time.monotonic()<deadline:time.sleep(.25)
            assert server.poll() is None and admin.probe(port)
            state=target/'server-state.json'
            assert state.is_file()
            # A request bearing another launch token must be ignored.
            (target/'server-stop.json').write_text(json.dumps({'token':'0'*64}),encoding='utf-8')
            time.sleep(.6)
            assert server.poll() is None and admin.probe(port)
        finally:
            if server.poll() is None:
                run(target/'deploy.py','stop-unattended',target)
                server.wait(timeout=45)
        assert server.returncode==0
    assert not admin.status(target)['occupied'] and not admin.probe(port)
    assert not (target/'server-state.json').exists()
    assert not (target/'server-stop.json').exists()
    logs=list((target/'logs').glob('server-*.log'))
    assert len(logs)==1 and 'ERP360 salida: 0' in logs[0].read_text(encoding='utf-8')
    history_report=subprocess.run(admin.command(target,'server-history'),cwd=target,check=True,capture_output=True,text=True)
    history_data=json.loads(history_report.stdout)
    assert history_data['counts']['completed']==1
    assert history_data['recent'][0]['exit_code']==0
    assert str(target) not in history_report.stdout
    # Task definition is tested without registering persistent jobs on CI.
    import windows_task,server_task,xml.etree.ElementTree as ET
    assert (target/'windows_task.py').is_file()
    ns={'t':windows_task.NS}
    definition=ET.fromstring(windows_task.task_xml(target,'S-1-5-21-1-2-3-1001',sys.executable))
    assert definition.findtext('t:Principals/t:Principal/t:LogonType',namespaces=ns)=='InteractiveToken'
    assert definition.findtext('t:Principals/t:Principal/t:RunLevel',namespaces=ns)=='LeastPrivilege'
    assert definition.findtext('t:Triggers/t:LogonTrigger/t:UserId',namespaces=ns)=='S-1-5-21-1-2-3-1001'
    assert definition.findtext('t:Settings/t:ExecutionTimeLimit',namespaces=ns)=='PT0S'
    assert definition.findtext('t:Actions/t:Exec/t:WorkingDirectory',namespaces=ns)==str(target.resolve())
    assert admin.command(target,'task-register','--confirm')[2:]==['register','--target',str(target.resolve()),'--confirm']
    assert windows_task.task_name(target)!=windows_task.task_name(target/'otro')
    try:windows_task.task_xml(target,'invalid',sys.executable)
    except ValueError:pass
    else:raise AssertionError('SID inválido aceptado')
    logdir=target/'logs'
    old=logdir/'server-20000101T000000Z-000001.log';old.write_text('old')
    active_log=logdir/'server-20000101T000000Z-000001.running';active_log.write_text('running')
    unrelated=logdir/'manual.log';unrelated.write_text('manual')
    server_task.prune_logs(logdir,1)
    assert not old.exists() and logs[0].is_file() and active_log.is_file() and unrelated.is_file()
    # Disposable test certificate; trust only this CA and enforce the IP SAN.
    cert=Path(tmp)/'cert.pem';key=Path(tmp)/'key.pem'
    generate="""import datetime,ipaddress,sys
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
k=rsa.generate_private_key(public_exponent=65537,key_size=2048)
n=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'ERP360 CI')])
now=datetime.datetime.now(datetime.timezone.utc)
c=x509.CertificateBuilder().subject_name(n).issuer_name(n).public_key(k.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(days=1)).not_valid_after(now+datetime.timedelta(days=1)).add_extension(x509.BasicConstraints(ca=True,path_length=None),critical=True).add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),critical=False).sign(k,hashes.SHA256())
open(sys.argv[1],'wb').write(c.public_bytes(serialization.Encoding.PEM))
open(sys.argv[2],'wb').write(k.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
"""
    subprocess.run([str(active_release(target)[0]/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')),'-c',generate,str(cert),str(key)],check=True)
    admin.save_tls(target,str(cert),str(key),'127.0.0.1',str(cert))
    tls=admin.tls_config(target)
    assert admin.server_url(target)==f'https://127.0.0.1:{port}'
    try:admin.save_tls(target,str(cert),str(cert),'127.0.0.1')
    except ValueError:pass
    else:raise AssertionError('Clave incompatible aceptada')
    assert admin.tls_config(target)==tls
    with subprocess.Popen(admin.command(target,'start','--managed','--host','127.0.0.1','--port',port,*admin.tls_args(target)),cwd=target,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT,encoding='utf-8') as server:
        try:
            deadline=time.monotonic()+45
            while not admin.probe(port,tls) and server.poll() is None and time.monotonic()<deadline:time.sleep(.25)
            assert server.poll() is None and admin.probe(port,tls)
            assert not admin.probe(port,{**tls,'hostname':'wrong.invalid'})
            assert not admin.probe(port,{**tls,'ca':''})
            assert not admin.probe(port)
            import urllib.request,ssl
            context=ssl.create_default_context(cafile=str(cert))
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=context))
            request=urllib.request.Request(admin.server_url(target)+'/api/setup',data=json.dumps({'email':'tls-test@example.org','password':'SyntheticTest123!'}).encode(),headers={'Content-Type':'application/json','x-erp-request':'1'})
            with opener.open(request,timeout=5) as response:
                assert 'Secure' in response.headers['Set-Cookie']
        finally:
            if server.poll() is None:
                server.stdin.write('STOP\n');server.stdin.flush();server.stdin.close()
                server.wait(timeout=45)
        assert server.returncode==0
    admin.save_tls(target,'','','')
    assert admin.tls_config(target) is None
    # Exercise the service worker's inherited private stop channel without SCM.
    with subprocess.Popen([sys.executable,str(target/'server_task.py'),'--target',str(target),'--service-managed'],cwd=target,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT,encoding='utf-8') as service:
        try:
            deadline=time.monotonic()+45
            while not admin.probe(port) and service.poll() is None and time.monotonic()<deadline:time.sleep(.25)
            assert service.poll() is None and admin.probe(port)
            assert admin.status(target)['occupied']
        finally:
            if service.poll() is None:
                service.stdin.write('STOP\n');service.stdin.flush();service.stdin.close()
                service.wait(timeout=45)
        assert service.returncode==0
    assert not admin.status(target)['occupied'] and not admin.probe(port)
    import windows_service
    assert (target/'ERP360Service.cs').is_file() and (target/'windows_service.py').is_file()
    assert windows_service.service_name(target)!=windows_service.service_name(target/'otro')
    if os.name=='nt':
        # Compile and inspect registration arguments, never register a CI service.
        executable=windows_service.build(target)
        assert executable.is_file()
        args=windows_service.registration(target,sys.executable)
        assert args[0:3]==['sc.exe','create',windows_service.service_name(target)]
        assert args[args.index('obj=')+1]=='NT AUTHORITY\\LocalService'
        assert args[args.index('start=')+1]=='delayed-auto'
        assert str(executable) in args[args.index('binPath=')+1]
        parsed=windows_service.windows_arguments(args[args.index('binPath=')+1])
        assert len(parsed)==4 and parsed[1]==windows_service.service_name(target)
        assert windows_service.scm_state(windows_service.service_name(target))=='not_registered'
        service_report=subprocess.run(admin.command(target,'service-diagnose'),cwd=target,check=True,capture_output=True,text=True)
        assert json.loads(service_report.stdout)['registered'] is False
    # The license controller is installed and uses the release interpreter,
    # even when the host interpreter has no cryptography package.
    assert (target/'license_store.py').is_file() and (target/'license_verify.py').is_file()
    license_status=subprocess.run(admin.command(target,'license-status'),cwd=target,check=True,capture_output=True,text=True)
    assert json.loads(license_status.stdout)=={'state':'no_trust','enforced':False}
    report=subprocess.run(admin.command(target,'license-diagnostic'),cwd=target,check=True,capture_output=True,text=True)
    data=json.loads(report.stdout)
    assert data['usage']['companies']>=1 and data['limits_defined'] is False and data['enforced'] is False
    print('Installation, HTTPS, service worker and advisory license diagnostics verified')
