"""Exercise installation and upgrade in a disposable directory on Windows/Linux."""
import json, os, sqlite3, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from deploy import locked, database

def run(script,action,target,check=True):
    return subprocess.run([sys.executable,str(script),action,'--target',str(target)],check=check,cwd=ROOT)
with tempfile.TemporaryDirectory(prefix='erp360-install-') as tmp:
    target=Path(tmp)/'ERP360 con espacios'
    run(ROOT/'deploy.py','install',target)
    active=target/'active.json'
    first=json.loads(active.read_text(encoding='utf-8'))
    release=target/'releases'/first['release']
    python=release/'.venv'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    assert python.is_file()
    assert not database(target).exists()
    env={**os.environ,'ERP_DB':str(database(target))}
    subprocess.run([str(python),'-c',"import app; app.init(); c=app.sqlite3.connect(app.DB); c.execute(\"INSERT INTO companies(name,tax_id,region) VALUES('Conservar','X','IGIC')\"); c.commit(); c.close()"],cwd=release,env=env,check=True)
    with locked(target):
        assert run(ROOT/'deploy.py','install',target,False).returncode!=0
    run(ROOT/'deploy.py','install',target)
    second=json.loads(active.read_text(encoding='utf-8'))
    assert first['release']!=second['release']
    assert release.is_dir()
    with sqlite3.connect(database(target)) as c:
        assert c.execute('SELECT name FROM companies').fetchone()[0]=='Conservar'
    c.close()
    assert list((target/'backups').glob('*.sqlite3'))
    run(target/'deploy.py','check',target)
    run(target/'deploy.py','backup',target)
    print('Installation, version isolation, update, lock and backup verified')
