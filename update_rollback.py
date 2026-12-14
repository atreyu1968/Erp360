"""Offline rollback checkpoint and recovery rehearsal; never replaces active files."""
import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import deploy
import update_center as u
import update_store as s
import update_staging as g
import update_preparation as p
import update_business_validation as v
import update_migration_lab as lab

AREA='update-rollback'
BACKUP='rollback.sqlite3'
ACTIVE='previous-active.json'
RECEIPT='checkpoint.json'
SESSIONS={'sessions','hr_portal_sessions'}

def area(root,create=False):
    parent=root/'backups'
    if create:
        parent.mkdir(mode=0o700,exist_ok=True)
    s.directory(parent)
    path=parent/AREA
    if create:
        path.mkdir(mode=0o700,exist_ok=True)
    s.directory(path)
    return path

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def previous_release(root,raw):
    active=s.decode(raw)
    if not isinstance(active,dict) or not u.matches(active.get('release'),r'[A-Za-z0-9._-]{1,160}') or active['release'] in ('.','..'):
        raise u.UpdateError('Identidad de release anterior inválida')
    u.version_key(active.get('version'))
    u.integer(active.get('schema'),maximum=2147483647)
    s.directory(root/'releases')
    release=root/'releases'/active['release']
    s.directory(release)
    if not deploy.py(release).is_file():
        raise u.UpdateError('Release anterior no disponible')
    return release,active

def create(root,preparation_id,*,confirm=False,today=None):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de punto de retorno')
    with s.maintenance(root) as root:
        now=s.current_date(today)
        before=p.recheck_locked(root,preparation_id,now,today=today)
        raw=u.read_small(root/'active.json')
        release,active=previous_release(root,raw)
        if deploy.active(root)!=(release,active):
            raise u.UpdateError('Release activa distinta')
        source=p.area(root)/preparation_id/p.BACKUP
        live=deploy.database(root)
        original=p.fingerprint(live)
        expected=p.fingerprint(source)
        if expected!={'sha256':before['backup_sha256'],'bytes':before['backup_bytes']}:
            raise u.UpdateError('Copia preventiva distinta')
        work=Path(tempfile.mkdtemp(prefix='rollback-',dir=area(root,create=True)))
        try:
            target=work/BACKUP
            g.copy_package(source,target,expected)
            p.distinct_files(live,source,target)
            p.check_database(target,active['schema'])
            v.verify_copy(release,target,active['schema'])
            if p.fingerprint(target)!=expected:
                raise u.UpdateError('Copia de retorno alterada')
            final=s.current_date(today)
            if final<now or p.recheck_locked(root,preparation_id,final,today=today)!=before or p.fingerprint(live)!=original or u.read_small(root/'active.json')!=raw:
                raise u.UpdateError('Instalación o preparación alterada')
            receipt={'format':1,'checkpoint_id':work.name,'preparation_id':preparation_id,
                     'previous_release':active['release'],'previous_version':active['version'],
                     'previous_schema':active['schema'],'active_sha256':digest(raw),
                     'backup':expected,'manifest_sha256':before['manifest_sha256'],
                     'sequence':before['sequence'],'created_on':final.isoformat()}
            g.exclusive_bytes(work/ACTIVE,raw)
            g.exclusive_bytes(work/RECEIPT,json.dumps(receipt,sort_keys=True).encode('ascii'))
        except BaseException:
            shutil.rmtree(work)
            raise
        return {**receipt,'checkpoint_verified':True,'rollback_executed':False,
                'installation_authorized':False,'installed':False}

def load(root,checkpoint_id):
    if not u.matches(checkpoint_id,r'rollback-[a-z0-9_]{8}'):
        raise u.UpdateError('Identificador de retorno inválido')
    work=area(root)/checkpoint_id
    s.directory(work)
    if {x.name for x in work.iterdir()}!={BACKUP,ACTIVE,RECEIPT}:
        raise u.UpdateError('Punto de retorno incompleto')
    receipt=s.decode(u.read_small(work/RECEIPT))
    if (not isinstance(receipt,dict) or set(receipt)!={'format','checkpoint_id','preparation_id','previous_release',
            'previous_version','previous_schema','active_sha256','backup','manifest_sha256','sequence','created_on'}
            or type(receipt['format']) is not int or receipt['format']!=1 or receipt['checkpoint_id']!=checkpoint_id
            or not u.matches(receipt['preparation_id'],r'prep-[a-z0-9_]{8}')):
        raise u.UpdateError('Recibo de retorno inválido')
    u.integer(receipt['sequence'])
    u.date_value(receipt['created_on'])
    u.integer(receipt['previous_schema'],maximum=2147483647)
    if any(not u.matches(receipt[k],r'[0-9a-f]{64}') for k in ('active_sha256','manifest_sha256')):
        raise u.UpdateError('Huella de retorno inválida')
    backup=receipt['backup']
    if not isinstance(backup,dict) or set(backup)!={'bytes','sha256'} or type(backup['bytes']) is not int or backup['bytes']<=0 or not u.matches(backup['sha256'],r'[0-9a-f]{64}'):
        raise u.UpdateError('Huella de base de retorno inválida')
    raw=u.read_small(work/ACTIVE)
    release,active=previous_release(root,raw)
    if digest(raw)!=receipt['active_sha256'] or (active['release'],active['version'],active['schema'])!=(receipt['previous_release'],receipt['previous_version'],receipt['previous_schema']):
        raise u.UpdateError('Metadatos de retorno alterados')
    if p.fingerprint(work/BACKUP)!=backup:
        raise u.UpdateError('Base de retorno alterada')
    p.check_database(work/BACKUP,active['schema'])
    return work,release,receipt

def invalidate_sessions(path):
    with closing(sqlite3.connect(path)) as c:
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('BEGIN IMMEDIATE')
        for name in sorted(SESSIONS):
            c.execute('DELETE FROM '+name)
        c.commit()

def compare(before,after):
    old_objects,old_tables=before
    new_objects,new_tables=after
    if old_objects!=new_objects or set(old_tables)!=set(new_tables) or not SESSIONS<=set(old_tables):
        raise u.UpdateError('Esquema de retorno alterado')
    empty=(0,digest(b''))
    for table,value in old_tables.items():
        expected=empty if table in SESSIONS else value
        if new_tables[table]!=expected:
            raise u.UpdateError('Datos de retorno alterados fuera de sesiones')
    return sum(old_tables[x][0] for x in SESSIONS)

def rehearse(root,checkpoint_id,*,confirm=False):
    """Can inspect a retained checkpoint even if update is expired or incomplete.

    Does not trust current active metadata or roll back the trust store. The old
    release must remain locally trusted; the receipt is not an authenticated log.
    """
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de ensayo de retorno')
    with s.maintenance(root) as root:
        work,release,receipt=load(root,checkpoint_id)
        source=work/BACKUP
        schema=receipt['previous_schema']
        v.verify_copy(release,source,schema)
        if p.fingerprint(source)!=receipt['backup']:
            raise u.UpdateError('Base de retorno alterada durante validación')
        old=lab.inventory(source)
        with tempfile.TemporaryDirectory(prefix='rollback-test-',dir=area(root)) as tmp:
            candidate=Path(tmp)/'recovered.sqlite3'
            g.copy_package(source,candidate,receipt['backup'])
            p.distinct_files(source,candidate)
            if p.fingerprint(candidate)!=receipt['backup']:
                raise u.UpdateError('Copia recuperada distinta')
            invalidate_sessions(candidate)
            p.check_database(candidate,schema)
            removed=compare(old,lab.inventory(candidate))
            recovered=p.fingerprint(candidate)
            v.verify_copy(release,candidate,schema)
            if p.fingerprint(candidate)!=recovered or load(root,checkpoint_id)!=(work,release,receipt):
                raise u.UpdateError('Punto de retorno o ensayo alterado')
        return {'checkpoint_id':checkpoint_id,'previous_version':receipt['previous_version'],
                'previous_schema':schema,'rollback_rehearsed':True,'sessions_invalidated_in_test':removed,
                'business_integrity_verified':True,'hr_recovery_verified':True,
                'rollback_executed':False,'trust_state_restored':False,
                'installation_authorized':False,'installed':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    for action,field in (('create','preparation-id'),('rehearse','checkpoint-id')):
        cmd=sub.add_parser(action)
        cmd.add_argument('--target',type=Path,required=True)
        cmd.add_argument('--'+field,required=True)
        cmd.add_argument('--confirm',action='store_true')
    a=parser.parse_args()
    try:
        result=create(a.target,a.preparation_id,confirm=a.confirm) if a.action=='create' else rehearse(a.target,a.checkpoint_id,confirm=a.confirm)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,sqlite3.Error):
        parser.exit(1,'Retorno rechazado; revisar copia y release anterior en entorno autorizado.\n')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
