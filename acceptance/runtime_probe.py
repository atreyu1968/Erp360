"""Report actual runtime capabilities and reject known WAL-affected SQLite on Windows."""
import argparse
import json
import platform
import sqlite3
import ssl
import sys
import tkinter
import zlib
import pyexpat
import tempfile
from pathlib import Path
from contextlib import closing

def collect():
    with tempfile.TemporaryDirectory(prefix='erp360-runtime-') as td:
        db=Path(td)/'test.sqlite3'
        with closing(sqlite3.connect(db)) as c:
            assert c.execute('PRAGMA journal_mode=WAL').fetchone()[0]=='wal'
            c.execute('PRAGMA foreign_keys=ON')
            c.execute('CREATE TABLE test(id INTEGER PRIMARY KEY, text TEXT)')
            c.execute("INSERT INTO test VALUES(1,'Artículo')")
            c.commit()
            assert c.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
            assert c.execute('PRAGMA foreign_key_check').fetchone() is None
            opts=[x[0] for x in c.execute('PRAGMA compile_options')]
            source=c.execute('SELECT sqlite_source_id()').fetchone()[0]
            c.execute("CREATE VIRTUAL TABLE search USING fts5(body, tokenize='trigram')")
            c.execute("INSERT INTO search VALUES('articulo')")
            assert c.execute("SELECT COUNT(*) FROM search WHERE search MATCH 'ticu'").fetchone()[0]==1
            c.commit()
    # Conservative threshold for upstream WAL-reset fix. Other backports
    # are not inferred from a version string; they require separate evidence.
    return {'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,
            'sqlite_source_id':source,'sqlite_compile_options':opts,
            'openssl':ssl.OPENSSL_VERSION,'tcl':tkinter.Tcl().eval('info patchlevel'),
            'tk':tkinter.TkVersion,'zlib':zlib.ZLIB_RUNTIME_VERSION,
            'expat':pyexpat.EXPAT_VERSION,'architecture':platform.machine(),
            'wal_fix_version_threshold_met':sqlite3.sqlite_version_info>=(3,51,3),
            'basic_wal_fts_integrity':True,'production_ready':False,
            'limitations':['Version threshold is not a full native vulnerability audit.',
                           'Basic WAL smoke is not a reproduction of the upstream race.',
                           'Host runtime is not yet a packaged ERP360 distribution.']}

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--require-wal-fix',action='store_true')
    a=p.parse_args()
    result=collect()
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print('RUNTIME_PROBE',json.dumps(result),flush=True)
    if a.require_wal_fix and not result['wal_fix_version_threshold_met']:sys.exit(1)
