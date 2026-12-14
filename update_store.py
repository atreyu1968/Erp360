"""Local laboratory trust and replay state. Never installs or executes updates."""
import argparse
import datetime as dt
import hashlib
import json
import os
import sqlite3
import stat
import tempfile
from pathlib import Path
from contextlib import closing, contextmanager

from cryptography.hazmat.primitives import serialization
import deploy
import update_center as u

STATE='update-trust.json'
FIELDS={'format','product','channel','public_key','fingerprint','sequence',
        'manifest_sha256','observed_version','observed_on'}
ROTATED_FIELDS=FIELDS|{'retired_fingerprints','rotation_sha256'}
MAX_ROTATIONS=64
REPARSE=0x400

def directory(path):
    info=path.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info,'st_file_attributes',0)&REPARSE:
        raise u.UpdateError('Directorio local sin enlaces requerido')

def root_path(root):
    root=Path(os.path.abspath(root))
    if os.name=='nt' and str(root).startswith('\\\\'):
        raise u.UpdateError('No se admite una ruta UNC')
    for path in reversed((root,*root.parents)):
        directory(path)
    return root

@contextmanager
def maintenance(root):
    root=root_path(root)
    lock=root/'erp360.lock'
    if os.path.lexists(lock):
        u.regular(lock)
    with deploy.locked(root):
        yield root

def decode(raw):
    try:
        if len(raw)>u.MAX_MANIFEST:
            raise u.UpdateError('Estado demasiado grande')
        return json.loads(raw.decode('utf-8'),object_pairs_hook=u.unique)
    except (UnicodeError,ValueError,RecursionError) as exc:
        raise u.UpdateError('JSON local inválido') from exc

def installation(root):
    """Read installed metadata and actual SQLite schema, without opening a writer."""
    if os.path.lexists(root/deploy.INSTALL_PENDING):
        raise u.UpdateError('Instalación incompleta')
    manifest=decode(u.read_small(root/'active.json'))
    if not isinstance(manifest,dict) or not u.matches(manifest.get('release'),r'[A-Za-z0-9._-]{1,160}') or manifest['release'] in ('.','..'):
        raise u.UpdateError('Instalación activa inválida')
    directory(root/'releases')
    directory(root/'releases'/manifest['release'])
    release,active=deploy.active(root)
    if active!=manifest:
        raise u.UpdateError('Manifiesto activo cambiado')
    version=manifest.get('version')
    u.version_key(version)
    schema=u.integer(manifest.get('schema'),maximum=2147483647)
    directory(root/'data')
    db=deploy.database(root)
    u.regular(db)
    # A quiescent database is required. Do not ignore a WAL or hot rollback journal.
    if any(os.path.lexists(Path(str(db)+suffix)) for suffix in ('-wal','-shm','-journal')):
        raise u.UpdateError('Existen archivos auxiliares SQLite; detener y cerrar la base correctamente')
    # No SQLite writes or sidecar creation: only on a stopped, clean database.
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro&immutable=1',uri=True,timeout=5)) as c:
        actual=c.execute('PRAGMA user_version').fetchone()[0]
    if actual!=schema:
        raise u.UpdateError('Esquema de base distinto del manifiesto activo')
    return version,schema

def validate_state(state):
    if not isinstance(state,dict) or type(state.get('format')) is not int or state['format'] not in (1,2):
        raise u.UpdateError('Estado de confianza inválido')
    if set(state)!=(FIELDS if state['format']==1 else ROTATED_FIELDS) or state['product']!='ERP360 Local' or state['channel']!='stable':
        raise u.UpdateError('Estado de confianza inválido')
    if not isinstance(state['public_key'],str):
        raise u.UpdateError('Clave local inválida')
    key=u.trusted_key(state['public_key'].encode('utf-8'),state['fingerprint'])
    u.integer(state['sequence'],minimum=0)
    u.date_value(state['observed_on'])
    digest=state['manifest_sha256']
    version=state['observed_version']
    if state['format']==2:
        retired=state['retired_fingerprints']
        if (not isinstance(retired,list) or not 1<=len(retired)<=MAX_ROTATIONS or
                any(not u.matches(f,r'[0-9a-f]{64}') for f in retired) or
                len(set(retired))!=len(retired) or state['fingerprint'] in retired or
                not u.matches(state['rotation_sha256'],r'[0-9a-f]{64}') or state['sequence']==0):
            raise u.UpdateError('Historial de rotación inválido')
    if digest is None:
        # Rotation consumes a sequence but retains the highest observed version.
        if version is not None and (state['format']!=2 or u.version_key(version)[3]!=3):
            raise u.UpdateError('Estado inicial incoherente')
    else:
        if state['sequence']==0 or not u.matches(digest,r'[0-9a-f]{64}') or u.version_key(version)[3]!=3:
            raise u.UpdateError('Estado de observación incoherente')
    return key

def load(root):
    state=decode(u.read_small(root/STATE))
    return state,validate_state(state)

def save(root,state,initial=False):
    validate_state(state)
    target=root/STATE
    if initial:
        if os.path.lexists(target):
            raise u.UpdateError('La confianza ya está fijada')
    else:
        u.regular(target)
    fd,name=tempfile.mkstemp(prefix='.update-trust-',suffix='.tmp',dir=root)
    staged=Path(name)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write((json.dumps(state,ensure_ascii=True,sort_keys=True,indent=2)+'\n').encode('ascii'))
            f.flush()
            os.fsync(f.fileno())
        if initial:
            # No overwrite; use the existing exclusive publication helper.
            deploy.publish_backup(staged,target)
        else:
            os.replace(staged,target)
    finally:
        staged.unlink(missing_ok=True)

def current_date(today=None):
    today=dt.datetime.now(dt.timezone.utc).date() if today is None else today
    if type(today) is not dt.date:
        raise u.UpdateError('Fecha inválida')
    return today

def initialize(root,source,fingerprint,*,sequence_floor,confirm=False,today=None):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de confianza')
    floor=u.integer(sequence_floor,minimum=0)
    key=u.trusted_key(u.read_small(source),fingerprint)
    pem=key.public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode('ascii')
    with maintenance(root) as root:
        installation(root)
        state={'format':1,'product':'ERP360 Local','channel':'stable','public_key':pem,
               'fingerprint':fingerprint,'sequence':floor,'manifest_sha256':None,
               'observed_version':None,'observed_on':current_date(today).isoformat()}
        save(root,state,initial=True)
    return {'fingerprint':fingerprint,'sequence':floor,'installation_authorized':False}

def verified_observation(root,raw,now):
    """Caller holds maintenance lock. Validate without advancing local state."""
    version,schema=installation(root)
    state,key=load(root)
    if now<u.date_value(state['observed_on']):
        raise u.UpdateError('Reloj anterior a la última observación')
    floor=state['sequence']-(1 if state['manifest_sha256'] is not None else 0)
    payload=u.verify(raw,key,installed_version=version,installed_schema=schema,
                     last_sequence=floor,today=now)
    digest=hashlib.sha256(u.canonical(payload)).hexdigest()
    if payload['sequence']==state['sequence'] and digest!=state['manifest_sha256']:
        raise u.UpdateError('Secuencia reutilizada con contenido diferente')
    if state['observed_version'] is not None and u.version_key(payload['version'])<u.version_key(state['observed_version']):
        raise u.UpdateError('Versión anterior a una actualización ya observada')
    return version,schema,state,payload,digest

def record_observation(root,state,payload,digest,now):
    """Caller holds maintenance lock and has checked the actual package bytes."""
    updated={**state,'sequence':payload['sequence'],'manifest_sha256':digest,
             'observed_version':payload['version'],'observed_on':now.isoformat()}
    save(root,updated)

def inspect(root,manifest,folder,edition,*,today=None):
    """Remember highest verified observation, not an installed version."""
    now=current_date(today)
    with maintenance(root) as root:
        version,schema,state,payload,digest=verified_observation(root,u.read_small(manifest),now)
        result=u.verify_package(folder,payload,edition)
        record_observation(root,state,payload,digest,now)
        return {**result,'installed_version':version,'installed_schema':schema,
                'observed_sequence':payload['sequence'],'observed_manifest_sha256':digest,
                'installed':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    init=sub.add_parser('initialize')
    init.add_argument('--target',type=Path,required=True)
    init.add_argument('--key',type=Path,required=True)
    init.add_argument('--fingerprint',required=True)
    init.add_argument('--sequence-floor',type=int,required=True)
    init.add_argument('--confirm',action='store_true')
    check=sub.add_parser('inspect')
    check.add_argument('--target',type=Path,required=True)
    check.add_argument('--manifest',type=Path,required=True)
    check.add_argument('--folder',type=Path,required=True)
    check.add_argument('--edition',choices=sorted(u.EDITIONS),required=True)
    a=parser.parse_args()
    try:
        if a.action=='initialize':
            result=initialize(a.target,a.key,a.fingerprint,sequence_floor=a.sequence_floor,confirm=a.confirm)
        else:
            result=inspect(a.target,a.manifest,a.folder,a.edition)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,sqlite3.Error) as exc:
        parser.exit(1,f'Actualización rechazada: {exc}\n')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
