"""Offline update staging: copy, verify and recheck; never execute or extract."""
import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from pathlib import Path

import update_center as u
import update_store as s

STAGING='update-staging'
MANIFEST='manifest.json'
READY='ready.json'

def staging_root(root,create=False):
    path=root/STAGING
    if create:
        path.mkdir(mode=0o700,exist_ok=True)
    s.directory(path)
    return path

def checked_source(path):
    path=Path(os.path.abspath(path))
    s.root_path(path.parent)
    u.regular(path)
    return path

def copy_package(source,target,item):
    """Copy bounded bytes to an exclusive file and verify the copy's digest."""
    before=u.regular(source)
    if before.st_size!=item['bytes']:
        raise u.UpdateError('Tamaño de origen distinto')
    digest=hashlib.sha256()
    remaining=item['bytes']
    with source.open('rb') as src:
        opened=os.fstat(src.fileno())
        if not os.path.samestat(before,opened) or opened.st_size!=before.st_size:
            raise u.UpdateError('Origen sustituido')
        fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as dst:
            while remaining:
                data=src.read(min(1024*1024,remaining))
                if not data:
                    raise u.UpdateError('Origen incompleto')
                dst.write(data)
                digest.update(data)
                remaining-=len(data)
            if src.read(1):
                raise u.UpdateError('Origen ampliado')
            after=os.fstat(src.fileno())
            dst.flush()
            os.fsync(dst.fileno())
    final=u.regular(source)
    if (not os.path.samestat(before,final) or before.st_size!=after.st_size or
            before.st_size!=final.st_size or before.st_mtime_ns!=after.st_mtime_ns or
            before.st_mtime_ns!=final.st_mtime_ns):
        raise u.UpdateError('Origen cambiado durante copia')
    if digest.hexdigest()!=item['sha256']:
        raise u.UpdateError('SHA-256 de origen distinto')

def exclusive_bytes(path,data):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())

def prepare_locked(root,raw,edition,now,writer,*,today=None):
    """Caller holds maintenance lock. Writer receives destination and signed metadata."""
    version,schema,state,payload,digest=s.verified_observation(root,raw,now)
    item=next(p for p in payload['packages'] if p['edition']==edition)
    parent=staging_root(root,create=True)
    work=Path(tempfile.mkdtemp(prefix='stage-',dir=parent))
    try:
        writer(work/item['filename'],item)
        result=u.verify_package(work,payload,edition)
        # A long transfer may cross midnight; recheck signature and expiry.
        final_now=s.current_date(today)
        if final_now<now:
            raise u.UpdateError('Reloj anterior al inicio de preparación')
        s.verified_observation(root,raw,final_now)
        exclusive_bytes(work/MANIFEST,raw)
        receipt={'format':1,'stage_id':work.name,'edition':edition,
                 'manifest_sha256':digest,'sequence':payload['sequence'],
                 'fingerprint':state['fingerprint']}
        exclusive_bytes(work/READY,json.dumps(receipt,sort_keys=True).encode('ascii'))
        s.record_observation(root,state,payload,digest,final_now)
    except BaseException:
        shutil.rmtree(work)
        raise
    return {**result,'stage_id':work.name,'staged':True,
            'installed_version':version,'installed_schema':schema,'installed':False}

def stage(root,manifest,folder,edition,*,confirm=False,today=None):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de preparación')
    if edition not in u.EDITIONS:
        raise u.UpdateError('Edición inválida')
    now=s.current_date(today)
    with s.maintenance(root) as root:
        raw=u.read_small(checked_source(manifest))
        def writer(target,item):
            source=checked_source(Path(folder)/item['filename'])
            if source.is_relative_to(root/STAGING):
                raise u.UpdateError('El origen no puede estar en el área de preparación')
            copy_package(source,target,item)
        # Check source before creating a staging directory (existing behavior).
        _,_,_,payload,_=s.verified_observation(root,raw,now)
        item=next(p for p in payload['packages'] if p['edition']==edition)
        source=checked_source(Path(folder)/item['filename'])
        if source.is_relative_to(root/STAGING):
            raise u.UpdateError('El origen no puede estar en el área de preparación')
        return prepare_locked(root,raw,edition,now,writer,today=today)

def recheck_locked(root,stage_id,now):
    """Caller holds maintenance lock. Return a point-in-time verification."""
    if not u.matches(stage_id,r'stage-[a-z0-9_]{8}'):
        raise u.UpdateError('Identificador de preparación inválido')
    work=staging_root(root)/stage_id
    s.directory(work)
    receipt=s.decode(u.read_small(work/READY))
    if (not isinstance(receipt,dict) or
            set(receipt)!={'format','stage_id','edition','manifest_sha256','sequence','fingerprint'} or
            type(receipt['format']) is not int or receipt['format']!=1 or
            receipt['stage_id']!=stage_id or not isinstance(receipt['edition'],str) or
            receipt['edition'] not in u.EDITIONS):
        raise u.UpdateError('Recibo de preparación inválido')
    version,schema,state,payload,digest=s.verified_observation(root,u.read_small(work/MANIFEST),now)
    if (type(receipt['sequence']) is not int or receipt['sequence']!=payload['sequence'] or
            state['sequence']!=payload['sequence'] or state['manifest_sha256']!=digest or
            receipt['manifest_sha256']!=digest or receipt['fingerprint']!=state['fingerprint']):
        raise u.UpdateError('La preparación no coincide con la observación vigente')
    edition=receipt['edition']
    expected={MANIFEST,READY,u.expected_names(payload['version'])[edition]}
    if {p.name for p in work.iterdir()}!=expected:
        raise u.UpdateError('Contenido de preparación inesperado')
    result=u.verify_package(work,payload,edition)
    return {**result,'stage_id':stage_id,'staged':True,'rechecked':True,
            'installed_version':version,'installed_schema':schema,'installed':False}

def recheck(root,stage_id,*,today=None):
    """Require a complete receipt, current trust and current observed manifest."""
    now=s.current_date(today)
    with s.maintenance(root) as root:
        return recheck_locked(root,stage_id,now)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    prepare=sub.add_parser('stage')
    prepare.add_argument('--target',type=Path,required=True)
    prepare.add_argument('--manifest',type=Path,required=True)
    prepare.add_argument('--folder',type=Path,required=True)
    prepare.add_argument('--edition',choices=sorted(u.EDITIONS),required=True)
    prepare.add_argument('--confirm',action='store_true')
    check=sub.add_parser('recheck')
    check.add_argument('--target',type=Path,required=True)
    check.add_argument('--stage-id',required=True)
    a=parser.parse_args()
    try:
        if a.action=='stage':
            result=stage(a.target,a.manifest,a.folder,a.edition,confirm=a.confirm)
        else:
            result=recheck(a.target,a.stage_id)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,sqlite3.Error) as exc:
        parser.exit(1,f'Preparación rechazada: {exc}\n')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
