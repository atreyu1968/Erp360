"""Synthetic migration rehearsal: fixed additive lab probe, never staged code."""
import argparse
import hashlib
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from contextlib import closing

import deploy
import update_center as u
import update_store as s
import update_staging as g
import update_preparation as p
import update_business_validation as v

PROBE='erp360_lab_migration_probe'
SOURCE_SCHEMA=112
TARGET_SCHEMA=113
MAX_ROWS=1000000

def quote(name):
    return '"'+name.replace('"','""')+'"'

def cell(value):
    if value is None:
        return ['null']
    if isinstance(value,bytes):
        return ['blob',value.hex()]
    if isinstance(value,float):
        return ['real',value.hex()]
    if type(value) is int:
        return ['integer',value]
    if isinstance(value,str):
        return ['text',value]
    raise u.UpdateError('Tipo SQLite no admitido')

def inventory(path):
    """Fingerprint schema and row multisets, including internal sequence table.
    
    No row values or hashes of individual rows are returned to the operator.
    Bounded laboratory workload; not a large-database production audit.
    """
    objects={}
    tables={}
    total=0
    with closing(p.readonly(path)) as c:
        for kind,name,table,sql in c.execute('SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name'):
            objects[(kind,name)]=(table,sql)
        for (kind,name),(table,sql) in objects.items():
            if kind!='table':
                continue
            if sql and sql.lstrip().upper().startswith('CREATE VIRTUAL TABLE'):
                raise u.UpdateError('Tabla virtual no admitida en ensayo')
            hashes=[]
            for row in c.execute('SELECT * FROM '+quote(name)):
                total+=1
                if total>MAX_ROWS:
                    raise u.UpdateError('Límite de filas del laboratorio superado')
                raw=json.dumps([cell(x) for x in row],ensure_ascii=True,separators=(',',':')).encode('ascii')
                hashes.append(hashlib.sha256(raw).digest())
            digest=hashlib.sha256()
            for item in sorted(hashes):
                digest.update(item)
            tables[name]=(len(hashes),digest.hexdigest())
    return objects,tables

def migrate_probe(path):
    """Only this reviewed SQL is executed, not a real ERP version migration."""
    with closing(sqlite3.connect(path)) as c:
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('BEGIN IMMEDIATE')
        if c.execute('PRAGMA user_version').fetchone()[0]!=SOURCE_SCHEMA:
            raise u.UpdateError('Esquema de origen de ensayo no admitido')
        c.execute('CREATE TABLE '+PROBE+' (id INTEGER PRIMARY KEY, note TEXT)')
        c.execute('PRAGMA user_version=113')
        c.commit()

def compare(before,after):
    old_objects,old_tables=before
    new_objects,new_tables=after
    expected=('table',PROBE)
    if expected in old_objects or PROBE in old_tables:
        raise u.UpdateError('La tabla de ensayo ya existe')
    if set(new_objects)!=set(old_objects)|{expected} or set(new_tables)!=set(old_tables)|{PROBE}:
        raise u.UpdateError('Objetos SQLite añadidos o retirados fuera del plan')
    if any(new_objects[k]!=value for k,value in old_objects.items()):
        raise u.UpdateError('Definiciones SQLite existentes modificadas')
    if new_objects[expected]!=(PROBE,'CREATE TABLE '+PROBE+' (id INTEGER PRIMARY KEY, note TEXT)'):
        raise u.UpdateError('Definición de tabla de ensayo inesperada')
    if any(new_tables[k]!=value for k,value in old_tables.items()):
        raise u.UpdateError('Registros existentes modificados, añadidos o eliminados')
    if new_tables[PROBE]!=(0,hashlib.sha256(b'').hexdigest()):
        raise u.UpdateError('La tabla de ensayo no está vacía')
    return {'preserved_tables':len(old_tables),'preserved_rows':sum(v[0] for v in old_tables.values()),
            'preserved_schema_objects':len(old_objects),'added_tables':1}

def rehearse(root,preparation_id,*,confirm=False,today=None):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de ensayo sintético')
    with s.maintenance(root) as root:
        now=s.current_date(today)
        before=p.recheck_locked(root,preparation_id,now,today=today)
        if (before['installed_schema'],before['target_schema'])!=(SOURCE_SCHEMA,TARGET_SCHEMA):
            raise u.UpdateError('Solo se admite el ensayo sintético 112 a 113')
        release,active=deploy.active(root)
        work=p.area(root)/preparation_id
        baseline=work/p.REHEARSAL
        backup=work/p.BACKUP
        live=deploy.database(root)
        expected=p.fingerprint(baseline)
        original=p.fingerprint(live)
        # Revalidate both immutable preparation files using the old release.
        for path in (backup,baseline):
            v.verify_copy(release,path,SOURCE_SCHEMA)
            if p.fingerprint(path)!=expected:
                raise u.UpdateError('Copia alterada durante validación')
        old=inventory(baseline)
        if PROBE in old[1]:
            raise u.UpdateError('La tabla de ensayo ya existe')
        # Temporary third copy outside the baseline directory; no persistent migrated DB.
        with tempfile.TemporaryDirectory(prefix='rehearse-',dir=p.area(root)) as tmp:
            candidate=Path(tmp)/'migration.sqlite3'
            g.copy_package(baseline,candidate,expected)
            p.distinct_files(live,backup,baseline,candidate)
            if p.fingerprint(candidate)!=expected:
                raise u.UpdateError('La copia de migración no coincide')
            migrate_probe(candidate)
            p.check_database(candidate,TARGET_SCHEMA)
            result=compare(old,inventory(candidate))
            migrated=p.fingerprint(candidate)
            v.verify_copy(release,candidate,TARGET_SCHEMA)
            if p.fingerprint(candidate)!=migrated:
                raise u.UpdateError('La copia migrada ha cambiado durante validación')
            final_now=s.current_date(today)
            if final_now<now or p.recheck_locked(root,preparation_id,final_now,today=today)!=before:
                raise u.UpdateError('La preparación ha cambiado')
            if p.fingerprint(live)!=original or deploy.active(root)!=(release,active):
                raise u.UpdateError('La instalación activa ha cambiado')
        return {**before,**result,'business_integrity_verified':True,'hr_recovery_verified':True,
                'synthetic_migration_executed':True,'synthetic_target_schema':TARGET_SCHEMA,
                'old_release_checks_only':True,'production_migration_verified':False,
                'migration_executed':False,'installation_authorized':False,'installed':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--preparation-id',required=True)
    parser.add_argument('--confirm-synthetic',action='store_true')
    a=parser.parse_args()
    try:
        result=rehearse(a.target,a.preparation_id,confirm=a.confirm_synthetic)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,sqlite3.Error):
        parser.exit(1,'Ensayo sintético rechazado; revisar preparación y verificadores autorizados.\n')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
