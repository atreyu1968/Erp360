"""LAB ONLY: build a separate SQLite catalogue-index candidate; never publish it."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import paging
import lab_catalogue_search as lab

SCHEMA=112
INDEX_OBJECTS={'lab_search_fts','lab_search_fts_data','lab_search_fts_idx',
               'lab_search_fts_content','lab_search_fts_docsize','lab_search_fts_config',
               'lab_search_nul','lab_search_dirty','lab_search_state'} | set(lab.trigger_sql())

def connect(path,readonly=False):
    mode='ro' if readonly else 'rw'
    c=sqlite3.connect(path.as_uri()+'?mode='+mode,uri=True,timeout=1,isolation_level=None)
    try:
        c.execute('PRAGMA foreign_keys=ON')
        c.create_function('erp_fold',1,paging.fold,deterministic=True)
    except BaseException:
        c.close()
        raise
    return closing(c)

def verify(c):
    if c.execute('PRAGMA user_version').fetchone()[0]!=SCHEMA:
        raise RuntimeError('unsupported schema')
    if c.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
        raise RuntimeError('SQLite integrity check failed')
    if c.execute('PRAGMA foreign_key_check').fetchone() is not None:
        raise RuntimeError('foreign key check failed')

def business_schema(c):
    rows=c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY type,name").fetchall()
    if any(r[1].startswith('lab_search_') and r[1] not in INDEX_OBJECTS for r in rows):
        raise RuntimeError('unknown lab object')
    return [r for r in rows if r[1] not in INDEX_OBJECTS]

def quote(name):
    return '"'+name.replace('"','""')+'"'

def fingerprint(c):
    """Fingerprint all non-index tables and their rows; no data in the report."""
    schema=business_schema(c)
    h=hashlib.sha256()
    h.update(repr(schema).encode('utf-8'))
    counts={}
    for kind,name,_,sql in schema:
        if kind!='table':
            continue
        columns=[r[1] for r in c.execute('PRAGMA table_info('+quote(name)+')')]
        if not columns:
            raise RuntimeError('table has no visible columns')
        # Sort by all visible columns with explicit binary collation and type,
        # preserving duplicates. Compare before/after on the same runtime.
        order=','.join('typeof('+quote(col)+'),'+quote(col)+' COLLATE BINARY' for col in columns)
        h.update(repr((name,columns)).encode('utf-8')+b'\n')
        n=0
        for row in c.execute('SELECT '+','.join(map(quote,columns))+' FROM '+quote(name)+' ORDER BY '+order):
            h.update(repr(row).encode('utf-8')+b'\n')
            n+=1
        counts[name]=n
    return h.hexdigest(),counts

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()

def prepare(source,output,action):
    """Output must not exist. Source is opened read-only, never replaced."""
    if action not in ('create','rebuild'):
        raise ValueError('unsupported action')
    source=Path(source).resolve(strict=True)
    output=Path(output).resolve()
    if not source.is_file():
        raise ValueError('source is not a regular file')
    output.mkdir(parents=False,exist_ok=False)
    candidate=output/'candidate.sqlite3'
    started=time.monotonic()
    try:
        deadline=time.monotonic()+120
        def progress(status,remaining,total):
            if time.monotonic()>=deadline:
                raise TimeoutError('snapshot budget exceeded')
        with connect(source,readonly=True) as src, closing(sqlite3.connect(candidate)) as dest:
            src.backup(dest,pages=256,progress=progress,sleep=.05)
        with connect(candidate) as c:
            verify(c)
            before=fingerprint(c)
            c.execute('BEGIN IMMEDIATE')
            try:
                if action=='create':
                    if c.execute("SELECT 1 FROM sqlite_master WHERE name GLOB 'lab_search_*' LIMIT 1").fetchone():
                        raise RuntimeError('lab objects already present')
                    lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
                else:
                    # Only logical repair with intact known metadata.
                    lab.synchronize(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY,full=True)
                if fingerprint(c)!=before:
                    raise RuntimeError('unexpected business content change')
                c.commit()
            except BaseException:
                c.rollback()
                raise
        # Independently reopen and verify.
        with connect(candidate) as c:
            c.execute('BEGIN IMMEDIATE')
            try:
                verify(c)
                report=lab.audit_catalogue(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
                if report['status']!='ok' or report['dirty']!=0:
                    raise RuntimeError('catalogue reconciliation failed')
                c.execute("INSERT INTO lab_search_fts(lab_search_fts) VALUES('integrity-check')")
                if fingerprint(c)!=before:
                    raise RuntimeError('unexpected business content change')
            finally:
                c.rollback()
            if c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0]!=0:
                raise RuntimeError('candidate checkpoint failed')
        if any(Path(str(candidate)+suffix).exists() for suffix in ('-wal','-shm','-journal')):
            raise RuntimeError('candidate has SQLite sidecars')
        result=dict(action=action,schema=SCHEMA,table_count=len(before[1]),
                    business_rows=sum(before[1].values()),business_fingerprint=before[0],audit=report,
                    sha256=digest(candidate),bytes=candidate.stat().st_size,
                    seconds=round(time.monotonic()-started,3),
                    source_replaced=False,production_ready=False)
        with (output/'report.json').open('x',encoding='utf-8') as f:
            json.dump(result,f,indent=2)
        return result
    except BaseException:
        # Only the new directory owned by this invocation is removed.
        shutil.rmtree(output)
        raise

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['create','rebuild'])
    p.add_argument('--source',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(prepare(a.source,a.output,a.action),indent=2))
