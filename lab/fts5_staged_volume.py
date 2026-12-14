"""Disposable staged-audit benchmark. No live database path accepted."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def run(count):
    if count not in (10000,1000000):raise ValueError('unsupported benchmark volume')
    with tempfile.TemporaryDirectory(prefix='erp360-staged-') as td:
        db=Path(td)/'fixture.sqlite3'
        os.environ.update(ERP_DB=str(db),ERP360_LAB_FTS5='0',ERP360_LAB_FTS5_SYNC='0')
        import app,paging,lab_catalogue_search as lab
        from lab.fts5_staged_audit import inspect_snapshot, final_gate, copy_gate
        assert app.DB==db
        app.init()
        with app.db() as c:
            companies=[c.execute('INSERT INTO companies(name,tax_id,region) VALUES(?,?,?)',(name,name,region)).lastrowid for name,region in [('Lab A','IGIC'),('Lab B','IVA')]]
        for lo in range(0,count,10000):
            with app.db() as c:
                c.executemany('INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,?,?,?,?)',((companies[i%2],f'VOL-{i:07d}',f'Artículo sintético {i:07d}',10000,700 if i%2==0 else 2100) for i in range(lo,min(lo+10000,count))))
        start=time.monotonic()
        with app.db() as c:
            c.create_function('erp_fold',1,paging.fold,deterministic=True)
            c.execute('BEGIN IMMEDIATE')
            lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
        build=time.monotonic()-start
        worker=lab.SyncWorker(db,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY,paging.fold)
        # A writer can reserve the database throughout the read-only diagnosis.
        with app.db() as c:
            c.execute('BEGIN IMMEDIATE')
            result=inspect_snapshot(worker,max_seconds=90)
        result.update(products=count,build_seconds=round(build,6),reserved_writer_test=True,production_ready=False)
        if count==10000:
            assert result['status']=='verified_snapshot' and result['products_checked']==count,result
        if result['status']=='verified_snapshot':
            assert result['products_checked']==count,result
        assert not result['activation_authorized']
        result['final_gate']=final_gate(worker)
        if count==10000:assert result['final_gate']['status']=='eligible_under_lock',result
        assert not result['final_gate']['activation_authorized']
        result['copy_gate']=copy_gate(worker,Path(td))
        if count==10000:assert result['copy_gate']['status']=='eligible_under_lock',result
        assert not result['copy_gate']['activation_authorized']
        assert not list(Path(td).glob('fts-audit-*'))
        return result

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--count',type=int,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    result=run(a.count)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print('STAGED',json.dumps(result),flush=True)
