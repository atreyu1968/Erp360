"""Windows portable smoke: initialize, run HTTP, snapshot, relocate, repeat."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

def check_clean_payload(root):
    """Check application files before executing the extracted portable runtime."""
    release=root/'releases'/'portable'
    runtime=release/'.runtime'
    forbidden={'update-ui-lab.json','rollback-lab.json','update-trust.json',
               'installation.pending.json','erp.sqlite3','erp.sqlite3-wal','erp.sqlite3-shm'}
    forbidden_dirs={'.git','licensing_issuer','data','backups','logs','update-rollback'}
    for folder,dirs,files in os.walk(root,followlinks=False):
        folder=Path(folder)
        for name in dirs+files:
            path=folder/name
            info=path.lstat()
            if path.is_symlink() or getattr(info,'st_file_attributes',0)&0x400:
                raise ValueError('Unexpected linked application path: '+str(path.relative_to(root)))
        # The private Python runtime contains third-party modules; its inventory
        # and execution are checked separately, not by application name rules.
        if folder==release and '.runtime' in dirs:
            dirs.remove('.runtime')
        for name in dirs:
            if name.casefold() in forbidden_dirs:
                raise ValueError('Unexpected directory in clean portable: '+name)
        for name in files:
            low=name.casefold()
            if low in forbidden or (low.startswith('update_') and low.endswith('.py')):
                raise ValueError('Experimental or persistent file in clean portable: '+name)
    if not (runtime/'python.exe').is_file():
        raise ValueError('Missing private runtime')
    active=json.loads((root/'active.json').read_text(encoding='utf-8'))
    portable=json.loads((root/'portable.json').read_text(encoding='utf-8'))
    if (active.get('release')!='portable' or type(active.get('schema')) is not int
            or active['schema']<1 or portable.get('mode')!='portable'
            or not isinstance(active.get('version'),str) or not active['version']
            or portable.get('version')!=active['version']):
        raise ValueError('Inconsistent portable metadata')


def exercise(root,initialize):
    python=root/'releases'/'portable'/'.runtime'/'python.exe'
    release=root/'releases'/'portable'
    assert python.is_file()
    assert not list(release.glob('update_*.py')), 'Experimental updater leaked into Portable'
    assert not (root/'update-ui-lab.json').exists()
    env={**os.environ,'PYTHONNOUSERSITE':'1','ERP_DB':str(root/'data'/'erp.sqlite3')}
    for key in ('PYTHONHOME','PYTHONPATH'):env.pop(key,None)
    def run(*args,cwd=root):
        return subprocess.run([str(python),'-E','-s',*map(str,args)],cwd=cwd,env=env,check=True)
    run('-c',"import sys,pathlib; assert pathlib.Path(sys.prefix).resolve()==pathlib.Path(sys.argv[1]).resolve(); import tkinter,fastapi,cryptography",python.parent)
    if initialize:
        run('-c',"import app; app.init(); c=app.sqlite3.connect(app.DB); c.execute('INSERT INTO companies(name,tax_id,region) VALUES(?,?,?)',('Portable','CI','IGIC')); c.commit(); c.close()",cwd=release)
    run('-c',"import sqlite3,os; c=sqlite3.connect(os.environ['ERP_DB']); assert c.execute('SELECT name FROM companies').fetchone()[0]=='Portable'; c.close()")
    audit=json.loads((release/'INSTALLED-COMPONENTS.json').read_text(encoding='utf-8'))
    assert audit['environment_ok'] and not audit['commercial_clearance']
    run(root/'deploy.py','runtime-audit','--target',root)
    run(root/'deploy.py','check','--target',root)
    run(root/'deploy.py','backup','--target',root)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    cmd=[str(python),'-E','-s',str(root/'deploy.py'),'start','--target',str(root),'--managed','--port',str(port)]
    import urllib.request
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def responds():
        try:
            with opener.open(f'http://127.0.0.1:{port}/api/setup',timeout=.5) as r:
                return type(json.loads(r.read())['needed']) is bool
        except (OSError,ValueError,KeyError):return False
    with subprocess.Popen(cmd,cwd=root,env=env,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.STDOUT,encoding='utf-8') as process:
        try:
            deadline=time.monotonic()+60
            while not responds() and process.poll() is None and time.monotonic()<deadline:time.sleep(.25)
            assert process.poll() is None and responds()
        finally:
            if process.poll() is None:
                process.stdin.write('STOP\n');process.stdin.flush();process.stdin.close()
                process.wait(timeout=60)
        assert process.returncode==0
    assert not responds()

def main():
    root=Path(sys.argv[1]).resolve()
    assert not (root/'data'/'erp.sqlite3').exists()
    check_clean_payload(root)
    exercise(root,True)
    moved=root.with_name('ERP360 Portable trasladado')
    assert not moved.exists()
    root.rename(moved)
    exercise(moved,False)
    assert len(list((moved/'backups').glob('*.sqlite3')))>=2
    print('Portable: runtime, data, HTTP, backups and relocation verified')

if __name__=='__main__':main()
