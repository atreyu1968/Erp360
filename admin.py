"""Local, trusted-host administration console. No remote administration or shell commands."""
import argparse
import contextlib
import sqlite3
import json
import http.client
import re
import socket
import shutil
import datetime
import ssl
import stat
import urllib.request
import os
import queue
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path
import deploy

ACTIONS={'start','backup','check','backup-policy','recover','restore','restore-new','stop-unattended','runtime-audit'}

def command(root,action,*args):
    root=Path(root).resolve()
    if action=='service-diagnose':
        if os.name!='nt' or (root/'portable.json').is_file():raise ValueError('Servicio disponible solo en instalación Windows convencional')
        script=root/'windows_service.py'
        if not script.is_file():raise ValueError('No se encuentra windows_service.py')
        return [sys.executable,str(script),'diagnose','--target',str(root)]
    if action=='server-history':
        return [sys.executable,str(root/'admin.py'),'--target',str(root),'--server-history']
    if action=='support-report':
        script=root/'admin.py'
        if not script.is_file():raise ValueError('No se encuentra admin.py')
        return [sys.executable,str(script),'--target',str(root),'--support-report',*map(str,args)]
    if action in ('license-status','license-trust','license-import','license-diagnostic'):
        release,_=deploy.active(root)
        script=root/'license_store.py'
        if not script.is_file():raise ValueError('No se encuentra license_store.py')
        return [str(deploy.py(release)),str(script),action[8:],'--target',str(root),*map(str,args)]
    if action in ('task-register','task-remove','task-status'):
        if (root/'portable.json').is_file():raise ValueError('El modo portable no admite tareas de Windows con rutas fijas')
        script=root/'windows_task.py'
        if not script.is_file():raise ValueError('No se encuentra windows_task.py')
        return [sys.executable,str(script),action[5:],'--target',str(root),*map(str,args)]
    if action not in ACTIONS:raise ValueError('Acción no permitida')
    if not (root/'deploy.py').is_file():raise ValueError('No se encuentra deploy.py')
    return [sys.executable,str(root/'deploy.py'),action,'--target',str(root),*map(str,args)]

def network(root):
    path=Path(root)/'server-config.json'
    if not path.exists():return {'host':'127.0.0.1','port':8000}
    d=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(d,dict) or set(d)!={'host','port'} or d['host'] not in ('127.0.0.1','0.0.0.0') or type(d['port']) is not int or not 1<=d['port']<=65535:raise ValueError('Configuración de red inválida')
    return d

def save_network(root,host,port):
    if host not in ('127.0.0.1','0.0.0.0'):raise ValueError('Dirección inválida')
    apply_implantation_network(root,'server' if host=='0.0.0.0' else 'desktop',port)

def tls_config(root):
    path=Path(root)/'tls-config.json'
    if not path.exists():return None
    d=json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(d,dict) or set(d)!={'certificate','key','hostname','ca'} or not all(isinstance(v,str) for v in d.values()) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}',d['hostname']):
        raise ValueError('Configuración TLS inválida')
    if not Path(d['certificate']).is_absolute() or not Path(d['key']).is_absolute() or (d['ca'] and not Path(d['ca']).is_absolute()):raise ValueError('Rutas TLS no absolutas')
    return d

def save_tls(root,certificate,key,hostname,ca=''):
    with deploy.locked(root):
        deploy.active(root)
        if not certificate and not key:
            if network(root)['host']!='127.0.0.1':
                raise ValueError('Selecciona primero Desktop para desactivar HTTPS')
            (Path(root)/'tls-config.json').unlink(missing_ok=True)
            return
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}',hostname):raise ValueError('Nombre DNS o IPv4 inválido')
        pair=deploy.tls_pair(certificate or None,key or None)
        cafile=str(Path(ca).expanduser().resolve()) if ca else ''
        ssl.create_default_context(cafile=cafile or None)
        deploy.write_json(Path(root)/'tls-config.json',{'certificate':pair[1],'key':pair[3],'hostname':hostname,'ca':cafile})

def tls_args(root):
    d=tls_config(root)
    return deploy.tls_pair(d['certificate'],d['key']) if d else []

def server_url(root):
    d=tls_config(root)
    return ('https://'+d['hostname'] if d else 'http://127.0.0.1')+':'+str(network(root)['port'])

def probe(port,tls=None):
    """Check response on loopback; not an authentication or instance identity proof."""
    try:
        if tls:
            ctx=ssl.create_default_context(cafile=tls['ca'] or None)
            with socket.create_connection(('127.0.0.1',port),timeout=.6) as raw:
                with ctx.wrap_socket(raw,server_hostname=tls['hostname']) as connection:
                    client=http.client.HTTPConnection(tls['hostname'],port,timeout=.6)
                    client.sock=connection
                    try:
                        client.request('GET','/api/setup')
                        with client.getresponse() as response:
                            d=json.loads(response.read(4096))
                            return response.status==200 and isinstance(d,dict) and type(d.get('needed')) is bool
                    finally:client.close()
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f'http://127.0.0.1:{port}/api/setup',timeout=0.6) as response:
            d=json.loads(response.read(4096))
            return response.status==200 and isinstance(d,dict) and type(d.get('needed')) is bool
    except (OSError,ValueError,TypeError,http.client.HTTPException):return False

def status(root):
    root=Path(root).resolve()
    if not (root/'active.json').is_file():raise ValueError('No existe una instalación activa')
    _,meta=deploy.active(root)
    occupied=False
    try:
        with deploy.locked(root):pass
    except RuntimeError:
        occupied=True
    # The lock also covers maintenance; it is not proof of HTTP health.
    return {'version':meta['version'],'schema':meta['schema'],'occupied':occupied,
            'database_exists':deploy.database(root).is_file(),
            'policy':deploy.policy(root)}

def diagnostic_snapshot(root):
    """Allowlisted local support summary; no business records or secret values."""
    root=Path(root).resolve()
    release,meta=deploy.active(root)
    s=status(root)
    cfg=network(root)
    tls=tls_config(root)
    policy=s['policy']
    disk=shutil.disk_usage(root)
    def count(folder,pattern):
        return sum(1 for p in folder.glob(pattern) if p.is_file() and not p.is_symlink())
    return {
        'format_version':1,'product':'ERP360 Local',
        'observed_at_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'version':meta['version'],'schema':meta['schema'],
        'portable':(root/'portable.json').is_file(),
        'maintenance_lock_occupied':s['occupied'],
        'database_exists':s['database_exists'],
        'network_mode':'lan' if cfg['host']=='0.0.0.0' else 'local',
        'port':cfg['port'],'tls_configured':tls is not None,
        'tls_files_present':None if tls is None else all(Path(tls[k]).is_file() for k in ('certificate','key')) and (not tls['ca'] or Path(tls['ca']).is_file()),
        'configured_endpoint_responds':probe(cfg['port'],tls),
        'backup_interval_hours':policy['interval_hours'],'backup_keep':policy['keep'],
        'manual_or_preupdate_backups':count(root/'backups','*.sqlite3'),
        'automatic_backups':count(root/'backups'/'automatic','auto-*.sqlite3'),
        'free_disk_bytes':disk.free,
        'runtime_audit_available':(release/'runtime_inventory.py').is_file(),
        'installation_inventory_present':(release/'INSTALLED-COMPONENTS.json').is_file(),
        'license_file_present':(root/'license.json').is_file(),
        'license_trust_present':(root/'license-trust.pem').is_file(),
        'notes':['El bloqueo no demuestra que el servidor esté activo.',
                 'La respuesta del endpoint no acredita identidad de instancia.',
                 'La presencia de copias, certificados y licencia no demuestra validez.',
                 'No incluye rutas, nombres de empresa, usuarios, claves ni registros de negocio.']}

def export_diagnostic(path, report):
    # Exclusive create: do not overwrite existing user files.
    with Path(path).open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
        f.write('\n')

def support_report(root):
    """Fixed-field local diagnostic. Never include paths, raw logs or customer data."""
    root=Path(root).resolve()
    report={'format_version':1,'product':'ERP360 Local',
            'generated_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'commercial_clearance':False,'checks':[]}
    def add(name,state,detail):
        report['checks'].append({'check':name,'state':state,'detail':detail})
    def section(name,fn):
        try:fn()
        except Exception:add(name,'error','No se pudo completar la comprobación; revisar localmente.')
    release=None
    meta=None
    occupied=None
    def installation():
        nonlocal release,meta,occupied
        release,meta=deploy.active(root)
        version=meta['version'];schema=meta['schema']
        if not isinstance(version,str) or not re.fullmatch(r'[0-9][A-Za-z0-9._-]{0,79}',version) or type(schema) is not int:
            raise ValueError('Metadatos inválidos')
        report['version']=version;report['schema']=schema
        add('Instalación','ok','Versión activa e intérprete encontrados.')
        occupied=status(root)['occupied']
        add('Bloqueo','info','Ocupado: proceso o mantenimiento.' if occupied else 'Libre en el instante de comprobación.')
    section('Instalación',installation)
    def storage():
        free=shutil.disk_usage(root).free
        report['free_disk_mib']=free//(1024*1024)
        add('Espacio libre','info','No sustituye una estimación del espacio para actualizar o restaurar.')
    section('Espacio libre',storage)
    def database():
        db=deploy.database(root)
        if not db.is_file():
            add('Base de datos','info','No inicializada.');return
        if meta is None:
            add('Base de datos','not_checked','No se conoce el esquema de instalación.');return
        actual=deploy.schema(db)
        report['database_schema']=actual
        add('Base de datos','ok' if actual==meta['schema'] else 'warning',
            'Esquema coincidente; integridad no comprobada.' if actual==meta['schema'] else 'Esquema distinto de la versión activa; revisar antes de actualizar.')
    section('Base de datos',database)
    def backups():
        p=deploy.policy(root)
        manual=root/'backups'
        auto=deploy.automatic_files(manual/'automatic')
        files=[x for x in manual.glob('erp-*.sqlite3') if x.is_file() and not x.is_symlink()]
        report['backups']={'manual_or_preupgrade':len(files),'automatic':len(auto),'interval_hours':p['interval_hours'],'keep':p['keep']}
        if auto:
            stamp=datetime.datetime.strptime(auto[-1].name[5:21],'%Y%m%dT%H%M%SZ').replace(tzinfo=datetime.timezone.utc)
            age=(datetime.datetime.now(datetime.timezone.utc)-stamp).total_seconds()/3600
            report['backups']['last_automatic_age_hours']=round(age,1)
        else:age=None
        if p['interval_hours']==0:
            add('Copias','warning','Copias automáticas desactivadas.')
        elif age is None or age<0 or age>p['interval_hours']+1:
            add('Copias','warning','Sin copia automática reciente o reloj incorrecto; verificar localmente.')
        else:
            add('Copias','info','Existe copia automática reciente; integridad y restauración no comprobadas.')
    section('Copias',backups)
    def networking():
        cfg=network(root);tls=tls_config(root)
        report['network']={'mode':'lan' if cfg['host']=='0.0.0.0' else 'local','https_configured':bool(tls)}
        if tls:
            deploy.tls_pair(tls['certificate'],tls['key'])
            ssl.create_default_context(cafile=tls['ca'] or None)
            add('HTTPS','info','Par PEM y CA cargables; comprobar vigencia y confianza de cada terminal.')
        else:
            add('HTTPS','warning' if cfg['host']=='0.0.0.0' else 'info','Sin TLS directo configurado.')
        responding=probe(cfg['port'],tls)
        report['network']['loopback_responds']=responding
        add('Respuesta local','info' if responding else 'warning',
            'Responde al sondeo; no acredita identidad de instancia.' if responding else 'Sin respuesta verificada; puede estar detenido.')
    section('Red y HTTPS',networking)
    def runtime():
        if release is None:
            add('Dependencias','not_checked','No hay versión activa disponible.');return
        if occupied is not False:
            add('Dependencias','not_checked','Detener servidor y mantenimiento para repetir auditoría.');return
        with deploy.locked(root):
            current,_=deploy.active(root)
            if current!=release:raise RuntimeError('Cambio de revisión')
            audit=deploy.runtime_audit(current)
        if not audit.stdout:
            add('Dependencias','error','No se pudo obtener inventario instalado.');return
        m=json.loads(audit.stdout)
        valid=audit.returncode==0 and m.get('environment_ok') is True
        report['runtime']={'packages':len(m.get('packages',[])),'direct_mismatches':len(m.get('direct_mismatches',[])),'pip_check_ok':m.get('pip_check_ok') is True}
        add('Dependencias','ok' if valid else 'error','Versiones directas y pip check correctos.' if valid else 'Hay incompatibilidades o requisitos ausentes.')
    section('Dependencias',runtime)
    def license_state():
        if release is None:
            add('Licencia','not_checked','No hay versión activa disponible.');return
        result=subprocess.run(command(root,'license-status'),cwd=root,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
        if result.returncode!=0:raise ValueError('Licencia no disponible')
        state=json.loads(result.stdout).get('state')
        if state not in ('valid','expired','not_yet_valid','invalid','untrusted','no_trust','no_license'):raise ValueError('Estado desconocido')
        report['license']={'state':state,'enforced':False}
        add('Licencia','info' if state=='valid' else 'warning','Estado experimental: '+state+'. Sin restricciones comerciales.')
    section('Licencia',license_state)
    def history():
        from server_task import history as read_history
        h=read_history(root,occupied)
        report['server_history']={'examined':h['examined'],'counts':h['counts']}
        add('Histórico del servidor','warning' if h['counts']['failed'] or h['counts']['unconfirmed_exit'] else 'info','Evidencia de registros locales; no acredita causa ni integridad.')
    section('Histórico del servidor',history)
    report['limitations']=['Diagnóstico puntual, no auditoría de seguridad ni certificación comercial.',
        'No se incluyen rutas, nombres de equipo, direcciones, credenciales, logs ni registros de negocio.',
        'No verifica ACL, integridad completa de SQLite, restauración, firma de código ni cumplimiento legal.']
    return report

def transfer_preview(root,source):
    """Read-only advisory preflight; restore-new rechecks under the maintenance lock."""
    root=Path(root).resolve()
    s=status(root)
    if s['occupied']:raise RuntimeError('Detén todos los procesos ERP360 antes de recuperar')
    if network(root)['host']!='127.0.0.1' or os.path.lexists(root/'tls-config.json'):
        raise ValueError('El destino debe estar en modo local sin configuración HTTPS')
    live=deploy.database(root)
    if os.path.lexists(live.parent):
        info=live.parent.lstat()
        if (stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode) or
                getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400)):
            raise ValueError('Directorio de datos redirigido o inválido')
    if any(os.path.lexists(str(live)+suffix) for suffix in ('','-wal','-shm','-journal')):
        raise ValueError('El destino debe estar sin inicializar y sin ficheros auxiliares')
    path=Path(source).expanduser().resolve()
    if not path.is_file():raise ValueError('Selecciona una copia SQLite existente')
    with contextlib.closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=1)) as conn:
        found=conn.execute('PRAGMA user_version').fetchone()[0]
    if found!=s['schema']:raise ValueError('El esquema de la copia no coincide con la instalación')
    return {'version':s['version'],'schema':s['schema'],'source_bytes':path.stat().st_size,
            'integrity_verified':False,'hr_keys_verified':False}

def initial_setup_status(root):
    """Read only boolean setup indicators; never return customer or user records."""
    root=Path(root)
    db=deploy.database(root)
    if not db.is_file():return {'administrator_exists':False,'company_exists':False,'center_exists':False}
    with contextlib.closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=3)) as connection:
        connection.execute('PRAGMA query_only=ON')
        connection.execute('BEGIN')
        return {'administrator_exists':bool(connection.execute('SELECT 1 FROM users WHERE platform=1 LIMIT 1').fetchone()),
                'company_exists':bool(connection.execute('SELECT 1 FROM companies LIMIT 1').fetchone()),
                'center_exists':bool(connection.execute('SELECT 1 FROM centers WHERE active=1 LIMIT 1').fetchone())}

def implantation_snapshot(root):
    """Local onboarding checklist; no claim of commercial readiness."""
    root=Path(root).resolve()
    release,meta=deploy.active(root)
    s=status(root);cfg=network(root);tls=tls_config(root)
    initial=initial_setup_status(root)
    tls_loadable=False
    if tls:
        try:
            tls_args(root)
            ssl.create_default_context(cafile=tls['ca'] or None)
            tls_loadable=True
        except (OSError,ValueError,RuntimeError):pass
    return {'version':meta['version'],'schema':meta['schema'],'portable':(root/'portable.json').is_file(),
            'occupied':s['occupied'],'mode':'server' if cfg['host']=='0.0.0.0' else 'desktop','port':cfg['port'],
            'tls_loadable':tls_loadable,'setup':initial,'backup_policy':s['policy'],
            'backup_present':any(p.is_file() and not p.is_symlink() for p in (root/'backups').glob('erp-*.sqlite3')) or bool(deploy.automatic_files(root/'backups'/'automatic')),
            'runtime_inventory_present':(release/'INSTALLED-COMPONENTS.json').is_file(),
            'acceptance_required':True,'commercial_clearance':False}

def apply_implantation_network(root,mode,port):
    """Configure only the selected network mode, under one maintenance lock."""
    root=Path(root).resolve()
    if mode not in ('desktop','server') or type(port) is not int or not 1<=port<=65535:
        raise ValueError('Modalidad o puerto inválidos')
    with deploy.locked(root):
        deploy.active(root)
        if mode=='server':
            if (root/'portable.json').is_file():raise ValueError('El asistente Server requiere una instalación convencional')
            setup=initial_setup_status(root)
            if not all(setup[k] for k in ('administrator_exists','company_exists')):
                raise ValueError('Configura primero el administrador y la empresa desde modo local')
            tls=tls_config(root)
            if not tls:raise ValueError('Configura HTTPS antes de habilitar Server')
            tls_args(root)
            ssl.create_default_context(cafile=tls['ca'] or None)
        deploy.write_json(root/'server-config.json',{'host':'0.0.0.0' if mode=='server' else '127.0.0.1','port':port})

def apply_implantation_backup(root,interval,keep):
    if type(interval) is not int or type(keep) is not int or not 0<=interval<=168 or not 2<=keep<=365:
        raise ValueError('Intervalo: 0–168 horas; conservación: 2–365 copias')
    with deploy.locked(root):
        deploy.active(root)
        deploy.configure_policy(root,interval,keep)

def lab_index_snapshot(database):
    """Bounded, read-only local diagnostic. Never indicates live acceleration."""
    import time
    result={'laboratory':True,'status':'unavailable','runtime_state':'not_observed',
            'integrity':'not_checked','last_audit':'not_observed','production_ready':False}
    try:
        path=Path(database).resolve(strict=True)
        if not path.is_file():return result
        deadline=time.monotonic()+1
        with contextlib.closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=.1,isolation_level=None)) as c:
            c.set_progress_handler(lambda:int(time.monotonic()>=deadline),1000)
            c.execute('BEGIN')
            result['schema']=c.execute('PRAGMA user_version').fetchone()[0]
            names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE name GLOB 'lab_search_*'")}
            if not names:
                result['status']='not_installed';return result
            required={'lab_search_state','lab_search_dirty','lab_search_nul','lab_search_fts'}
            if not required<=names:
                result['status']='incomplete';return result
            state=c.execute('SELECT rebuild FROM lab_search_state WHERE id=1').fetchone()
            expected={'lab_search_'+table+'_'+event for table in ('products','product_classifications','product_trace_policy','product_families') for event in ('insert','update','delete')}
            actual={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger' AND name GLOB 'lab_search_*'")}
            result['expected_trigger_names']=len(expected)
            result['present_trigger_names']=len(actual&expected)
            result['pending_at_most_513']=c.execute('SELECT COUNT(*) FROM (SELECT id FROM lab_search_dirty LIMIT 513)').fetchone()[0]
            if result['schema']!=112 or state is None or state[0] not in (0,1) or actual!=expected:
                result['status']='incomplete'
            else:
                result['status']='rebuild_required' if state[0] else 'metadata_present'
        return result
    except (OSError,ValueError,sqlite3.Error):
        result['status']='unavailable'
        return result

def main():
    parser=argparse.ArgumentParser(description='ERP360 Centro de Administración')
    parser.add_argument('--target',type=Path,default=Path(__file__).resolve().parent)
    parser.add_argument('--server-history',action='store_true')
    parser.add_argument('--support-report',action='store_true')
    parser.add_argument('--report-output',type=Path)
    args=parser.parse_args()
    root=Path(args.target).expanduser().resolve()
    if args.report_output and not args.support_report:parser.error('--report-output requiere --support-report')
    if args.server_history:
        from server_task import history
        try:
            print(json.dumps(history(root,status(root)['occupied']),ensure_ascii=True,indent=2),flush=True)
        except (OSError,ValueError,RuntimeError):
            print('No se pudo consultar el histórico local.',file=sys.stderr)
            return 1
        return 0
    if args.support_report:
        report=support_report(root)
        text=json.dumps(report,ensure_ascii=True,indent=2)
        if args.report_output:
            output=args.report_output.expanduser()
            if output.suffix.lower()!='.json':parser.error('El informe requiere extensión .json')
            # Exclusive create, never replace an existing file.
            try:
                with output.open('x',encoding='utf-8') as stream:stream.write(text+'\n')
            except OSError:
                print('No se pudo crear el informe; elige un fichero nuevo y escribible.',file=sys.stderr)
                return 1
        print(text,flush=True)
        return 0
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox,simpledialog
    window=tk.Tk()
    window.title('ERP360 Local · Centro de Administración')
    window.geometry('900x760')
    window.minsize(780,670)
    style=ttk.Style(window)
    style.configure('TButton',padding=8)
    style.configure('Title.TLabel',font=('Segoe UI',21,'bold'),foreground='#6259e8')
    content=ttk.Frame(window,padding=18);content.pack(fill='both',expand=True)
    ttk.Label(content,text='ERP360 Local',style='Title.TLabel').pack(anchor='w')
    ttk.Label(content,text='CENTRO DE ADMINISTRACIÓN · Solo equipo servidor').pack(anchor='w')
    ttk.Label(content,text=str(root),wraplength=730).pack(anchor='w',pady=(4,10))
    state=tk.StringVar(value='Comprobando instalación')
    ttk.Label(content,textvariable=state,wraplength=730).pack(anchor='w',pady=(0,8))
    actions=ttk.LabelFrame(content,text='Servidor y mantenimiento',padding=10);actions.pack(fill='x')
    for col in range(3):actions.columnconfigure(col,weight=1)
    jobs=queue.Queue();busy=False;buttons=[];server=None;stopping=False
    config=network(root)
    host=tk.StringVar(value=config['host']);port=tk.StringVar(value=str(config['port']))
    def refresh():
        try:
            s=status(root)
            own=server is not None and server.poll() is None
            auto=deploy.unattended_state(root) if s['occupied'] else None
            service=('Parada solicitada' if stopping else ('Proceso propio · responde al servicio' if probe(network(root)['port'],tls_config(root)) else 'Proceso propio · esperando respuesta')) if own else (('Autónomo · responde al servicio' if probe(auto['port'],tls_config(root)) else 'Autónomo · sin respuesta verificada') if auto else ('Bloqueo ocupado (proceso externo o mantenimiento)' if s['occupied'] else 'Bloqueo libre'))
            state.set(f"Versión {s['version']} · Esquema {s['schema']} · "+service+' · '+('Base existente' if s['database_exists'] else 'Sin base inicializada'))
            return s
        except Exception as e:
            state.set('Instalación no disponible: '+str(e))
            return None
    def append(text):
        log.configure(state='normal');log.insert('end',text+'\n');log.see('end');log.configure(state='disabled')
    def execute(action,*extra):
        nonlocal busy
        if busy:return
        try:cmd=command(root,action,*extra)
        except (OSError,ValueError,RuntimeError) as e:
            messagebox.showerror('ERP360',str(e));return
        busy=True
        for button in buttons:button.configure(state='disabled')
        append('▶ '+action)
        def run():
            try:
                env={**os.environ,'PYTHONIOENCODING':'utf-8'}
                with subprocess.Popen(cmd,cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',env=env) as process:
                    for line in process.stdout:jobs.put(('line',line.rstrip()))
                    jobs.put(('done',process.wait()))
            except Exception as e:
                jobs.put(('line',str(e)));jobs.put(('done',1))
        threading.Thread(target=run,daemon=True).start()
    def start_server():
        nonlocal server,stopping
        s=refresh()
        if not s or s['occupied'] or busy or (server is not None and server.poll() is None):return
        try:
            cfg=network(root)
            if cfg['host']=='0.0.0.0' and not messagebox.askyesno('Acceso LAN','Se habilitará acceso en todas las interfaces. Solo red de confianza, firewall y configuración inicial ya realizada. Se exige HTTPS directo y confianza del certificado. ¿Continuar?',default='no'):return
            if cfg['host']=='0.0.0.0' and not s['database_exists']:
                raise ValueError('Inicializa el sistema primero en modo local')
            if probe(cfg['port'],tls_config(root)):raise ValueError('El puerto ya responde como un ERP; no se iniciará otro')
            server=subprocess.Popen(command(root,'start','--managed','--host',cfg['host'],'--port',cfg['port'],*tls_args(root)),cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',env={**os.environ,'PYTHONIOENCODING':'utf-8'})
            stopping=False
            proc=server
            def watch():
                for line in proc.stdout:jobs.put(('line',line.rstrip()))
                jobs.put(('server_done',(proc,proc.wait())))
            threading.Thread(target=watch,daemon=True).start()
            append('Arranque solicitado; espera a que responda HTTP.')
        except (OSError,ValueError,RuntimeError) as e:messagebox.showerror('ERP360',str(e))
    def stop_server():
        nonlocal stopping
        if server is None or server.poll() is not None or stopping:return
        if not messagebox.askyesno('Detener servidor','Los terminales perderán temporalmente la conexión. ¿Detener ERP360?',default='no'):return
        try:
            server.stdin.write('STOP\n');server.stdin.flush();server.stdin.close()
            stopping=True;append('Parada solicitada; esperando cierre de solicitudes y copias.')
        except OSError as e:messagebox.showerror('ERP360',str(e))
    def save_config():
        try:
            if host.get()=='0.0.0.0' and not messagebox.askyesno('Acceso LAN','Se exige HTTPS directo y revisión del firewall. ¿Guardar modo LAN?',default='no'):return
            save_network(root,host.get(),int(port.get()))
            append('Configuración guardada; se aplicará en el siguiente arranque.')
        except (OSError,ValueError,RuntimeError) as e:messagebox.showerror('ERP360',str(e))
    def open_erp():
        webbrowser.open(server_url(root))
    def configure_tls():
        cert=filedialog.askopenfilename(parent=window,title='Certificado PEM del servidor')
        if not cert:return
        key=filedialog.askopenfilename(parent=window,title='Clave privada PEM del servidor')
        if not key:return
        name=simpledialog.askstring('HTTPS','Nombre DNS o IPv4 incluido en el certificado',parent=window)
        if not name:return
        ca=''
        if messagebox.askyesno('HTTPS','¿Seleccionar CA privada de confianza para el diagnóstico local?',default='no'):
            ca=filedialog.askopenfilename(parent=window,title='Certificado de CA PEM')
            if not ca:return
        try:
            save_tls(root,cert,key,name,ca)
            append('HTTPS guardado. Instala la CA de confianza en los terminales si es privada. Reinicia el servidor.')
        except (OSError,ValueError,RuntimeError) as e:messagebox.showerror('ERP360',str(e))
    def disable_tls():
        if messagebox.askyesno('HTTPS','¿Desactivar HTTPS? HTTP no protege las comunicaciones. Solo para pruebas locales.',default='no'):
            try:save_tls(root,'','','');append('HTTPS desactivado; se aplicará al arrancar.')
            except (OSError,ValueError,RuntimeError) as e:messagebox.showerror('ERP360',str(e))
    def licensing():
        dialog=tk.Toplevel(window);dialog.title('ERP360 · Licencia experimental')
        dialog.transient(window);dialog.grab_set()
        body=ttk.Frame(dialog,padding=18);body.pack(fill='both',expand=True)
        ttk.Label(body,text='Activación offline · sin restricciones comerciales',style='Title.TLabel',wraplength=550).pack(anchor='w')
        ttk.Label(body,text='La clave pública debe proceder del editor por un canal de confianza. Comprueba su huella SHA-256 independientemente. Las modificaciones requieren detener el servidor.',wraplength=550).pack(anchor='w',pady=8)
        def run(action,*args):
            dialog.destroy();execute(action,*args)
        def trust():
            source=filedialog.askopenfilename(parent=dialog,title='Clave pública del editor',filetypes=[('PEM','*.pem'),('Todos','*')])
            if not source:return
            fingerprint=simpledialog.askstring('Huella de confianza','Introduce la huella SHA-256 DER recibida por un canal independiente (64 dígitos hexadecimales)',parent=dialog)
            if not fingerprint:return
            if messagebox.askyesno('Fijar clave','¿Fijar esta clave de ensayo como confianza local? No se sobrescribirá una clave existente.',parent=dialog,default='no'):
                run('license-trust','--source',source,'--fingerprint',fingerprint.strip(),'--confirm')
        def activate():
            source=filedialog.askopenfilename(parent=dialog,title='Licencia firmada',filetypes=[('JSON','*.json'),('Todos','*')])
            if source and messagebox.askyesno('Importar licencia','¿Importar una licencia vigente y correctamente firmada? No se eliminarán datos empresariales.',parent=dialog,default='no'):
                run('license-import','--source',source,'--confirm')
        for label,fn in [('Consultar licencia',lambda:run('license-status')),('Diagnóstico comercial',lambda:run('license-diagnostic')),('Fijar clave pública de ensayo',trust),('Importar licencia firmada',activate),('Cerrar',dialog.destroy)]:
            ttk.Button(body,text=label,command=fn).pack(fill='x',pady=4)
    def diagnostics():
        dialog=tk.Toplevel(window);dialog.title('ERP360 · Diagnóstico y asistencia')
        dialog.geometry('760x590');dialog.minsize(630,480)
        dialog.transient(window);dialog.grab_set()
        body=ttk.Frame(dialog,padding=16);body.pack(fill='both',expand=True)
        ttk.Label(body,text='Centro de Diagnóstico',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Resumen local de instalación. Para las comprobaciones profundas, detén el servidor; el resultado aparece en el registro principal.',wraplength=590).pack(anchor='w',pady=8)
        text=tk.Text(body,wrap='word',height=16,state='disabled')
        text.pack(fill='both',expand=True)
        report=None
        def reload():
            nonlocal report
            try:
                report=diagnostic_snapshot(root)
                s=report
                yes=lambda v:'Sí' if v else 'No'
                lines=[
                    ('Versión / esquema',str(s['version'])+' / '+str(s['schema'])),
                    ('Modo','Portable' if s['portable'] else 'Instalado'),
                    ('Bloqueo ocupado',yes(s['maintenance_lock_occupied'])),
                    ('Respuesta del endpoint configurado',yes(s['configured_endpoint_responds'])),
                    ('Base existente',yes(s['database_exists'])),
                    ('Red / puerto',s['network_mode']+' / '+str(s['port'])),
                    ('HTTPS configurado',yes(s['tls_configured'])),
                    ('Archivos TLS presentes','No aplicable' if s['tls_files_present'] is None else yes(s['tls_files_present'])),
                    ('Copias locales / automáticas',str(s['manual_or_preupdate_backups'])+' / '+str(s['automatic_backups'])),
                    ('Intervalo / conservación',str(s['backup_interval_hours'])+' h / '+str(s['backup_keep'])),
                    ('Espacio libre',f"{s['free_disk_bytes']/1024**3:.2f} GiB"),
                    ('Inventario instalado',yes(s['installation_inventory_present'])),
                    ('Auditoría de entorno disponible',yes(s['runtime_audit_available'])),
                    ('Archivo de licencia presente',yes(s['license_file_present']))]
                output='\n'.join(k+': '+v for k,v in lines)+'\n\n'+'\n'.join(s['notes'])
                save.configure(state='normal')
                audit.configure(state='normal' if s['runtime_audit_available'] else 'disabled')
            except (OSError,ValueError,RuntimeError):
                report=None;output='No se pudo obtener el resumen. Revisa instalación y configuración.'
                save.configure(state='disabled');audit.configure(state='disabled')
            text.configure(state='normal');text.delete('1.0','end');text.insert('1.0',output);text.configure(state='disabled')
        def save_report():
            if report is None:return
            if not messagebox.askyesno('Informe de soporte','El resumen contiene información técnica (versión, red, puerto y estado), pero no rutas ni datos de negocio. Revísalo antes de compartir. ¿Guardar?',parent=dialog,default='no'):return
            path=filedialog.asksaveasfilename(parent=dialog,title='Guardar resumen nuevo',defaultextension='.json',filetypes=[('JSON','*.json')])
            if not path:return
            try:export_diagnostic(path,report);messagebox.showinfo('ERP360','Informe guardado.',parent=dialog)
            except OSError:messagebox.showerror('ERP360','No se pudo guardar. Elige un nombre nuevo; no se sobrescriben archivos.',parent=dialog)
        def run(action):
            dialog.destroy();execute(action)
        controls=ttk.Frame(body);controls.pack(fill='x',pady=6)
        for i in range(2):controls.columnconfigure(i,weight=1)
        ttk.Button(controls,text='Actualizar resumen',command=reload).grid(row=0,column=0,sticky='ew',padx=3,pady=3)
        save=ttk.Button(controls,text='Exportar resumen JSON',command=save_report);save.grid(row=0,column=1,sticky='ew',padx=3,pady=3)
        audit=ttk.Button(controls,text='Auditar dependencias',command=lambda:run('runtime-audit'));audit.grid(row=1,column=0,sticky='ew',padx=3,pady=3)
        ttk.Button(controls,text='Comprobar integridad SQLite',command=lambda:run('check')).grid(row=1,column=1,sticky='ew',padx=3,pady=3)
        ttk.Button(controls,text='Consultar licencia',command=lambda:run('license-status')).grid(row=2,column=0,sticky='ew',padx=3,pady=3)
        ttk.Button(controls,text='Informe técnico ampliado…',command=lambda:(dialog.destroy(),support_center())).grid(row=2,column=1,sticky='ew',padx=3,pady=3)
        service_button=ttk.Button(controls,text='Diagnóstico del servicio Windows',command=lambda:run('service-diagnose'))
        service_button.grid(row=3,column=0,sticky='ew',padx=3,pady=3)
        if os.name!='nt' or (root/'portable.json').is_file():service_button.configure(state='disabled')
        ttk.Button(controls,text='Histórico del servidor',command=lambda:run('server-history')).grid(row=3,column=1,sticky='ew',padx=3,pady=3)
        if os.environ.get('ERP360_LAB_ADMIN')=='1':
            ttk.Button(controls,text='Buscador avanzado · Laboratorio',command=lambda:(dialog.destroy(),lab_search_center())).grid(row=4,column=0,columnspan=2,sticky='ew',padx=3,pady=3)
        ttk.Button(controls,text='Cerrar',command=dialog.destroy).grid(row=5,column=0,columnspan=2,sticky='ew',padx=3,pady=3)
        reload()
    def lab_search_center():
        dialog=tk.Toplevel(window);dialog.title('ERP360 · Buscador avanzado (laboratorio)')
        dialog.geometry('690x430');dialog.minsize(580,380)
        dialog.transient(window);dialog.grab_set()
        body=ttk.Frame(dialog,padding=16);body.pack(fill='both',expand=True)
        ttk.Label(body,text='Buscador avanzado · Laboratorio',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Consulta local de metadatos. No acredita integridad, estado del proceso ni última auditoría. No modifica la base.',wraplength=570).pack(anchor='w',pady=8)
        text=tk.Text(body,wrap='word',height=10,state='disabled')
        text.pack(fill='both',expand=True)
        report=None
        def reload():
            nonlocal report
            report=lab_index_snapshot(deploy.database(root))
            labels={'not_installed':'Índice no instalado','incomplete':'Metadatos incompletos','rebuild_required':'Reconstrucción requerida','metadata_present':'Metadatos presentes; integridad no comprobada','unavailable':'No disponible'}
            n=report.get('pending_at_most_513')
            pending='No comprobado' if n is None else ('513 o más' if n==513 else str(n))
            output='Estado: '+labels[report['status']]+'\\nEsquema: '+str(report.get('schema','No comprobado'))+'\\nCambios pendientes: '+pending+'\\nDisparadores (nombres): '+str(report.get('present_trigger_names','No comprobado'))+'/12\\n\\nMotor en uso: no observado\\nÚltima auditoría: no observada\\nIntegridad: no comprobada'
            text.configure(state='normal');text.delete('1.0','end');text.insert('1.0',output);text.configure(state='disabled')
        def export():
            if report is None:return
            path=filedialog.asksaveasfilename(parent=dialog,title='Guardar diagnóstico nuevo',defaultextension='.json',filetypes=[('JSON','*.json')])
            if not path:return
            try:export_diagnostic(path,report);messagebox.showinfo('ERP360','Diagnóstico guardado.',parent=dialog)
            except OSError:messagebox.showerror('ERP360','No se pudo guardar; no se sobrescriben archivos.',parent=dialog)
        bar=ttk.Frame(body);bar.pack(fill='x',pady=6)
        for label,fn in [('Actualizar',reload),('Exportar JSON',export),('Cerrar',dialog.destroy)]:
            ttk.Button(bar,text=label,command=fn).pack(side='left',padx=3)
        ttk.Label(body,text='Activación, reparación y sustitución: no disponibles en este laboratorio.',wraplength=570).pack(anchor='w')
        reload()
    def support_center():
        dialog=tk.Toplevel(window);dialog.title('ERP360 · Diagnóstico y asistencia')
        dialog.transient(window);dialog.grab_set()
        body=ttk.Frame(dialog,padding=18);body.pack(fill='both',expand=True)
        ttk.Label(body,text='Diagnóstico técnico',style='Title.TLabel').pack(anchor='w')
        ttk.Label(body,text='Consulta instalación, red, esquema, copias, dependencias y estado experimental de licencia. Detén el servidor para comprobar dependencias. El informe no incorpora registros de negocio ni rutas, pero contiene metadatos técnicos; revísalo antes de compartir.',wraplength=550).pack(anchor='w',pady=8)
        def run(action,*extra):
            dialog.destroy();execute(action,*extra)
        def export():
            output=filedialog.asksaveasfilename(parent=dialog,title='Guardar nuevo informe JSON',defaultextension='.json',filetypes=[('JSON','*.json')])
            if output:run('support-report','--report-output',output)
        for label,fn in [('Consultar diagnóstico',lambda:run('support-report')),('Guardar informe técnico…',export),('Auditoría de dependencias completa',lambda:run('runtime-audit')),('Cerrar',dialog.destroy)]:
            ttk.Button(body,text=label,command=fn).pack(fill='x',pady=4)
    def stop_auto():
        if messagebox.askyesno('Detener servidor autónomo','Se solicitará el cierre ordenado del servidor autónomo. ¿Continuar?',default='no'):execute('stop-unattended')
    def task_change(action):
        if (root/'portable.json').is_file():
            messagebox.showinfo('ERP360','El modo portable no admite inicio automático con rutas fijas.');return
        if os.name!='nt':
            messagebox.showinfo('ERP360','Solo disponible en Windows.');return
        label='Registrar inicio al iniciar sesión' if action=='task-register' else 'Eliminar inicio al iniciar sesión'
        if messagebox.askyesno('Inicio automático',label+' para esta cuenta de Windows y esta instalación. Detén el servidor antes. ¿Confirmas?',default='no'):
            execute(action,'--confirm')
    def choose_backup():
        return filedialog.askopenfilename(parent=window,initialdir=root/'backups',title='Seleccionar copia de seguridad',filetypes=[('SQLite','*.sqlite3 *.db'),('Todos','*.*')])
    def recover():
        source=choose_backup()
        if not source:return
        output=filedialog.asksaveasfilename(parent=window,title='Nuevo fichero independiente',defaultextension='.sqlite3',filetypes=[('SQLite','*.sqlite3')])
        if output:execute('recover','--source',source,'--output',output)
    def restore():
        source=choose_backup()
        if source and messagebox.askyesno('Restauración irreversible sin respaldo','La base activa se sustituirá por:\n'+source+'\n\nSe perderán cambios posteriores a la copia. Detén TODOS los procesos ERP360. Se creará una copia preventiva y deberán revisarse usuarios y permisos. ¿Confirmas?',icon='warning',default='no'):
            execute('restore','--source',source,'--confirm-restore')
    def transfer_wizard():
        if busy:return
        dialog=tk.Toplevel(window)
        dialog.title('ERP360 · Recuperación en un nuevo equipo')
        dialog.transient(window)
        dialog.geometry('690x510')
        dialog.minsize(620,480)
        panel=ttk.Frame(dialog,padding=18);panel.pack(fill='both',expand=True)
        ttk.Label(panel,text='Recuperación empresarial',style='Title.TLabel').pack(anchor='w')
        ttk.Label(panel,text='Usa esta opción únicamente en una instalación nueva, sin base de datos. No sustituye una base existente.',wraplength=620).pack(anchor='w',pady=(4,12))
        source=tk.StringVar()
        summary=tk.StringVar(value='1 · Selecciona la copia de seguridad.')
        reviewed=tk.BooleanVar(value=False)
        ttk.Label(panel,text='Copia de seguridad SQLite').pack(anchor='w')
        selection=ttk.Frame(panel);selection.pack(fill='x',pady=(3,8))
        ttk.Entry(selection,textvariable=source,state='readonly').pack(side='left',fill='x',expand=True)
        def select():
            path=filedialog.askopenfilename(parent=dialog,title='Seleccionar copia de seguridad',filetypes=[('SQLite','*.sqlite3 *.db'),('Todos','*.*')])
            if path:
                source.set(path);reviewed.set(False);preview()
        ttk.Button(selection,text='Examinar…',command=select).pack(side='left',padx=(6,0))
        ttk.Label(panel,textvariable=summary,wraplength=620,justify='left').pack(anchor='w',pady=(0,12))
        ttk.Label(panel,text='2 · Preparación del destino',font=('Segoe UI',11,'bold')).pack(anchor='w')
        ttk.Label(panel,text='Aísla el servidor anterior y detén servicios y tareas. Si RRHH utiliza cifrado, prepara la clave externa original mediante custodia segura. No copies contraseñas ni claves al formulario.',wraplength=620).pack(anchor='w',pady=(3,8))
        ttk.Checkbutton(panel,text='He revisado los requisitos y la custodia de claves.',variable=reviewed,command=lambda:refresh_button()).pack(anchor='w')
        ttk.Label(panel,text='3 · La recuperación comprobará integridad y cifrado, invalidará las sesiones anteriores y conservará la copia. Mantén acceso local hasta revisar usuarios, licencias y HTTPS.',wraplength=620).pack(anchor='w',pady=(12,8))
        bar=ttk.Frame(panel);bar.pack(fill='x',side='bottom')
        ready=False
        def refresh_button():
            go.configure(state='normal' if ready and reviewed.get() else 'disabled')
        def preview():
            nonlocal ready
            ready=False
            try:
                result=transfer_preview(root,source.get())
                summary.set('Esquema compatible: '+str(result['schema'])+' · Versión '+result['version']+'\nTamaño: '+format(result['source_bytes']/1048576,'.2f')+' MiB. Integridad y claves aún no verificadas.')
                ready=True
            except (OSError,ValueError,RuntimeError,sqlite3.Error) as e:
                summary.set('No se puede continuar: '+str(e))
            refresh_button()
        def finish():
            if busy or not reviewed.get():return
            preview()
            if not ready:return
            if not messagebox.askyesno('Confirmar recuperación','Se creará la base de datos de este equipo a partir de la copia seleccionada. No se sobrescribirá ninguna base existente. ¿Continuar?',parent=dialog,icon='warning',default='no'):return
            path=source.get()
            dialog.destroy()
            execute('restore-new','--source',path,'--confirm-restore')
        ttk.Button(bar,text='Cerrar',command=dialog.destroy).pack(side='right')
        go=ttk.Button(bar,text='Verificar y recuperar',command=finish,state='disabled')
        go.pack(side='right',padx=6)
        ttk.Button(bar,text='Revisar compatibilidad',command=lambda:preview() if source.get() else None).pack(side='left')
        dialog.grab_set()

    def save_policy():
        try:h=int(hours.get());k=int(keep.get())
        except ValueError:
            messagebox.showerror('ERP360','Introduce números enteros.');return
        if not 0<=h<=168 or not 2<=k<=365:
            messagebox.showerror('ERP360','Intervalo 0–168; conservación 2–365.');return
        execute('backup-policy','--interval-hours',h,'--keep',k)
    def implantation():
        dialog=tk.Toplevel(window);dialog.title('ERP360 · Asistente de implantación')
        dialog.geometry('760x590');dialog.minsize(630,480)
        dialog.transient(window);dialog.grab_set()
        body=ttk.Frame(dialog,padding=18);body.pack(fill='both',expand=True)
        ttk.Label(body,text='Implantación empresarial',style='Title.TLabel').pack(anchor='w')
        step=tk.IntVar(value=0)
        title=tk.StringVar()
        description=tk.StringVar()
        ttk.Label(body,textvariable=title,font=('Segoe UI',14,'bold')).pack(anchor='w',pady=(12,5))
        ttk.Label(body,textvariable=description,wraplength=630,justify='left').pack(anchor='w',pady=(0,8))
        panel=ttk.Frame(body);panel.pack(fill='both',expand=True)
        nav=ttk.Frame(body);nav.pack(fill='x',pady=8)
        steps=['1 · Preparar instalación','2 · Administrador y empresa','3 · Red y terminales','4 · Copias y recuperación','5 · Validación']
        def jump(delta):
            step.set(max(0,min(len(steps)-1,step.get()+delta)));render()
        prev=ttk.Button(nav,text='Anterior',command=lambda:jump(-1));prev.pack(side='left')
        nxt=ttk.Button(nav,text='Siguiente',command=lambda:jump(1));nxt.pack(side='right')
        ttk.Button(nav,text='Cerrar',command=dialog.destroy).pack(side='right',padx=8)
        def leave(fn):
            dialog.destroy();fn()
        def render():
            for child in panel.winfo_children():child.destroy()
            i=step.get();title.set(steps[i])
            prev.configure(state='disabled' if i==0 else 'normal')
            nxt.configure(state='disabled' if i==4 else 'normal')
            try:s=implantation_snapshot(root)
            except (OSError,ValueError,RuntimeError,sqlite3.Error):
                description.set('No se pudo consultar la instalación. Revisa el Centro de Diagnóstico.')
                ttk.Button(panel,text='Diagnóstico',command=lambda:leave(diagnostics)).pack(anchor='w')
                return
            def line(label,value):
                ttk.Label(panel,text=label+': '+value,wraplength=620).pack(anchor='w',pady=4)
            yes=lambda value:'Sí' if value else 'No'
            if i==0:
                description.set('Comprueba la instalación activa. Durante el ensayo usa datos ficticios. Portable está pensado para uso local; el asistente Server requiere una instalación convencional.')
                line('Versión / esquema',str(s['version'])+' / '+str(s['schema']))
                line('Inventario instalado',yes(s['runtime_inventory_present']))
                line('Bloqueo ocupado',yes(s['occupied']))
                ttk.Button(panel,text='Abrir diagnóstico',command=lambda:leave(diagnostics)).pack(anchor='w',pady=8)
            elif i==1:
                description.set('Inicia ERP360 en modo local y utiliza el asistente web para crear el administrador, la primera empresa (IVA o IGIC) y su centro. Después configura usuarios y permisos en la aplicación. No se guardan contraseñas en este asistente.')
                for key,label in [('administrator_exists','Administrador de plataforma'),('company_exists','Empresa'),('center_exists','Centro activo')]:line(label,yes(s['setup'][key]))
                ttk.Button(panel,text='Iniciar servidor',command=lambda:leave(start_server)).pack(anchor='w',pady=4)
                ttk.Button(panel,text='Abrir ERP360',command=lambda:leave(open_erp)).pack(anchor='w',pady=4)
                ttk.Button(panel,text='Actualizar comprobación',command=render).pack(anchor='w',pady=4)
            elif i==2:
                description.set('Desktop escucha solo en este equipo. Server habilita la red local y exige empresa y administrador inicializados, HTTPS y revisión del firewall. La carga del certificado no demuestra confianza en cada terminal.')
                mode=tk.StringVar(value=s['mode']);port_value=tk.StringVar(value=str(s['port']))
                ttk.Radiobutton(panel,text='Desktop · solo este equipo',variable=mode,value='desktop').pack(anchor='w')
                server_option=ttk.Radiobutton(panel,text='Server · red local HTTPS',variable=mode,value='server')
                server_option.pack(anchor='w')
                if s['portable']:server_option.configure(state='disabled')
                ttk.Label(panel,text='Puerto').pack(anchor='w')
                ttk.Entry(panel,textvariable=port_value,width=12).pack(anchor='w')
                line('HTTPS cargable',yes(s['tls_loadable']))
                def save():
                    if not messagebox.askyesno('Aplicar modalidad','Se guardará la configuración para el próximo arranque. Detén el servidor y revisa firewall y confianza TLS si seleccionas Server. ¿Continuar?',parent=dialog,default='no'):return
                    try:
                        apply_implantation_network(root,mode.get(),int(port_value.get()))
                        cfg=network(root);host.set(cfg['host']);port.set(str(cfg['port']))
                        append('Modalidad de implantación guardada.');render()
                    except (OSError,ValueError,RuntimeError,sqlite3.Error) as e:messagebox.showerror('ERP360',str(e),parent=dialog)
                ttk.Button(panel,text='Configurar HTTPS…',command=lambda:leave(configure_tls)).pack(anchor='w',pady=4)
                ttk.Button(panel,text='Guardar modalidad',command=save).pack(anchor='w',pady=4)
            elif i==3:
                description.set('Las copias automáticas solo se realizan mientras el servidor funciona. Se propone revisar una periodicidad diaria y 14 copias, pero no se aplica ningún cambio sin confirmación. Conserva además una copia externa y ensaya la recuperación.')
                interval=tk.StringVar(value=str(s['backup_policy']['interval_hours']))
                retention=tk.StringVar(value=str(s['backup_policy']['keep']))
                for label,var,low,high in [('Intervalo (horas; 0 desactiva)',interval,0,168),('Copias automáticas a conservar',retention,2,365)]:
                    ttk.Label(panel,text=label).pack(anchor='w')
                    ttk.Spinbox(panel,from_=low,to=high,textvariable=var,width=12).pack(anchor='w')
                line('Existe alguna copia local',yes(s['backup_present']))
                def save():
                    if not messagebox.askyesno('Política de copias','¿Guardar política para el próximo arranque?',parent=dialog,default='no'):return
                    try:
                        apply_implantation_backup(root,int(interval.get()),int(retention.get()))
                        hours.set(interval.get());keep.set(retention.get());append('Política de implantación guardada.');render()
                    except (OSError,ValueError,RuntimeError) as e:messagebox.showerror('ERP360',str(e),parent=dialog)
                ttk.Button(panel,text='Guardar política',command=save).pack(anchor='w',pady=4)
                ttk.Button(panel,text='Crear copia manual',command=lambda:leave(lambda:execute('backup'))).pack(anchor='w',pady=4)
            else:
                description.set('Lista orientativa de preparación. La implantación requiere pruebas reales de permisos, acceso de terminales, integridad, restauración, licencias y revisión legal. No se marca apta para uso comercial.')
                line('Administrador / empresa / centro',' / '.join(yes(v) for v in s['setup'].values()))
                line('Modalidad guardada',s['mode'])
                line('Copias automáticas habilitadas',yes(s['backup_policy']['interval_hours']>0))
                line('Existe copia local',yes(s['backup_present']))
                ttk.Button(panel,text='Comprobar integridad',command=lambda:leave(lambda:execute('check'))).pack(anchor='w',pady=4)
                ttk.Button(panel,text='Abrir diagnóstico',command=lambda:leave(diagnostics)).pack(anchor='w',pady=4)
        render()
    def add(text,fn,n):
        b=ttk.Button(actions,text=text,command=fn);b.grid(row=n//3,column=n%3,sticky='ew',padx=4,pady=4);buttons.append(b)
    menu=[('Iniciar servidor',start_server),('Detener servidor propio',stop_server),('Detener autónomo',stop_auto),('Abrir ERP360',open_erp),('Actualizar estado',refresh),('Comprobar integridad',lambda:execute('check')),('Crear copia manual',lambda:execute('backup')),('Recuperar copia independiente',recover),('Restaurar base activa…',restore)]
    if not (root/'portable.json').is_file():
        menu.extend([('Inicio sesión: registrar',lambda:task_change('task-register')),('Inicio sesión: eliminar',lambda:task_change('task-remove')),('Inicio sesión: consultar',lambda:execute('task-status'))])
    menu.extend([('Configurar HTTPS',configure_tls),('Desactivar HTTPS',disable_tls),('Licencia comercial…',licensing)])
    for n,(label,fn) in enumerate(menu):add(label,fn,n)
    b=ttk.Button(content,text='Centro de Diagnóstico y Asistencia…',command=diagnostics)
    b.pack(fill='x',pady=(8,0));buttons.append(b)
    assistants=ttk.Frame(content);assistants.pack(fill='x',pady=(4,0))
    assistants.columnconfigure(0,weight=1);assistants.columnconfigure(1,weight=1)
    b=ttk.Button(assistants,text='Asistente de implantación empresarial…',command=implantation)
    b.grid(row=0,column=0,sticky='ew',padx=(0,3));buttons.append(b)
    b=ttk.Button(assistants,text='Recuperación en otro equipo…',command=transfer_wizard)
    b.grid(row=0,column=1,sticky='ew',padx=(3,0));buttons.append(b)
    net=ttk.LabelFrame(content,text='Red · solo con el servidor detenido',padding=10);net.pack(fill='x',pady=(10,0))
    ttk.Radiobutton(net,text='Solo este equipo',variable=host,value='127.0.0.1').grid(row=0,column=0,padx=4)
    ttk.Radiobutton(net,text='Red local',variable=host,value='0.0.0.0').grid(row=0,column=1,padx=4)
    ttk.Label(net,text='Puerto').grid(row=0,column=2,padx=4)
    ttk.Entry(net,textvariable=port,width=7).grid(row=0,column=3,padx=4)
    b=ttk.Button(net,text='Guardar red',command=save_config);b.grid(row=0,column=4,padx=4);buttons.append(b)
    frame=ttk.LabelFrame(content,text='Política de copias · aplicar con el servidor detenido',padding=10);frame.pack(fill='x',pady=10)
    hours=tk.StringVar(value='0');keep=tk.StringVar(value='14')
    ttk.Label(frame,text='Intervalo (horas; 0 desactiva)').grid(row=0,column=0,padx=4)
    ttk.Spinbox(frame,from_=0,to=168,textvariable=hours,width=7).grid(row=0,column=1,padx=4)
    ttk.Label(frame,text='Conservar').grid(row=0,column=2,padx=4)
    ttk.Spinbox(frame,from_=2,to=365,textvariable=keep,width=7).grid(row=0,column=3,padx=4)
    b=ttk.Button(frame,text='Guardar política',command=save_policy);b.grid(row=0,column=4,padx=4);buttons.append(b)
    ttk.Label(content,text='Registro de operaciones · no contiene datos de negocio de forma intencionada').pack(anchor='w')
    log=tk.Text(content,height=10,wrap='word',state='disabled',background='#17243d',foreground='#edf1fa')
    log.pack(fill='both',expand=True)
    def poll():
        nonlocal busy,server,stopping
        for _ in range(100):
            try:kind,value=jobs.get_nowait()
            except queue.Empty:break
            if kind=='line':append(value)
            elif kind=='server_done':
                proc,rc=value
                if proc is server:
                    if not proc.stdin.closed:proc.stdin.close()
                    proc.stdout.close()
                    server=None;stopping=False
                    append('Servidor finalizado: '+str(rc));refresh()
            else:
                busy=False;append('Resultado: '+('correcto' if value==0 else f'error ({value})'))
                for button in buttons:button.configure(state='normal')
                refresh()
        window.after(100,poll)
    def close_window():
        if busy:messagebox.showwarning('ERP360','Hay una operación de mantenimiento en curso.');return
        if server is not None and server.poll() is None:
            messagebox.showwarning('ERP360','Detén el servidor propio y espera su cierre antes de salir.');return
        window.destroy()
    window.protocol('WM_DELETE_WINDOW',close_window)
    s=refresh()
    if s:hours.set(str(s['policy']['interval_hours']));keep.set(str(s['policy']['keep']))
    window.after(100,poll);window.mainloop()
    return 0

if __name__=='__main__':raise SystemExit(main())
