"""Exact Lab 3 package acceptance: isolated synthetic HTTP concurrency and recovery."""
import argparse
import concurrent.futures
from contextlib import closing,contextmanager
import hashlib
import http.cookiejar
import importlib.metadata
import json
import math
import os
from pathlib import Path
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zipfile

VERSION='0.11.0-beta.3-lab.3'
EXPECTED={
 'offline':('ERP360-Local-Setup-'+VERSION+'-Offline.exe',48482280,'106e868ebc123d39f034fdcc670b80a843fc99f0e72f6a3210f03a7b0ec16b49'),
 'portable':('ERP360-Local-Portable-'+VERSION+'-x64.zip',66606598,'61b7ad2b3140166859cd0feb2346c43f4256204dcff77c51bda012b1392adac7')}
PW='UnaClaveDePrueba-2026'
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def run(args,**kw):
    return subprocess.run([str(x) for x in args],check=True,timeout=600,**kw)
def verify_package(folder,edition):
    name,size,expected=EXPECTED[edition]
    paths=list(folder.rglob(name))
    assert len(paths)==1
    p=paths[0]
    assert p.stat().st_size==size and sha(p)==expected
    return p
def environment(db):
    env={**os.environ,'ERP_DB':str(db),'ERP_SECURE_COOKIE':'0'}
    for k in ('PYTHONHOME','PYTHONPATH'):env.pop(k,None)
    return env
class Client:
    def __init__(self,url):
        self.url=url
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def req(self,method,path,data=None,status=200):
        request=urllib.request.Request(self.url+path,data=None if data is None else json.dumps(data).encode(),method=method,headers={'X-ERP-Request':'1','Content-Type':'application/json'})
        try:
            with self.opener.open(request,timeout=30) as r:code=r.status;body=r.read()
        except urllib.error.HTTPError as e:
            code=e.code;body=e.read()
        assert code==status,(method,path,code,body[:500])
        return json.loads(body)
def freeport():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));return sock.getsockname()[1]
@contextmanager
def server(release,db,log):
    port=freeport();url='http://127.0.0.1:'+str(port)
    code="import sys; sys.path.insert(0,sys.argv[1]); import app,uvicorn; uvicorn.run(app.app,host='127.0.0.1',port=int(sys.argv[2]),log_level='warning')"
    with log.open('ab') as out:
        p=subprocess.Popen([sys.executable,'-I','-c',code,str(release),str(port)],cwd=release,env=environment(db),stdout=out,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+60
            while True:
                assert p.poll() is None,'server exited'
                try:
                    if type(Client(url).req('GET','/api/setup')['needed']) is bool:break
                except (OSError,ValueError):pass
                if time.monotonic()>deadline:raise TimeoutError('server not ready')
                time.sleep(.2)
            yield url,p
        finally:
            # Deliberately abrupt process termination in disposable lab only.
            if p.poll() is None:p.kill()
            p.wait(timeout=30)
def check_db(db):
    with closing(sqlite3.connect(db)) as c:
        assert c.execute('PRAGMA integrity_check').fetchall()==[('ok',)]
        assert c.execute('PRAGMA foreign_key_check').fetchone() is None
        assert c.execute('PRAGMA user_version').fetchone()[0]==112
        return c.execute("SELECT COUNT(*) FROM journal_entries WHERE status='contabilizado'").fetchone()[0]
def backup(db,target):
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True)) as src,closing(sqlite3.connect(target)) as dst:
        src.backup(dst,pages=32,sleep=.01)
    return check_db(target)
def workload(release,report):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true'
    assert sys.version_info[:3]==(3,14,11) and sqlite3.sqlite_version=='3.55.0'
    import pip
    assert pip.__version__=='26.3.1'
    # Native DLL identity is checked from the actual loaded module.
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    from sqlite_windows_lab import loaded_module
    dll=loaded_module()
    assert sha(dll)=='1f6993a4eb45403b6bf7145a1f08193634aea21b69b84ee8ce5ce2861e7ac94d'
    result={'version':VERSION,'sqlite':sqlite3.sqlite_version,'python':sys.version.split()[0],'openssl':ssl.OPENSSL_VERSION,'pip':pip.__version__,'sqlite_dll_sha256':sha(dll),'status':'failed','production_ready':False}
    try:
        with tempfile.TemporaryDirectory(prefix='erp360-lab3-load-') as td:
            folder=Path(td);db=folder/'lab.sqlite3';log=folder/'server.log'
            with server(release,db,log) as (url,process):
                root=Client(url);root.req('POST','/api/setup',{'email':'root@example.org','password':PW})
                contexts=[];admins=[]
                for tag,region in [('a','IGIC'),('b','IVA')]:
                    co=root.req('POST','/api/companies',{'name':tag,'tax_id':tag,'region':region,'admin_email':tag+'@example.org','admin_password':PW})['id']
                    path='/api/c/'+str(co);admin=Client(url);admin.req('POST','/api/login',{'email':tag+'@example.org','password':PW})
                    year=admin.req('POST',path+'/accounting/years',{'label':'2026','start_date':'2026-01-01','end_date':'2026-12-31'})['id']
                    bank=admin.req('POST',path+'/accounting/accounts',{'code':'572','name':'Banco ficticio'})['id']
                    capital=admin.req('POST',path+'/accounting/accounts',{'code':'100','name':'Capital ficticio'})['id']
                    admins.append((tag,admin,path,year))
                    for n in range(8):
                        email=f'load-{tag}-{n}@example.org'
                        admin.req('POST',path+'/users',{'email':email,'password':PW,'role':'admin'})
                        client=Client(url);client.req('POST','/api/login',{'email':email,'password':PW})
                        contexts.append((client,path,bank,capital,n))
                barrier=threading.Barrier(len(contexts)+1)
                def worker(ctx):
                    client,path,bank,capital,n=ctx
                    samples=[];ids=[]
                    journal=path+'/accounting/journal'
                    def timed(method,url,data):
                        t=time.perf_counter();r=client.req(method,url,data);samples.append((time.perf_counter()-t)*1000);return r
                    barrier.wait(timeout=30)
                    for key,amount in [('shared',10000)]+[(f'{n}-{i}',1000) for i in range(8)]:
                        body={'request_key':'lab3-journal-create-'+key,'date':'2026-01-10','description':'Ensayo ficticio',
                              'lines':[{'account_id':bank,'debit':amount,'credit':0},{'account_id':capital,'debit':0,'credit':amount}]}
                        i=timed('POST',journal,body)['id']
                        posted=timed('POST',journal+'/'+str(i)+'/post',{'request_key':'lab3-journal-post-'+key,'revision':0})
                        ids.append((i,posted['number']))
                    return path,ids,samples
                def copier():
                    barrier.wait(timeout=30)
                    return [backup(db,folder/f'copy-{i}.sqlite3') for i in range(3)]
                t=time.perf_counter()
                with concurrent.futures.ThreadPoolExecutor(max_workers=17) as pool:
                    futures=[pool.submit(worker,x) for x in contexts]
                    copy_future=pool.submit(copier)
                    rows=[f.result() for f in futures];copies=copy_future.result()
                elapsed=time.perf_counter()-t
                for _,admin,path,year in admins:
                    subset=[r for r in rows if r[0]==path]
                    assert len({r[1][0] for r in subset})==1
                    ids={x[0] for r in subset for x in r[1]}
                    assert len(ids)==65
                    entries=admin.req('GET',path+'/accounting/journal?year_id='+str(year))['entries']
                    assert {x['id'] for x in entries}==ids
                    assert sorted(x['number'] for x in entries)==list(range(1,66))
                    assert sum(x['debit_total'] for x in entries)==74000
                admins[0][1].req('GET',admins[1][2]+'/accounting/journal?year_id='+str(admins[1][3]),status=403)
                admins[1][1].req('GET',admins[0][2]+'/accounting/journal?year_id='+str(admins[0][3]),status=403)
                assert check_db(db)==130
                assert all(0<=n<=130 for n in copies)
                # Backup is launched concurrently; snapshot row counts record observed overlap.
                samples=sorted(v for r in rows for v in r[2])
                result.update(sessions=16,companies=2,posted_entries=130,write_requests=len(samples),
                              duplicate_shared_replays=14,concurrent_backup_counts=copies,
                              elapsed_seconds=round(elapsed,3),p95_ms=round(samples[math.ceil(.95*len(samples))-1],3),
                              max_ms=round(samples[-1],3),cross_company_blocked=True)
            assert check_db(db)==130
            # Reopen the same database with the same packaged interpreter after forced termination.
            with server(release,db,log) as (url,_):
                for tag,_,path,year in admins:
                    c=Client(url);c.req('POST','/api/login',{'email':tag+'@example.org','password':PW})
                    assert c.req('GET',path+'/accounting/journal?year_id='+str(year))['total']==65
                assert check_db(db)==130
            result['forced_server_restart_preserves_entries']=True
            # Run the actual application consistency report on the isolated DB.
            code="import sys; sys.path.insert(0,sys.argv[1]); from integrity_report import inspect; assert inspect(sys.argv[2])['ok']"
            run([sys.executable,'-I','-c',code,release,db],env=environment(db),cwd=release)
            result['application_integrity']=True
            result['status']='passed'
    finally:
        with report.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
        print('EXACT_LAB3_LOAD',json.dumps(result),flush=True)
def stage(folder,edition,report):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true'
    p=verify_package(folder,edition)
    if edition=='offline':
        target=Path(os.environ['LOCALAPPDATA'])/'ERP360'
        assert not target.exists() and not target.with_name('ERP360 Distribution').exists()
        run([p,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        assert active['version']==VERSION and active['schema']==112
        release=target/'releases'/active['release'];python=release/'.venv'/'Scripts'/'python.exe'
    else:
        target=folder/'extracted';target.mkdir()
        with zipfile.ZipFile(p) as z:
            assert z.testzip() is None
            for i in z.infolist():assert (target/i.filename).resolve().is_relative_to(target.resolve())
            z.extractall(target)
        target=target/'ERP360 Portable'
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        assert active['version']==VERSION and active['schema']==112
        release=target/'releases'/'portable';python=release/'.runtime'/'python.exe'
    # Inventory even when the subsequent load test fails. Never infer security from load success.
    with report.with_name('runtime-inventory.json').open('x',encoding='utf-8') as out:
        run([python,'-I',release/'runtime_inventory.py','--requirements',release/'requirements.txt'],stdout=out)
    run([python,'-I',Path(__file__).resolve(),'workload','--release',release,'--report',report])
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    a=sub.add_parser('stage');a.add_argument('--folder',type=Path,required=True);a.add_argument('--edition',choices=EXPECTED,required=True);a.add_argument('--report',type=Path,required=True)
    b=sub.add_parser('workload');b.add_argument('--release',type=Path,required=True);b.add_argument('--report',type=Path,required=True)
    a=p.parse_args()
    if a.mode=='stage':stage(a.folder.resolve(),a.edition,a.report.resolve())
    else:workload(a.release.resolve(),a.report.resolve())
