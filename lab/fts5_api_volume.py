"""Paired catalogue API benchmark on a disposable two-company database."""
import argparse
from contextlib import closing, ExitStack
import json
import os
from pathlib import Path
import platform
import secrets
import sqlite3
import statistics
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def run(count):
    if count < 1000 or count > 1000000 or count % 2:
        raise ValueError('count must be even, 1000..1000000')
    with tempfile.TemporaryDirectory(prefix='erp360-fts-volume-') as td:
        db=Path(td)/'fixture.sqlite3'
        os.environ.update(ERP_DB=str(db),ERP_SECURE_COOKIE='0',ERP360_LAB_FTS5='0',ERP360_LAB_FTS5_SYNC='0')
        import app,paging,lab_catalogue_search as lab
        from fastapi.testclient import TestClient
        assert app.DB==db
        app.init()
        report={'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,'platform':platform.system(),
                'products':count,'companies':2,'mode':'TestClient; direct synthetic catalogue load; median of three API calls; no worker during paired comparison',
                'cases':{},'production_ready':False}
        with ExitStack() as stack:
            def client():
                return stack.enter_context(closing(TestClient(app.app,headers={'X-ERP-Request':'1'})))
            def q(c,m,p,data=None,status=200,params=None):
                r=c.request(m,p,json=data,params=params)
                assert r.status_code==status,(p,r.status_code,r.text[:200])
                return r.json()
            root=client();pw=secrets.token_urlsafe(24)
            q(root,'POST','/api/setup',dict(email='root@example.org',password=pw))
            companies=[];owners=[]
            for n,region in enumerate(('IGIC','IVA')):
                email=f'owner{n}@example.org'
                co=q(root,'POST','/api/companies',dict(name=f'Fixture {n}',tax_id=f'LAB{n}',region=region,admin_email=email,admin_password=pw))['id']
                c=client();q(c,'POST','/api/login',dict(email=email,password=pw))
                companies.append(co);owners.append(c)
            co=companies[0];c=owners[0];url=f'/api/c/{co}/products-page'
            start=time.perf_counter()
            for lo in range(0,count,10000):
                with app.db() as conn:
                    conn.executemany('INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,?,?,?,?)',
                        ((companies[i%2],f'VOL-{i:07d}',f'Artículo sintético {i:07d}',10000,700 if i%2==0 else 2100)
                        for i in range(lo,min(lo+10000,count))))
            report['population_seconds']=round(time.perf_counter()-start,3)
            with app.db() as conn:
                conn.execute('ANALYZE')
                conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            report['base_bytes']=db.stat().st_size
            start=time.perf_counter()
            with app.db() as conn:
                conn.create_function('erp_fold',1,paging.fold,deterministic=True)
                conn.execute('BEGIN IMMEDIATE')
                lab.install(conn,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
            report['build_seconds']=round(time.perf_counter()-start,3)
            with app.db() as conn:
                conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            report['indexed_bytes']=db.stat().st_size
            key=f'VOL-{count-2:07d}'
            def compare(name,params,expected,expected_route):
                result={};timings={0:[],1:[]}
                # Alternate execution order to mitigate warm-cache order effects.
                for repetition in range(3):
                    for mode in ((0,1) if repetition%2==0 else (1,0)):
                        os.environ['ERP360_LAB_FTS5']=str(mode)
                        start=time.perf_counter();response=q(c,'GET',url,params=params)
                        timings[mode].append((time.perf_counter()-start)*1000)
                        assert response['total']==expected,(name,mode,response['total'],expected)
                        if mode in result:assert response==result[mode]
                        result[mode]=response
                assert result[0]==result[1],name
                with app.db() as conn:
                    conn.execute('BEGIN')
                    candidates=lab.candidates(conn,[paging.fold(params[k].strip()) for k in ('q','local') if params.get(k,'').strip()])
                assert not lab._DISABLED.is_set(),name
                route='indexed' if candidates is not None else 'conventional'
                assert route==expected_route,(name,route,expected_route)
                a,b=(statistics.median(timings[n]) for n in (0,1))
                report['cases'][name]={'original_ms':round(a,4),'hybrid_ms':round(b,4),'speedup':round(a/b,3),'route':route,'total':expected,'equal':True,'samples_ms':timings}
                print(name,json.dumps(report['cases'][name]),flush=True)
            compare('selective',{'q':key},1,'indexed')
            compare('missing',{'q':'zz-no-product-zz'},0,'indexed')
            compare('combined',{'q':key,'local':'ARTÍCULO'},1,'indexed')
            compare('frequent',{'q':'articulo'},count//2,'conventional')
            compare('short',{'q':'vo'},count//2,'conventional')
            compare('last_page',{'q':'articulo','page':count//50},count//2,'conventional')
            compare('cross_company_reference',{'q':f'VOL-{count-1:07d}'},0,'indexed')
            q(owners[1],'GET',url,status=403)
            with app.db() as conn:
                conn.execute("UPDATE products SET name='Cambio inmediato único' WHERE company_id=? AND sku=?",(co,key))
            compare('pending_change',{'q':'cambio inmediato unico'},1,'indexed')
            with app.db() as conn:
                conn.create_function('erp_fold',1,paging.fold,deterministic=True)
                conn.execute('BEGIN IMMEDIATE')
                assert lab.synchronize(conn,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)==1
            compare('synced_change',{'q':'cambio inmediato unico'},1,'indexed')
            with app.db() as conn:
                assert conn.execute('SELECT COUNT(*) FROM lab_search_dirty').fetchone()[0]==0
                assert conn.execute('PRAGMA integrity_check').fetchall()[0][0]=='ok'
                assert not conn.execute('PRAGMA foreign_key_check').fetchall()
                conn.execute("INSERT INTO lab_search_fts(lab_search_fts) VALUES('integrity-check')")
                assert conn.execute('SELECT COUNT(*) FROM lab_search_fts').fetchone()[0]==count
            report['integrity']=True
            worker=lab.SyncWorker(db,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY,paging.fold)
            # Measure the actual gates after paired searches; report failures rather
            # than resetting the latch to disguise an operational budget problem.
            start=time.perf_counter()
            report['startup_check']=lab.startup_check(worker)
            report['startup_seconds']=round(time.perf_counter()-start,6)
            report['periodic_check']=worker.periodic_check()
            report['acceleration_latched']=lab._DISABLED.is_set()
            print('GATES',json.dumps({k:report[k] for k in ('startup_check','startup_seconds','periodic_check','acceleration_latched')}),flush=True)
            if count<=10000:
                assert report['startup_check']['status']=='ok'
                assert report['periodic_check']['status']=='ok'
                assert not report['acceleration_latched']
        return report

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--count',type=int,default=1000000)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    result=run(a.count)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print('PASS',json.dumps({k:v for k,v in result.items() if k!='cases'}),flush=True)
