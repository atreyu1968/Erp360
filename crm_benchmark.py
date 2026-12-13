"""Reproducible CRM performance benchmark. Synthetic data, temporary DB only."""
import argparse,json,platform,sqlite3,tempfile
from pathlib import Path
from datetime import date
from time import perf_counter
from statistics import median

def measure(c,fn,repeats):
    elapsed=[];counts=[];value=None
    for _ in range(repeats):
        statements=0
        def count(sql):
            nonlocal statements
            statements+=1
        c.set_trace_callback(count)
        start=perf_counter()
        try:value=fn()
        finally:
            elapsed.append(round((perf_counter()-start)*1000,3))
            c.set_trace_callback(None)
        counts.append(statements)
    return value,{'median_ms':median(elapsed),'samples_ms':elapsed,'sql_statements':counts}

def run(size=1000,repeats=3):
    if not 1<=size<=20000 or not 1<=repeats<=10:raise ValueError('Invalid benchmark size/repetitions')
    import app as erp
    from fastapi.testclient import TestClient
    from crm_teams import current_assignment,bulk_assignments
    from crm_dashboard import build as dashboard
    from crm_forecast import build as forecast
    original=erp.DB
    with tempfile.TemporaryDirectory(prefix='erp360-crm-benchmark-') as tmp:
        erp.DB=Path(tmp)/'synthetic.sqlite3'
        try:
            erp.init()
            with TestClient(erp.app,headers={'X-ERP-Request':'1'}) as root, TestClient(erp.app,headers={'X-ERP-Request':'1'}) as client:
                pw='Synthetic-Benchmark-2026!'
                def post(c,path,body):
                    r=c.post(path,json=body)
                    if r.status_code!=200:raise RuntimeError(f'{path}: {r.status_code} {r.text[:300]}')
                    return r.json()
                post(root,'/api/setup',dict(email='benchmark-root@example.org',password=pw))
                co=post(root,'/api/companies',dict(name='Synthetic benchmark',tax_id='BENCH',region='IGIC',admin_email='benchmark-admin@example.org',admin_password=pw))['id']
                post(client,'/api/login',dict(email='benchmark-admin@example.org',password=pw))
                pa='/api/c/'+str(co)
                users=client.get(pa+'/users');users.raise_for_status();uid=users.json()[0]['id']
                cid=post(client,pa+'/contacts',dict(kind='cliente',name='Synthetic customer'))['id']
                tids=[]
                for n in range(min(10,size)):
                    tids.append(post(client,pa+'/crm/teams',dict(code='B'+str(n),name='Team '+str(n),center_id=None,leader_id=uid,members=[uid],active=True,reason='Benchmark'))['id'])
                today=date.today().isoformat()
                with erp.db() as c:
                    c.execute('BEGIN IMMEDIATE')
                    ids=[]
                    for n in range(size):
                        i=c.execute('INSERT INTO crm_opportunities(company_id,contact_id,created_by) VALUES(?,?,?)',(co,cid,uid)).lastrowid
                        ids.append(i)
                        c.execute("""INSERT INTO crm_opportunity_events(company_id,opportunity_id,revision,title,amount_cents,probability_bp,expected_close,stage,reason,actor)
                            VALUES(?,?,1,?,10000,5000,?,'deteccion','Benchmark',?)""",(co,i,'Opportunity '+str(n),today,uid))
                        c.execute("""INSERT INTO crm_assignment_events(company_id,opportunity_id,revision,team_id,owner_id,reason,actor)
                            VALUES(?,?,1,?,?,'Benchmark',?)""",(co,i,tids[n%len(tids)],uid,uid))
                with erp.db() as c:
                    c.execute('BEGIN')
                    baseline,old=measure(c,lambda:{i:current_assignment(c,co,i) for i in ids},repeats)
                    batch,new=measure(c,lambda:bulk_assignments(c,co,ids),repeats)
                    if baseline!=batch:raise AssertionError('Assignment mismatch')
                    dash,dm=measure(c,lambda:dashboard(c,co),repeats)
                    fc,fm=measure(c,lambda:forecast(c,co,months=1),repeats)
                    if dash['totals']['open_count']!=size or fc['totals']['open_count']!=size:raise AssertionError('Report count mismatch')
                    if dash['totals']['weighted_cents']!=size*5000 or fc['totals']['base_cents']!=size*5000:raise AssertionError('Report arithmetic mismatch')
                    return {'environment':{'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,'platform':platform.platform()},
                            'opportunities':size,'teams':len(tids),'repetitions':repeats,'equivalent':True,
                            'individual_assignments':old,'batch_assignments':new,'dashboard':dm,'forecast':fm}
        finally:erp.DB=original

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--size',type=int,default=1000)
    p.add_argument('--repeats',type=int,default=3)
    a=p.parse_args()
    print(json.dumps(run(a.size,a.repeats),indent=2,ensure_ascii=False))
