"""Acceptance of the frozen unsigned beta.2 packages, never rebuild from source."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT=Path(__file__).resolve().parents[1]
VERSION='0.11.0-beta.2'
SCHEMA=112
EXPECTED={
 'online':('ERP360-Local-Setup-0.11.0-beta.2.exe',2783415,'5e40f5d56efbb184e81ce1c5cbb8e36a4bedc6c219af3326ae0c8640884c0cac'),
 'offline':('ERP360-Local-Setup-0.11.0-beta.2-Offline.exe',42295680,'04aa0dc981f78e2b060eb01720a0082303aee043ed24811d8a09121aa41661d6'),
 'portable':('ERP360-Local-Portable-0.11.0-beta.2-x64.zip',60615713,'370a92c665dd161e8028aceb1615db106936d381d52b96f17b475bff206ed6be')
}
def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def run(cmd,**kwargs):
    subprocess.run(list(map(str,cmd)),check=True,timeout=600,**kwargs)
def verify(folder):
    for name,size,sha in EXPECTED.values():
        p=folder/name
        assert p.is_file() and p.stat().st_size==size and digest(p)==sha,name
    return True
def installed_check(edition,package,report):
    target=Path(os.environ['LOCALAPPDATA'])/'ERP360'
    distribution=target.with_name('ERP360 Distribution')
    assert not target.exists() and not distribution.exists(),'runner not clean'
    run([package,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
    first=json.loads((target/'active.json').read_text(encoding='utf-8'))
    assert first['version']==VERSION and first['schema']==SCHEMA
    release=target/'releases'/first['release']
    python=release/'.venv'/'Scripts'/'python.exe'
    assert python.is_file()
    assert not list(release.glob('update_*.py')) and not list(release.glob('lab_*.py'))
    if edition=='offline':
        runtime=Path((target/'runtime-path.txt').read_text().strip()).resolve()
        assert runtime.is_file() and runtime.is_relative_to(target/'runtimes')
    report['installed']=True
    env={**os.environ,'ERP_DB':str(target/'data'/'erp.sqlite3')}
    for k in ('PYTHONHOME','PYTHONPATH'):env.pop(k,None)
    run([python,'-c',"import app; app.init(); c=app.sqlite3.connect(app.DB); c.execute('INSERT INTO companies(name,tax_id,region) VALUES(?,?,?)',('Conservar','CI','IGIC')); c.commit(); c.close()"],cwd=release,env=env)
    run([python,'-I',target/'deploy.py','runtime-audit','--target',target],env=env)
    run([python,'-I',target/'deploy.py','check','--target',target],env=env)
    run([python,'-I',target/'deploy.py','backup','--target',target],env=env)
    run([package,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
    second=json.loads((target/'active.json').read_text(encoding='utf-8'))
    assert second['release']!=first['release'] and second['schema']==SCHEMA
    report['same_version_reinstall']=True
    uninstall=list(distribution.glob('unins*.exe'))
    assert len(uninstall)==1
    run([uninstall[0],'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
    with closing(sqlite3.connect(target/'data'/'erp.sqlite3')) as c:
        assert c.execute('SELECT name FROM companies').fetchall()==[('Conservar',)]
        assert c.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
        assert c.execute('PRAGMA foreign_key_check').fetchone() is None
        assert c.execute('PRAGMA user_version').fetchone()[0]==SCHEMA
    assert list((target/'backups').glob('*.sqlite3'))
    report['uninstall_preserves_data']=True
    if edition=='offline':
        run([runtime,'-I',target/'deploy.py','check','--target',target],env=env)
        report['private_runtime_after_uninstall']=True
def portable_check(package,report):
    with tempfile.TemporaryDirectory(prefix='erp360-exact-') as td:
        folder=Path(td)
        with zipfile.ZipFile(package) as z:
            assert z.testzip() is None
            for i in z.infolist():
                p=(folder/i.filename).resolve()
                assert p.is_relative_to(folder.resolve()),i.filename
            z.extractall(folder)
        root=folder/'ERP360 Portable'
        assert not list((root/'releases'/'portable').glob('lab_*.py'))
        run([sys.executable,ROOT/'tests'/'portable_smoke.py',root])
        moved=folder/'ERP360 Portable trasladado'
        assert moved.is_dir() and not root.exists()
        report.update(portable_smoke=True,relocation=True,managed_http=True,backups=True)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--candidate',type=Path,required=True)
    p.add_argument('--edition',choices=EXPECTED,required=True)
    p.add_argument('--report',type=Path,required=True)
    a=p.parse_args()
    report={'version':VERSION,'schema':SCHEMA,'edition':a.edition,'candidate_run':49400427212,
            'source_commit':'500fd72b7041804b418530bbaffa40d418701ff2','production_ready':False,
            'environment':'hosted Windows runner; network available; not physical Windows 10/11 acceptance',
            'status':'failed'}
    start=time.monotonic()
    try:
        assert os.name=='nt'
        verify(a.candidate.resolve())
        report['all_three_hashes_verified']=True
        package=(a.candidate/EXPECTED[a.edition][0]).resolve()
        if a.edition=='portable':portable_check(package,report)
        else:installed_check(a.edition,package,report)
        report['status']='passed'
    finally:
        report['seconds']=round(time.monotonic()-start,3)
        with a.report.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
        print('EXACT_CANDIDATE',json.dumps(report),flush=True)
if __name__=='__main__':main()
