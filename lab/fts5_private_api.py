"""Run the experimental API over real loopback HTTP using the private runtime.
No third-party test client, dependency installation or packaged-code replacement.
Disposable synthetic database only. Not a physical LAN or HTTPS test.
"""
import argparse
from contextlib import contextmanager
import http.cookiejar
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

class Client:
    def __init__(self,url):
        self.url=url
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def request(self,method,path,data=None,status=200,params=None):
        if params:path+='?'+urllib.parse.urlencode(params)
        body=None if data is None else json.dumps(data).encode()
        req=urllib.request.Request(self.url+path,data=body,method=method,headers={'X-ERP-Request':'1','Content-Type':'application/json'})
        try:
            with self.opener.open(req,timeout=10) as r:
                actual=r.status;raw=r.read()
        except urllib.error.HTTPError as e:
            with e:
                actual=e.code;raw=e.read()
        assert actual==status,(method,path,actual,status,raw[:200])
        return json.loads(raw)

@contextmanager
def server(db,log,enabled):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    env={**os.environ,'ERP_DB':str(db),'ERP_SECURE_COOKIE':'0',
         'ERP360_LAB_FTS5':str(int(enabled)),'ERP360_LAB_FTS5_SYNC':str(int(enabled))}
    child="""import sys,threading
sys.path.insert(0,sys.argv[1])
import app,uvicorn
server=uvicorn.Server(uvicorn.Config(app.app,host='127.0.0.1',port=int(sys.argv[2]),log_level='warning'))
def watch():
    sys.stdin.readline()
    server.should_exit=True
threading.Thread(target=watch,daemon=True).start()
server.run()
"""
    with log.open('wb') as stream:
        with subprocess.Popen([sys.executable,'-I','-c',child,str(ROOT),str(port)],cwd=ROOT,
                              env=env,stdin=subprocess.PIPE,stdout=stream,stderr=subprocess.STDOUT) as p:
            try:
                url='http://127.0.0.1:'+str(port)
                deadline=time.monotonic()+25
                while time.monotonic()<deadline:
                    if p.poll() is not None:raise RuntimeError('server exited')
                    try:
                        Client(url).request('GET','/api/setup')
                        break
                    except (OSError,urllib.error.URLError):time.sleep(.05)
                else:raise TimeoutError('server readiness timeout')
                yield url
            finally:
                if p.poll() is None:
                    try:
                        p.stdin.write(b'STOP\n');p.stdin.flush();p.wait(timeout=15)
                    except (OSError,subprocess.TimeoutExpired):
                        p.kill();p.wait(timeout=5)
                        raise RuntimeError('controlled shutdown failed')
                if p.returncode!=0:raise RuntimeError('server exit '+str(p.returncode))

def run():
    from contextlib import closing
    import paging,lab_catalogue_search as lab
    with tempfile.TemporaryDirectory(prefix='erp360-private-api-') as td:
        folder=Path(td);db=folder/'lab.sqlite3'
        pw=secrets.token_urlsafe(24)
        owners=[];companies=[]
        def login(url,email):
            client=Client(url);client.request('POST','/api/login',dict(email=email,password=pw))
            return client
        with server(db,folder/'normal.log',False) as url:
            root=Client(url);root.request('POST','/api/setup',dict(email='root@example.org',password=pw))
            for i,region in enumerate(('IGIC','IVA')):
                email=f'owner{i}@example.org'
                co=root.request('POST','/api/companies',dict(name='Empresa '+str(i),tax_id='LAB'+str(i),region=region,admin_email=email,admin_password=pw))['id']
                companies.append(co);owners.append(email)
            with closing(sqlite3.connect(db)) as c,c:
                c.executemany('INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,?,?,?,?)',[(companies[i%2],f'VOL-{i:06}',f'Artículo sintético {i:06}',10000,700 if i%2==0 else 2100) for i in range(2000)])
            client=login(url,owners[0]);path=f'/api/c/{companies[0]}/products-page'
            cases=[{'q':'VOL-001998'},{'q':'inexistente'},{'q':'ARTÍCULO','local':'VOL-001998'},{'q':'articulo'},{'q':'vo'},{'q':'VOL-001999'},{'q':'articulo','page':40}]
            baseline=[client.request('GET',path,params=p) for p in cases]
            assert [r['total'] for r in baseline]==[1,0,1,1000,1000,0,1000]
        with closing(sqlite3.connect(db,isolation_level=None)) as c:
            c.execute('PRAGMA foreign_keys=ON')
            c.create_function('erp_fold',1,paging.fold,deterministic=True)
            c.execute('BEGIN IMMEDIATE')
            lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
            c.commit()
        with server(db,folder/'fts.log',True) as url:
            client=login(url,owners[0]);other=login(url,owners[1])
            actual=[client.request('GET',path,params=p) for p in cases]
            assert actual==baseline
            other.request('GET',path,status=403)
            client.request('POST',f'/api/c/{companies[0]}/products',dict(sku='NEW-PRIVATE',name='Artículo nuevo privado',price='12',tax='7'))
            assert client.request('GET',path,params={'q':'NEW-PRIVATE'})['total']==1
            deadline=time.monotonic()+10
            while time.monotonic()<deadline:
                with closing(sqlite3.connect(db)) as c:
                    indexed=c.execute("SELECT COUNT(*) FROM lab_search_fts WHERE lab_search_fts MATCH ?",('"new-private"',)).fetchone()[0]
                    dirty=c.execute('SELECT COUNT(*) FROM lab_search_dirty').fetchone()[0]
                if indexed==1 and dirty==0:break
                time.sleep(.05)
            else:raise AssertionError('automatic worker did not synchronize')
            assert other.request('GET',f'/api/c/{companies[1]}/products-page',params={'q':'NEW-PRIVATE'})['total']==0
            with closing(sqlite3.connect(db)) as c,c:
                c.execute('DROP TRIGGER lab_search_products_update')
                c.execute("UPDATE products SET name='Cambio sin disparador' WHERE company_id=? AND sku='NEW-PRIVATE'",(companies[0],))
            assert client.request('GET',path,params={'q':'cambio sin disparador'})['total']==1
        assert 'acceleration disabled' in (folder/'fts.log').read_text(encoding='utf-8',errors='replace') or 'worker stopped' in (folder/'fts.log').read_text(encoding='utf-8',errors='replace')
        return dict(python=sys.version.split()[0],sqlite=sqlite3.sqlite_version,transport='real loopback HTTP',products=2000,companies=2,
                    equal_responses=len(cases),automatic_sync=True,cross_company_blocked=True,missing_trigger_fallback=True,
                    controlled_shutdown=True,production_ready=False)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    result=run()
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print('PRIVATE_API',json.dumps(result),flush=True)
