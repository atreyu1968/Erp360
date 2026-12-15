"""Lab candidate upgrade test: verify frozen beta.2, install beta.3-lab.4.
Only disposable Windows CI runners; no real data or production use.
"""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time

OLD_SHA='04aa0dc981f78e2b060eb01720a0082303aee043ed24811d8a09121aa41661d6'
def call(args,**kw):
    subprocess.run([str(x) for x in args],check=True,timeout=600,**kw)
def setup(path,log):
    try:
        call([path,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/LOG='+str(log)])
    except BaseException:
        if log.is_file():print(log.read_text(encoding='utf-8-sig',errors='replace')[-16000:],flush=True)
        raise
def main(old,new,report):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true'
    with old.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==OLD_SHA
    target=Path(os.environ['LOCALAPPDATA'])/'ERP360'
    dist=target.with_name('ERP360 Distribution')
    assert not target.exists() and not dist.exists()
    result={'production_ready':False,'status':'failed','beta2_verified':True}
    started=time.monotonic()
    try:
        result['stage']='install_beta2'
        setup(old,report.with_name('setup-beta2.log'))
        first=json.loads((target/'active.json').read_text(encoding='utf-8'))
        assert first['version']=='0.11.0-beta.2' and first['schema']==112
        release=target/'releases'/first['release']
        old_python=release/'.venv'/'Scripts'/'python.exe'
        db=target/'data'/'erp.sqlite3'
        env={**os.environ,'ERP_DB':str(db)}
        call([old_python,'-c',"import app; app.init(); c=app.sqlite3.connect(app.DB); c.execute(\"INSERT INTO companies(name,tax_id,region) VALUES('Conservar Beta 2','LAB-UPGRADE','IGIC')\"); c.commit(); c.close()"],cwd=release,env=env)
        old_runtime=Path((target/'runtime-path.txt').read_text().strip())
        assert old_runtime.is_file()
        result['stage']='upgrade_lab4'
        setup(new,report.with_name('setup-lab4.log'))
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        result['active_before']={k:first[k] for k in ('version','schema','release')}
        result['active_after']={k:active[k] for k in ('version','schema','release')}
        assert active['version']=='0.11.0-beta.3-lab.4' and active['schema']==112 and active['release']!=first['release'],result
        assert (dist/'payload-beta3-lab4'/'runtime'/'python.exe').is_file()
        assert (dist/'runtime'/'python.exe').is_file()
        result['stage']='verify_active_runtime'
        release=target/'releases'/active['release'];python=release/'.venv'/'Scripts'/'python.exe'
        check="import sys,sqlite3,ssl,pip; from lxml import etree; assert etree.LXML_VERSION[:3]==(6,2,1); assert sys.version_info[:3]==(3,14,11); assert sqlite3.sqlite_version=='3.55.0'; assert pip.__version__=='26.3.1'; print(sys.version,sqlite3.sqlite_version,ssl.OPENSSL_VERSION,pip.__version__)"
        call([python,'-I','-c',check])
        call([python,'-I',release/'dependency_lock.py','--lock',release/'windows-cp314-security.lock','--installed'])
        call([python,'-I',target/'deploy.py','runtime-audit','--target',target],env=env)
        call([python,'-I',target/'deploy.py','check','--target',target],env=env)
        assert old_runtime.is_file()
        assert list((target/'backups').glob('*.sqlite3'))
        with closing(sqlite3.connect(db)) as c:
            assert c.execute('SELECT name,tax_id,region FROM companies').fetchall()==[('Conservar Beta 2','LAB-UPGRADE','IGIC')]
            assert c.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
            assert c.execute('PRAGMA foreign_key_check').fetchone() is None
            assert c.execute('PRAGMA user_version').fetchone()[0]==112
        result.update(upgrade_preserves_data=True,old_runtime_retained=True,new_runtime_verified=True,backup_exists=True)
        uninstaller=list(dist.glob('unins*.exe'))
        assert len(uninstaller)==1
        call([uninstaller[0],'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
        runtime=Path((target/'runtime-path.txt').read_text().strip())
        call([runtime,'-I','-c',"import sqlite3; assert sqlite3.sqlite_version=='3.55.0'"])
        call([runtime,'-I',target/'deploy.py','check','--target',target],env=env)
        with closing(sqlite3.connect(db)) as c:assert c.execute('SELECT name FROM companies').fetchone()[0]=='Conservar Beta 2'
        result.update(uninstall_preserves_data=True,status='passed',stage='complete')
    finally:
        if result['status']!='passed':
            for name in ('setup-beta2.log','setup-lab4.log'):
                p=report.with_name(name)
                if p.is_file():print(name,p.read_text(encoding='utf-8-sig',errors='replace')[-16000:],flush=True)
        result['seconds']=round(time.monotonic()-started,3)
        with report.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
        print('SECURITY_UPGRADE',json.dumps(result),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--old',type=Path,required=True);p.add_argument('--new',type=Path,required=True);p.add_argument('--report',type=Path,required=True)
    a=p.parse_args();main(a.old.resolve(),a.new.resolve(),a.report.resolve())
