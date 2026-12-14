"""Preventive SQLite backup and independent rehearsal baseline; no migration or installation."""
import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

import deploy
import update_center as u
import update_store as s
import update_staging as g

AREA='update-preparation'
BACKUP='preventive.sqlite3'
REHEARSAL='rehearsal.sqlite3'
RECEIPT='preparation.json'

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

def no_sidecars(path):
    if any(os.path.lexists(str(path)+suffix) for suffix in ('-wal','-shm','-journal')):
        raise u.UpdateError('La base debe estar cerrada y sin archivos auxiliares')

def fingerprint(path):
    before=u.regular(path)
    no_sidecars(path)
    with path.open('rb') as f:
        opened=os.fstat(f.fileno())
        if not os.path.samestat(before,opened) or opened.st_size!=before.st_size:
            raise u.UpdateError('Archivo sustituido')
        digest=hashlib.file_digest(f,'sha256').hexdigest()
        after=os.fstat(f.fileno())
    final=u.regular(path)
    no_sidecars(path)
    if (not os.path.samestat(before,final) or before.st_size!=after.st_size or
            before.st_size!=final.st_size or before.st_mtime_ns!=after.st_mtime_ns or
            before.st_mtime_ns!=final.st_mtime_ns):
        raise u.UpdateError('Archivo cambiado durante comprobación')
    return {'bytes':before.st_size,'sha256':digest}

def distinct_files(*paths):
    infos=[u.regular(path) for path in paths]
    if any(os.path.samestat(a,b) for i,a in enumerate(infos) for b in infos[i+1:]):
        raise u.UpdateError('La base activa, la copia y el ensayo deben ser archivos independientes')

def readonly(path):
    u.regular(path)
    no_sidecars(path)
    return sqlite3.connect(path.as_uri()+'?mode=ro&immutable=1',uri=True,timeout=5)

def check_database(path,schema):
    """Structural check only, no business or encrypted HR validation."""
    with closing(readonly(path)) as c:
        if c.execute('PRAGMA user_version').fetchone()[0]!=schema:
            raise u.UpdateError('Esquema de copia incompatible')
        if c.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
            raise u.UpdateError('Integridad SQLite no superada')
        if c.execute('PRAGMA foreign_key_check').fetchone() is not None:
            raise u.UpdateError('Referencias de copia no válidas')
    no_sidecars(path)

def snapshot(source,target,schema):
    """SQLite backup of a quiescent source; never opens live database for writing."""
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    deadline=time.monotonic()+120
    def progress(status,remaining,total):
        if time.monotonic()>deadline:
            raise TimeoutError('Tiempo de copia agotado')
    with closing(readonly(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst,pages=256,progress=progress,sleep=0.1)
        if dst.execute('PRAGMA journal_mode=DELETE').fetchone()[0]!='delete':
            raise u.UpdateError('No se pudo aislar la copia')
    check_database(target,schema)
    with target.open('r+b') as f:
        os.fsync(f.fileno())

def stage_binding(root,stage_id,now):
    result=g.recheck_locked(root,stage_id,now)
    state,_=s.load(root)
    raw=u.read_small(g.staging_root(root)/stage_id/g.MANIFEST)
    _,_,_,payload,digest=s.verified_observation(root,raw,now)
    return {'stage_id':stage_id,'manifest_sha256':digest,
            'manifest_key_sha256':state['fingerprint'],
            'sequence':result['sequence'],'filename':result['filename'],
            'package_sha256':result['sha256'],'installed_version':result['installed_version'],
            'installed_schema':result['installed_schema'],'target_version':result['version'],
            'target_schema':payload['target_schema']}

def prepare(root,stage_id,*,confirm=False,today=None):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de copia de datos')
    with s.maintenance(root) as root:
        now=s.current_date(today)
        binding=stage_binding(root,stage_id,now)
        live=deploy.database(root)
        original=fingerprint(live)
        parent=area(root,create=True)
        work=Path(tempfile.mkdtemp(prefix='prep-',dir=parent))
        try:
            snapshot(live,work/BACKUP,binding['installed_schema'])
            saved=fingerprint(work/BACKUP)
            g.copy_package(work/BACKUP,work/REHEARSAL,saved)
            distinct_files(live,work/BACKUP,work/REHEARSAL)
            check_database(work/REHEARSAL,binding['installed_schema'])
            if fingerprint(work/REHEARSAL)!=saved or fingerprint(work/BACKUP)!=saved:
                raise u.UpdateError('La base de ensayo no coincide con la copia preventiva')
            final_now=s.current_date(today)
            if final_now<now or stage_binding(root,stage_id,final_now)!=binding:
                raise u.UpdateError('La preparación de actualización ha cambiado')
            if fingerprint(live)!=original:
                raise u.UpdateError('La base activa ha cambiado durante la copia')
            receipt={'format':1,'preparation_id':work.name,'binding':binding,
                     'live':original,'backup':saved}
            g.exclusive_bytes(work/RECEIPT,json.dumps(receipt,sort_keys=True).encode('ascii'))
        except BaseException:
            # Only this new attempt is removed, never previous backups.
            shutil.rmtree(work)
            raise
        return report(receipt)

def report(receipt):
    return {'preparation_id':receipt['preparation_id'],**receipt['binding'],
            'backup_sha256':receipt['backup']['sha256'],'backup_bytes':receipt['backup']['bytes'],
            'sqlite_integrity_verified':True,'rehearsal_baseline_verified':True,
            'business_integrity_verified':False,'hr_recovery_verified':False,
            'authenticode_verified':False,'migration_executed':False,
            'installation_authorized':False,'installed':False}

def recheck_locked(root,preparation_id,now,*,today=None):
    """Caller holds maintenance lock."""
    if not u.matches(preparation_id,r'prep-[a-z0-9_]{8}'):
        raise u.UpdateError('Identificador de copia inválido')
    work=area(root)/preparation_id
    s.directory(work)
    if {p.name for p in work.iterdir()}!={BACKUP,REHEARSAL,RECEIPT}:
        raise u.UpdateError('Contenido de copia incompleto o inesperado')
    receipt=s.decode(u.read_small(work/RECEIPT))
    if (not isinstance(receipt,dict) or set(receipt)!={'format','preparation_id','binding','live','backup'} or
            type(receipt['format']) is not int or receipt['format']!=1 or
            receipt['preparation_id']!=preparation_id or not isinstance(receipt['binding'],dict)):
        raise u.UpdateError('Recibo de copia inválido')
    for field in ('live','backup'):
        entry=receipt[field]
        if not isinstance(entry,dict) or set(entry)!={'bytes','sha256'} or type(entry['bytes']) is not int or entry['bytes']<=0 or not u.matches(entry['sha256'],r'[0-9a-f]{64}'):
            raise u.UpdateError('Huella de copia inválida')
    binding=stage_binding(root,receipt['binding'].get('stage_id'),now)
    if binding!=receipt['binding']:
        raise u.UpdateError('La copia no corresponde a la actualización vigente')
    if fingerprint(deploy.database(root))!=receipt['live']:
        raise u.UpdateError('La base activa ha cambiado; se requiere nueva copia')
    distinct_files(deploy.database(root),work/BACKUP,work/REHEARSAL)
    for name in (BACKUP,REHEARSAL):
        path=work/name
        if fingerprint(path)!=receipt['backup']:
            raise u.UpdateError('Copia alterada')
        check_database(path,binding['installed_schema'])
        if fingerprint(path)!=receipt['backup']:
            raise u.UpdateError('Copia alterada durante comprobación')
    final_now=s.current_date(today)
    if final_now<now or stage_binding(root,binding['stage_id'],final_now)!=binding or fingerprint(deploy.database(root))!=receipt['live']:
        raise u.UpdateError('La actualización o la base activa han cambiado')
    return {**report(receipt),'rechecked':True}

def recheck(root,preparation_id,*,today=None):
    with s.maintenance(root) as root:
        return recheck_locked(root,preparation_id,s.current_date(today),today=today)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    prepare_cmd=sub.add_parser('prepare')
    prepare_cmd.add_argument('--target',type=Path,required=True)
    prepare_cmd.add_argument('--stage-id',required=True)
    prepare_cmd.add_argument('--confirm',action='store_true')
    check=sub.add_parser('recheck')
    check.add_argument('--target',type=Path,required=True)
    check.add_argument('--preparation-id',required=True)
    a=parser.parse_args()
    try:
        if a.action=='prepare':
            result=prepare(a.target,a.stage_id,confirm=a.confirm)
        else:
            result=recheck(a.target,a.preparation_id)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,sqlite3.Error) as exc:
        parser.exit(1,f'Copia preventiva rechazada: {exc}\n')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
