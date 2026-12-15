"""Versioned local/server installation. Run only on a trusted host."""
import argparse, contextlib, datetime, json, os, re, secrets, shutil, sqlite3, ssl, stat, subprocess, sys, tempfile, threading, time, venv
from pathlib import Path

SOURCE=Path(__file__).resolve().parent
SCHEMA=112
INSTALL_PENDING='installation.pending.json'

def write_json(path, data):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
    os.replace(tmp,path)

@contextlib.contextmanager
def locked(root):
    root.mkdir(parents=True,exist_ok=True)
    with (root/'erp360.lock').open('a+b') as f:
        f.seek(0,2)
        if f.tell()==0:f.write(b'0');f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:raise RuntimeError('ERP360 está en uso. Detén el servidor antes de instalar.')
        else:
            import fcntl
            try:fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError:raise RuntimeError('ERP360 está en uso. Detén el servidor antes de instalar.')
        try:yield
        finally:
            f.seek(0)
            if os.name=='nt':msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(f.fileno(),fcntl.LOCK_UN)

def database(root):
    return root/'data'/'erp.sqlite3'

def schema(path):
    if not path.exists():return None
    with contextlib.closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as c:
        return c.execute('PRAGMA user_version').fetchone()[0]

def snapshot(src,dest,timeout_seconds=None):
    dest.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        with contextlib.closing(sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True)) as a,contextlib.closing(sqlite3.connect(dest)) as b:
            deadline=time.monotonic()+timeout_seconds if timeout_seconds is not None else None
            def progress(status,remaining,total):
                if deadline is not None and time.monotonic()>deadline:raise TimeoutError('Tiempo de copia agotado')
            a.backup(b,pages=256,progress=progress,sleep=0.1)
            if b.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise RuntimeError('Copia no íntegra')
            if b.execute('PRAGMA foreign_key_check').fetchone():raise RuntimeError('Copia con referencias inválidas')
    except BaseException:
        dest.unlink(missing_ok=True);raise

def publish_backup(staged,dest):
    """Publish a verified, closed SQLite file without replacing an existing backup."""
    with staged.open('r+b') as f:os.fsync(f.fileno())
    if os.name=='nt':
        # Windows rename fails if the destination already exists.
        os.rename(staged,dest)
    else:
        # Atomic exclusive publication on a local filesystem supporting hard links.
        os.link(staged,dest)
        staged.unlink()

def checked_backup_folder(root,automatic=False):
    """Reject redirected managed backup directories, including Windows junctions."""
    folder=root/'backups'
    parts=[folder,folder/'automatic'] if automatic else [folder]
    for path in parts:
        # lstat also detects dangling links and Windows reparse points.
        try:
            info=path.lstat()
        except FileNotFoundError:
            path.mkdir(parents=False,exist_ok=True)
            info=path.lstat()
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400) or
                not stat.S_ISDIR(info.st_mode)):
            raise RuntimeError('La carpeta de copias debe ser un directorio local sin enlaces ni redirecciones')
    return parts[-1]

def backup(root):
    src=database(root)
    if not src.exists():return None
    root.mkdir(parents=True,exist_ok=True)
    folder=checked_backup_folder(root)
    dest=folder/('erp-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.sqlite3')
    # A process killed during snapshot leaves only a pending file, never a named backup.
    # A unique private staging directory also prevents collisions between writers.
    with tempfile.TemporaryDirectory(prefix='erp360-backup-',dir=folder) as tmp:
        staged=Path(tmp)/'copy.pending'
        snapshot(src,staged,timeout_seconds=120)
        if schema(staged)!=schema(src):raise RuntimeError('Esquema de copia incompatible')
        publish_backup(staged,dest)
    print('Copia verificada:',dest,flush=True);return dest

AUTO_NAME=re.compile(r'auto-\d{8}T\d{6}Z-\d{6}\.sqlite3')
DEFAULT_POLICY={'interval_hours':0,'keep':14}

def policy(root):
    path=root/'backup-policy.json'
    if not path.exists():return dict(DEFAULT_POLICY)
    d=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(d,dict) or set(d)!=set(DEFAULT_POLICY) or type(d['interval_hours']) is not int or type(d['keep']) is not int or not 0<=d['interval_hours']<=168 or not 2<=d['keep']<=365:
        raise RuntimeError('Política de copias inválida')
    return d

def configure_policy(root,interval,keep):
    d=policy(root)
    if interval is not None:d['interval_hours']=interval
    if keep is not None:d['keep']=keep
    if not 0<=d['interval_hours']<=168 or not 2<=d['keep']<=365:raise RuntimeError('Intervalo: 0–168 horas; conservación: 2–365 copias')
    if interval is not None or keep is not None:write_json(root/'backup-policy.json',d)
    print(json.dumps(d,ensure_ascii=False),flush=True)
    return d

def automatic_files(folder):
    return sorted(p for p in folder.iterdir() if AUTO_NAME.fullmatch(p.name) and not p.is_symlink() and p.is_file()) if folder.is_dir() else []

def backup_due(root,release,m,d,now=None):
    if not d['interval_hours']:return None
    now=now or datetime.datetime.now(datetime.timezone.utc)
    root.mkdir(parents=True,exist_ok=True)
    folder=checked_backup_folder(root,automatic=True)
    copies=automatic_files(folder)
    if copies:
        stamp=datetime.datetime.strptime(copies[-1].name[5:21],'%Y%m%dT%H%M%SZ').replace(tzinfo=datetime.timezone.utc)
        if stamp>now:raise RuntimeError('Fecha de copia automática posterior al reloj actual')
        if (now-stamp).total_seconds()<d['interval_hours']*3600:return None
    src=database(root)
    if not src.is_file():raise RuntimeError('No existe una base de datos')
    # Only a successfully verified copy is published with the automatic filename.
    dest=folder/('auto-'+now.strftime('%Y%m%dT%H%M%SZ-%f')+'.sqlite3')
    staged=dest.with_suffix('.pending')
    snapshot(src,staged,timeout_seconds=120)
    try:
        if schema(staged)!=m['schema']:raise RuntimeError('Esquema de copia automática incompatible')
        subprocess.run([str(py(release)),str(release/'integrity_report.py'),str(staged)],cwd=release,check=True,timeout=180,stdout=subprocess.DEVNULL)
        publish_backup(staged,dest)
    except BaseException:
        staged.unlink(missing_ok=True)
        raise
    # Retention affects only our automatic names, after a new successful copy.
    # Manual and pre-upgrade backups live in the parent folder and are untouched.
    copies=automatic_files(folder)
    for old in copies[:-d['keep']]:old.unlink()
    print('Copia automática verificada:',dest,flush=True)
    return dest

def automatic_loop(root,release,m,d,stop):
    while not stop.is_set():
        try:backup_due(root,release,m,d)
        except (OSError,ValueError,RuntimeError,sqlite3.Error,subprocess.SubprocessError) as e:
            print('ERP360: copia automática no completada:',e,file=sys.stderr,flush=True)
        stop.wait(60)

def recover(root,source,output):
    """Verify a recovery copy without replacing the active database."""
    release,m=active(root)
    source=source.expanduser().resolve()
    output=output.expanduser()
    if output.is_symlink():raise RuntimeError('El destino no puede ser un enlace simbólico')
    # Resolve the parent only; preserve exclusive creation of the final name.
    output=output.parent.resolve()/output.name
    live=database(root).resolve()
    if not source.is_file():raise RuntimeError('No existe la copia de origen')
    if source==live or (live.exists() and os.path.samefile(source,live)):
        raise RuntimeError('Selecciona una copia de seguridad, no la base activa')
    if output==live or output.exists() or output.is_symlink():
        raise RuntimeError('El destino debe ser un fichero nuevo, distinto de la base activa')
    if output.suffix.lower() not in ('.sqlite3','.db'):
        raise RuntimeError('El destino debe terminar en .sqlite3 o .db')
    if schema(source)!=m['schema']:
        raise RuntimeError('Esquema de copia incompatible con la versión instalada')
    # Exclusive creation by snapshot: no overwrite, even if a file appears concurrently.
    snapshot(source,output)
    try:
        if schema(output)!=m['schema']:raise RuntimeError('Esquema de recuperación incompatible')
        subprocess.run([str(py(release)),str(release/'integrity_report.py'),str(output)],cwd=release,check=True)
        subprocess.run([str(py(release)),str(release/'hr_recovery.py'),str(output)],cwd=release,check=True)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    print('Recuperación verificada en fichero independiente:',output,flush=True)
    print('Base activa intacta. No se ha realizado una sustitución automática.',flush=True)
    return output

def prepare_restored_database(release,stage):
    """Invalidate restored sessions and verify the isolated database before publication."""
    with contextlib.closing(sqlite3.connect(stage)) as c:
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('DELETE FROM sessions')
        c.execute('DELETE FROM hr_portal_sessions')
        c.commit()
        if c.execute('PRAGMA journal_mode=DELETE').fetchone()[0]!='delete':raise RuntimeError('No se pudo aislar el fichero restaurado')
    subprocess.run([str(py(release)),str(release/'integrity_report.py'),str(stage)],cwd=release,check=True)
    if any(os.path.lexists(str(stage)+suffix) for suffix in ('-wal','-shm','-journal')):
        raise RuntimeError('Persisten ficheros auxiliares de la recuperación')

def restore_new(root,source,confirm=False):
    """Recover into a freshly installed, uninitialized, local-only instance."""
    if not confirm:raise RuntimeError('La recuperación en otro equipo requiere --confirm-restore')
    release,m=active(root)
    from admin import network
    if network(root)['host']!='127.0.0.1':
        raise RuntimeError('Configura primero el nuevo equipo en modo Desktop')
    if os.path.lexists(root/'tls-config.json'):
        raise RuntimeError('Retira la configuración TLS del destino antes de recuperar')
    live=database(root)
    live.parent.mkdir(parents=False,exist_ok=True)
    info=live.parent.lstat()
    if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or
            getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400)):
        raise RuntimeError('Directorio de datos redirigido o inválido')
    def require_empty():
        if any(os.path.lexists(str(live)+suffix) for suffix in ('','-wal','-shm','-journal')):
            raise RuntimeError('El destino debe estar sin inicializar y sin ficheros auxiliares')
    require_empty()
    with tempfile.TemporaryDirectory(prefix='erp360-transfer-',dir=live.parent) as tmp:
        stage=Path(tmp)/'restored.sqlite3'
        recover(root,source,stage)
        prepare_restored_database(release,stage)
        if schema(stage)!=m['schema']:raise RuntimeError('Esquema de recuperación incompatible')
        require_empty()
        publish_backup(stage,live)
    print('Datos recuperados en el nuevo equipo. Mantén acceso local y revisa usuarios, claves, licencias y HTTPS antes de habilitar LAN.',flush=True)
    return live

def restore(root,source,confirm=False):
    """Offline, explicitly confirmed replacement; preserve the pre-restore snapshot."""
    if not confirm:raise RuntimeError('La restauración requiere --confirm-restore; se perderán cambios posteriores a la copia')
    live=database(root)
    if live.is_symlink() or not live.is_file():raise RuntimeError('Se requiere una base activa existente, no un enlace')
    release,m=active(root)
    if schema(live)!=m['schema']:raise RuntimeError('Esquema de la base activa incompatible')
    source=source.expanduser().resolve()
    # Temporary directory on the same filesystem as the active database.
    with tempfile.TemporaryDirectory(prefix='erp360-restore-',dir=live.parent) as tmp:
        stage=Path(tmp)/'restored.sqlite3'
        recover(root,source,stage)
        # Never revive authenticated sessions contained in an older backup.
        prepare_restored_database(release,stage)
        # Do not detach WAL files manually. Reject if a connection remains busy.
        with contextlib.closing(sqlite3.connect(live,timeout=2)) as c:
            if c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0]:raise RuntimeError('Base ocupada; detén todos los procesos ERP360')
            if c.execute('PRAGMA journal_mode=DELETE').fetchone()[0]!='delete':raise RuntimeError('Base activa ocupada')
        for path in (live,stage):
            if any(Path(str(path)+suffix).exists() for suffix in ('-wal','-shm','-journal')):
                raise RuntimeError('Persisten ficheros auxiliares SQLite; no se sustituirá la base')
        preventive=backup(root)
        if preventive is None:raise RuntimeError('No se pudo crear la copia preventiva')
        print('Conserva esta copia para revertir la restauración:',preventive,flush=True)
        # Single atomic replacement; if it fails, the original remains in place.
        # All checks are completed before replacing the active file.
        with stage.open('r+b') as f:os.fsync(f.fileno())
        os.replace(stage,live)
    print('Restauración completada. Inicia ERP360 y vuelve a autenticarte.',flush=True)
    return preventive

def py(release):
    # A portable release uses a private full interpreter, not a venv
    # whose pyvenv.cfg may refer to a previous absolute installation path.
    portable=release/'.runtime'/'python.exe'
    if os.name=='nt' and portable.is_file():return portable
    return release/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')

def active(root):
    if os.path.lexists(root/INSTALL_PENDING):
        raise RuntimeError('Actualización incompleta: reinstala desde una distribución de confianza antes de arrancar o mantener ERP360')
    m=json.loads((root/'active.json').read_text(encoding='utf-8'))
    name=m['release']
    if not re.fullmatch(r'[A-Za-z0-9._-]+',name) or name in ('.','..'):raise RuntimeError('Versión activa inválida')
    release=root/'releases'/name
    if not py(release).is_file():raise RuntimeError('No se encuentra el entorno activo')
    return release,m

def env_for(db,secure=False):
    return {**os.environ,'ERP_DB':str(db),'ERP_SECURE_COOKIE':'1' if secure else '0'}

def verify(release,db):
    subprocess.run([str(py(release)),'-c','import app; app.init()'],cwd=release,env=env_for(db),check=True)
    subprocess.run([str(py(release)),str(release/'integrity_report.py'),str(db)],cwd=release,check=True)

def runtime_audit(release):
    # No database access. Use the actual versioned interpreter, not host Python.
    return subprocess.run([str(py(release)),'-I',str(release/'runtime_inventory.py'),
        '--requirements',str(release/'requirements.txt')],cwd=release,
        capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180)

def atomic_install_file(target,writer):
    """Write and flush a sibling temporary file before replacing the target."""
    fd,name=tempfile.mkstemp(prefix='.erp360-install-',suffix='.pending',dir=target.parent)
    os.close(fd)
    staged=Path(name)
    try:
        writer(staged)
        with staged.open('r+b') as stream:
            os.fsync(stream.fileno())
        os.replace(staged,target)
    finally:
        staged.unlink(missing_ok=True)

def install_json(target,data):
    atomic_install_file(target,lambda staged:staged.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8'))

def publish_installation(root,source,release,version):
    """Fail closed on interruption; retry only from a trusted distribution."""
    pending=root/INSTALL_PENDING
    install_json(pending,{'release':release.name,'version':version,'schema':SCHEMA})
    # Install the marker-aware launcher FIRST. Until then, a legacy launcher
    # sees only the previous management files and previous active manifest.
    files=('deploy.py','admin.py','ADMINISTRAR_WINDOWS.bat','server_task.py',
           'SERVIDOR_WINDOWS.bat','windows_task.py','windows_service.py',
           'ERP360Service.cs','license_verify.py','license_store.py')
    for filename in files:
        atomic_install_file(root/filename,lambda staged:shutil.copy2(source/filename,staged))
    install_json(root/'active.json',{'release':release.name,'version':version,'schema':SCHEMA})
    # If interrupted even after manifest publication, retain the guard until
    # a complete reinstall. Never infer that a partially published set is safe.
    pending.unlink()

def install(root):
    if sys.version_info<(3,11):raise RuntimeError('Se requiere Python 3.11 o posterior')
    source=SOURCE
    version=re.search(r"version='([^']+)'",(source/'app.py').read_text(encoding='utf-8')).group(1)
    if schema(database(root)) is not None and schema(database(root))>SCHEMA:raise RuntimeError('No se permite instalar una versión con esquema anterior a los datos')
    root.mkdir(parents=True,exist_ok=True)
    releases=root/'releases';releases.mkdir(exist_ok=True)
    # Do not move a venv: its generated executables can contain absolute paths.
    release=releases/(version+'-'+datetime.datetime.now().strftime('%Y%m%d%H%M%S%f'))
    release.mkdir()
    publishing=False
    try:
        for path in source.glob('*.py'):
            if path.name!='deploy.py' and not path.name.lower().startswith('update_'):shutil.copy2(path,release/path.name)
        shutil.copy2(source/'requirements.txt',release/'requirements.txt')
        shutil.copytree(source/'static',release/'static')
        venv.EnvBuilder(with_pip=False).create(release/'.venv')
        wheelhouse=os.environ.get('ERP360_OFFLINE_WHEELS')
        pip_args=['--no-index','--find-links',str(Path(wheelhouse).resolve()),'--only-binary=:all:'] if wheelhouse else []
        if wheelhouse and not Path(wheelhouse).is_dir():raise RuntimeError('No se encuentra el repositorio local de dependencias')
        lock=source/'windows-cp314-security.lock'
        requirements=release/'requirements.txt'
        if lock.is_file():
            if not wheelhouse:raise RuntimeError('La distribución bloqueada exige el repositorio local')
            subprocess.run([sys.executable,'-I',str(source/'dependency_lock.py'),
                '--lock',str(lock),'--wheelhouse',str(Path(wheelhouse).resolve())],check=True,timeout=180)
            requirements=release/lock.name
            shutil.copy2(lock,requirements)
            pip_args+=['--require-hashes']
        bootstrap=[str(py(release)),'-I',str(source/'pip_bootstrap.py')]
        bootstrap+=['--wheelhouse',str(Path(wheelhouse).resolve())] if wheelhouse else ['--allow-network']
        subprocess.run(bootstrap,check=True,timeout=180)
        subprocess.run([str(py(release)),'-I','-m','pip','--isolated','--disable-pip-version-check','install',*pip_args,'-r',str(requirements)],check=True)
        if lock.is_file():
            subprocess.run([str(py(release)),'-I',str(release/'dependency_lock.py'),'--lock',str(requirements),'--installed'],check=True,timeout=120)
        audit=runtime_audit(release)
        if audit.returncode!=0:raise RuntimeError('Entorno de dependencias inválido: '+audit.stdout[-4000:]+audit.stderr[-1000:])
        write_json(release/'INSTALLED-COMPONENTS.json',json.loads(audit.stdout))
        copy=backup(root)
        with tempfile.TemporaryDirectory(prefix='erp360-check-') as tmp:
            check=Path(tmp)/'test.sqlite3'
            if copy:snapshot(copy,check)
            verify(release,check)
        # Activate only after the isolated migration and integrity checks succeed.
        publishing=True
        publish_installation(root,source,release,version)
    except BaseException:
        # A published manifest might already reference this release. Retain
        # evidence and never remove a potentially active release on failure.
        if not publishing:shutil.rmtree(release,ignore_errors=True)
        raise
    print('Instalación preparada:',root,'·',version,flush=True)
    print('Inicia con: python "'+str(root/'deploy.py')+'" start --target "'+str(root)+'"',flush=True)

def unattended_state(root):
    path=root/'server-state.json'
    if not path.is_file():return None
    d=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(d,dict) or set(d)!={'token','host','port'} or not isinstance(d['token'],str) or not re.fullmatch(r'[0-9a-f]{64}',d['token']) or d['host'] not in ('127.0.0.1','0.0.0.0') or type(d['port']) is not int or not 1<=d['port']<=65535:
        raise RuntimeError('Estado autónomo inválido')
    return d

def stop_unattended(root):
    # No PID signalling, no network control port. A request for an old token
    # cannot stop a later launch. This directory must be restricted to admins.
    try:
        with locked(root):pass
    except RuntimeError:
        d=unattended_state(root)
        if d is None:raise RuntimeError('No consta un servidor autónomo activo')
        write_json(root/'server-stop.json',{'token':d['token']})
        print('Parada autónoma solicitada; espera la liberación del bloqueo.',flush=True)
        return
    raise RuntimeError('No hay servidor autónomo en ejecución')

def tls_pair(cert,key):
    if (cert is None)!=(key is None):raise ValueError('HTTPS requiere certificado y clave privada')
    if cert is None:return []
    cert=Path(cert).expanduser().resolve();key=Path(key).expanduser().resolve()
    if not cert.is_file() or not key.is_file() or cert==key:raise ValueError('Selecciona certificado y clave privada PEM distintos')
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(cert),str(key),password=lambda:'')
    return ['--ssl-certfile',str(cert),'--ssl-keyfile',str(key)]

def start(root,host,port,secure,managed=False,unattended=False,cert=None,key=None):
    ssl_args=tls_pair(cert,key)
    remote=host not in ('127.0.0.1','localhost','::1')
    if remote:
        if not ssl_args:raise ValueError('El acceso de red requiere HTTPS directo; usa loopback para HTTP o proxy local')
        if (root/'portable.json').is_file():raise ValueError('Portable solo admite escucha local')
        if not database(root).is_file():raise RuntimeError('Inicializa ERP360 primero en modo local')
    secure=secure or bool(ssl_args)
    release,m=active(root);db=database(root)
    old=schema(db)
    if old is not None and old>m['schema']:raise RuntimeError('La base pertenece a una versión posterior; arranque rechazado')
    if old is not None and old<m['schema']:backup(root)
    verify(release,db)
    if remote:
        with contextlib.closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as c:
            if not c.execute('SELECT 1 FROM users WHERE platform=1 LIMIT 1').fetchone() or not c.execute('SELECT 1 FROM companies LIMIT 1').fetchone():
                raise RuntimeError('Configura primero el administrador y la empresa en modo local')
        print('AVISO: limita el acceso a la LAN de confianza; no expongas el puerto a Internet.',flush=True)
    if ssl_args:print('HTTPS directo; cookies seguras habilitadas.',flush=True)
    print(f'ERP360 {m["version"]} · {host}:{port}',flush=True)
    d=policy(root);stop=threading.Event()
    worker=None
    if d['interval_hours']:
        worker=threading.Thread(target=automatic_loop,args=(root,release,m,d,stop),name='erp360-backups')
        worker.start()
    try:
        cmd=[str(py(release)),str(release/'server_runner.py')] if managed or unattended else [str(py(release)),'-m','uvicorn','app:app']
        if unattended:
            token=secrets.token_hex(32)
            (root/'server-stop.json').unlink(missing_ok=True)
            write_json(root/'server-state.json',{'token':token,'host':host,'port':port})
            cmd.extend(['--stop-file',str(root/'server-stop.json'),'--token',token])
        subprocess.run([*cmd,'--host',host,'--port',str(port),*ssl_args],cwd=release,env=env_for(db,secure),check=True)
    finally:
        stop.set()
        if worker:worker.join()
        if unattended:
            (root/'server-state.json').unlink(missing_ok=True)
            (root/'server-stop.json').unlink(missing_ok=True)

def main():
    parser=argparse.ArgumentParser(description='ERP360: instalación y arranque con versiones aisladas')
    parser.add_argument('action',choices=['install','start','backup','check','recover','restore','restore-new','backup-policy','backup-due','stop-unattended','runtime-audit'])
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--host',default='127.0.0.1')
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--secure-cookie',action='store_true',help='Solo tras proxy HTTPS; automático con TLS directo')
    parser.add_argument('--ssl-certfile',type=Path)
    parser.add_argument('--ssl-keyfile',type=Path)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--managed',action='store_true',help='Canal de parada por stdin; solo para el centro local')
    mode.add_argument('--unattended',action='store_true',help='Servidor autónomo; parada mediante fichero local')
    parser.add_argument('--source',type=Path,help='Copia de origen para recover o restore')
    parser.add_argument('--confirm-restore',action='store_true',help='Autoriza reemplazar la base activa por la copia seleccionada')
    parser.add_argument('--output',type=Path,help='Nuevo fichero de recuperación para recover')
    parser.add_argument('--interval-hours',type=int,help='Intervalo automático; 0 desactiva')
    parser.add_argument('--keep',type=int,help='Número de copias automáticas que conservar')
    args=parser.parse_args();root=args.target.expanduser().resolve()
    if args.action!='backup-policy' and (args.interval_hours is not None or args.keep is not None):
        parser.error('--interval-hours y --keep requieren backup-policy')
    if args.action=='recover' and (args.source is None or args.output is None):
        parser.error('recover requiere --source y --output')
    if args.action in ('restore','restore-new') and args.source is None:
        parser.error('restore y restore-new requieren --source')
    if args.action not in ('recover','restore','restore-new') and args.source is not None:
        parser.error('--source requiere recover, restore o restore-new')
    if args.action!='recover' and args.output is not None:
        parser.error('--output requiere recover')
    if args.action not in ('restore','restore-new') and args.confirm_restore:
        parser.error('--confirm-restore requiere restore o restore-new')
    if (args.ssl_certfile is not None or args.ssl_keyfile is not None) and args.action!='start':parser.error('TLS requiere start')
    if (args.managed or args.unattended) and args.action!='start':parser.error('El modo de servidor requiere start')
    if args.unattended and args.host not in ('127.0.0.1','0.0.0.0'):parser.error('Modo autónomo: dirección no admitida')
    if not 1<=args.port<=65535:parser.error('Puerto inválido')
    try:
        if args.action=='stop-unattended':
            active(root);stop_unattended(root);return 0
        with locked(root):
            if args.action=='install':
                if root==SOURCE or not (SOURCE/'app.py').is_file():raise RuntimeError('Ejecuta install desde una distribución y elige otro directorio de destino')
                install(root)
            elif args.action=='start':start(root,args.host,args.port,args.secure_cookie,args.managed,args.unattended,args.ssl_certfile,args.ssl_keyfile)
            elif args.action=='backup':
                if not backup(root):raise RuntimeError('No existe una base de datos')
            elif args.action=='recover':recover(root,args.source,args.output)
            elif args.action=='restore':restore(root,args.source,args.confirm_restore)
            elif args.action=='restore-new':restore_new(root,args.source,args.confirm_restore)
            elif args.action=='backup-policy':
                active(root);configure_policy(root,args.interval_hours,args.keep)
            elif args.action=='runtime-audit':
                release,_=active(root)
                result=runtime_audit(release)
                print(result.stdout,flush=True)
                if result.stderr:print(result.stderr,file=sys.stderr)
                return 0 if result.returncode==0 else 1
            elif args.action=='backup-due':
                release,m=active(root)
                if backup_due(root,release,m,policy(root)) is None:print('No corresponde realizar una copia automática.',flush=True)
            else:
                release,_=active(root)
                subprocess.run([str(py(release)),str(release/'integrity_report.py'),str(database(root))],check=True)
    except KeyboardInterrupt:return 130
    except (OSError,ValueError,RuntimeError,sqlite3.Error,subprocess.SubprocessError) as e:
        print('ERP360:',e,file=sys.stderr);return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
