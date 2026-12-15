"""LAB ONLY: build a disposable CPython copy with a hash-pinned upstream SQLite DLL.

Never accepts a production installation path. The destination is newly created
under a GitHub-hosted runner's temporary directory. No installer is generated.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import struct
import subprocess
import sys
import urllib.request
import zipfile

VERSION='3.55.0'
ARCHIVE='sqlite-dll-win-x64-3550000.zip'
URL='https://www.sqlite.org/2026/'+ARCHIVE
ARCHIVE_SHA3='5f7a30b2c16df8173222e9f2d32713ee894c0b8bc71e378d5880043ed3820a14'

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def loaded_module():
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    get_handle=kernel.GetModuleHandleW
    get_handle.argtypes=[ctypes.c_wchar_p];get_handle.restype=ctypes.c_void_p
    get_name=kernel.GetModuleFileNameW
    get_name.argtypes=[ctypes.c_void_p,ctypes.c_wchar_p,ctypes.c_uint32]
    get_name.restype=ctypes.c_uint32
    handle=get_handle('sqlite3.dll')
    if not handle:raise RuntimeError('SQLite DLL not loaded')
    buf=ctypes.create_unicode_buffer(32768)
    n=get_name(handle,buf,len(buf))
    if n==0 or n>=len(buf):raise RuntimeError('Cannot identify loaded SQLite DLL')
    return Path(buf.value).resolve()

def verify_loaded(expected):
    assert os.name=='nt' and struct.calcsize('P')==8
    actual=loaded_module()
    assert actual==expected.resolve(), 'Unexpected SQLite DLL: '+str(actual)
    assert sqlite3.sqlite_version==VERSION
    with sqlite3.connect(':memory:') as c:
        source=c.execute('SELECT sqlite_source_id()').fetchone()[0]
        options=[r[0] for r in c.execute('PRAGMA compile_options')]
        c.execute('CREATE VIRTUAL TABLE f USING fts5(body, tokenize="trigram")')
        c.execute("INSERT INTO f VALUES('articulo')")
        assert c.execute("SELECT COUNT(*) FROM f WHERE f MATCH 'ticu'").fetchone()[0]==1
        assert 'THREADSAFE=1' in options or 'THREADSAFE=2' in options
        assert c.execute('SELECT json_extract(?,?)',('{"k":1}','$.k')).fetchone()[0]==1
    print('SQLITE_LOADED',json.dumps({'python':sys.version.split()[0],'sqlite':VERSION,
            'source_id':source,'dll_sha256':digest(actual),'compile_options':options}),flush=True)

def prepare(report):
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true' or not os.environ.get('RUNNER_TEMP'):
        raise RuntimeError('Only disposable Windows CI runners are supported')
    assert sys.version_info[:3]==(3,14,11) and struct.calcsize('P')==8
    root=Path(os.environ['RUNNER_TEMP']).resolve()/'erp360-sqlite-355-lab'
    root.mkdir(exist_ok=False)
    base=Path(sys.base_prefix).resolve()
    old=loaded_module()
    assert old.is_relative_to(base),'Unexpected original DLL location'
    archive=root/ARCHIVE
    with urllib.request.urlopen(URL,timeout=60) as response:
        if not response.geturl().startswith('https://www.sqlite.org/'):
            raise RuntimeError('Unexpected archive host')
        payload=response.read(12*1024*1024+1)
    if len(payload)>12*1024*1024 or hashlib.sha3_256(payload).hexdigest()!=ARCHIVE_SHA3:
        raise ValueError('Upstream SQLite archive hash mismatch')
    archive.write_bytes(payload)
    runtime=root/'python'
    runtime.mkdir()
    for name in ('DLLs','Lib','tcl'):
        src=base/name
        if not src.is_dir():raise RuntimeError('Missing runtime directory '+name)
        shutil.copytree(src,runtime/name,ignore=shutil.ignore_patterns('site-packages','__pycache__'))
    for name in ('python.exe','pythonw.exe','python3.dll','python314.dll','LICENSE.txt'):
        shutil.copy2(base/name,runtime/name)
    for p in base.glob('vcruntime*.dll'):shutil.copy2(p,runtime/p.name)
    (runtime/'Lib'/'site-packages').mkdir(exist_ok=True)
    new=runtime/old.relative_to(base)
    assert new.is_file() and new.name.lower()=='sqlite3.dll'
    original_sha=digest(old)
    with zipfile.ZipFile(archive) as z:
        matches=[i for i in z.infolist() if i.filename=='sqlite3.dll']
        if len(matches)!=1 or matches[0].file_size>8*1024*1024:raise ValueError('Invalid DLL archive')
        new.write_bytes(z.read(matches[0]))
    assert digest(old)==original_sha
    python=runtime/'python.exe'
    subprocess.run([str(python),'-I',str(Path(__file__).resolve()),'verify','--dll',str(new)],check=True,timeout=60)
    data={'archive':ARCHIVE,'archive_sha3_256':ARCHIVE_SHA3,'sqlite_version':VERSION,
          'original_sqlite_version':sqlite3.sqlite_version,'original_dll_sha256':original_sha,
          'experimental_dll_sha256':digest(new),'original_dll_unchanged':True,
          'production_ready':False,'runtime_is_disposable':True}
    with report.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('SQLITE_RUNTIME_LAB',json.dumps(data),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    a=sub.add_parser('prepare');a.add_argument('--report',type=Path,required=True)
    b=sub.add_parser('verify');b.add_argument('--dll',type=Path,required=True)
    args=p.parse_args()
    if args.action=='prepare':prepare(args.report)
    else:verify_loaded(args.dll)
