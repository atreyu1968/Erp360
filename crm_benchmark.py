"""Reproducible CRM performance benchmark. Synthetic data, temporary DB only."""
import argparse,json,platform,sqlite3,tempfile
from pathlib import Path
from datetime import date
from time import perf_counter
from statistics import median
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from math import ceil
import tracemalloc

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

def latency(samples):
    ordered=sorted(samples)
    return {'samples_ms':samples,'median_ms':median(samples),'p95_ms':ordered[ceil(.95*len(ordered))-1],
            'max_ms':ordered[-1]}

def concurrent_reads(workloads,requests_per_user):
    gate=Barrier(len(workloads))
    def worker(workload):
        client,path,size,weighted=workload
        gate.wait(timeout=30)
        timings=[]
        for _ in range(requests_per_user):
            start=perf_counter()
            r=client.get(path)
            timings.append(round((perf_counter()-start)*1000,3))
            if r.status_code!=200:raise AssertionError(f'HTTP {r.status_code}')
            totals=r.json()['totals']
            if totals['open_count']!=size or totals['weighted_cents']!=weighted:raise AssertionError('Concurrent tenant total mismatch')
        return timings
    tracemalloc.start()
    start=perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=len(workloads)) as pool:
            futures=[pool.submit(worker,w) for w in workloads]
            samples=[v for f in futures for v in f.result(timeout=180)]
        elapsed=perf_counter()-start
        _,peak=tracemalloc.get_traced_memory()
    finally:tracemalloc.stop()
    return {'sessions':len(workloads),'requests':len(samples),'failed':0,
            'elapsed_seconds':round(elapsed,3),'requests_per_second':round(len(samples)/elapsed,2),
            'peak_traced_python_bytes':peak,**latency(samples)}

def concurrent_writes(workloads,requests_per_user,mixed=False,tenant_totals=None):
    """Edit disjoint opportunity revisions through the authenticated API; no automatic retries."""
    gate=Barrier(len(workloads))
    def worker(w):
        client,path,records=w
        gate.wait(timeout=30)
        timings=[];statuses={};committed=[];read_times=[];previous=-1
        def read_dashboard():
            nonlocal previous
            start=perf_counter()
            response=client.get(path+'/crm/dashboard')
            read_times.append(round((perf_counter()-start)*1000,3))
            if response.status_code!=200:raise AssertionError(f'Mixed read HTTP {response.status_code}')
            d=response.json();t=d['totals'];count,weighted=tenant_totals[path]
            changed=d['stages']['propuesta']
            if (t['open_count']!=count or not previous<=changed<=count or
                d['stages']['deteccion']!=count-changed or
                t['open_cents']!=weighted*2+200*changed or t['weighted_cents']!=weighted+100*changed):
                raise AssertionError('Mixed read snapshot mismatch')
            previous=changed
        for oid,title,amount,day in records[:requests_per_user]:
            if mixed:read_dashboard()
            start=perf_counter()
            try:
                r=client.put(path+'/crm/opportunities/'+str(oid),json=dict(revision=1,title=title,amount_cents=amount+200,
                    probability_bp=5000,expected_close=day,stage='propuesta',reason='Concurrent benchmark'))
                status=str(r.status_code)
            except sqlite3.OperationalError as exc:
                code=getattr(exc,'sqlite_errorcode',0) or 0
                if code&255 not in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):raise
                status='sqlite_busy_or_locked'
            timings.append(round((perf_counter()-start)*1000,3))
            statuses[status]=statuses.get(status,0)+1
            if status=='200':committed.append((oid,amount+200))
            if mixed:read_dashboard()
        return timings,statuses,committed,read_times
    start=perf_counter()
    with ThreadPoolExecutor(max_workers=len(workloads)) as pool:
        futures=[pool.submit(worker,w) for w in workloads]
        results=[f.result(timeout=240) for f in futures]
    elapsed=perf_counter()-start
    samples=[];statuses={};committed=[];read_samples=[]
    for times,codes,rows,reads in results:
        samples.extend(times);committed.extend(rows);read_samples.extend(reads)
        for k,v in codes.items():statuses[k]=statuses.get(k,0)+v
    metrics={'sessions':len(workloads),'requests':len(samples),'successful':len(committed),
        'failed':len(samples)-len(committed),'statuses':statuses,'sqlite_busy_or_locked':statuses.get('sqlite_busy_or_locked',0),
        'revision_conflicts':statuses.get('409',0),'elapsed_seconds':round(elapsed,3),
        'requests_per_second':round(len(samples)/elapsed,2),**latency(samples)}
    if mixed:
        metrics['mixed_reads']={'requests':len(read_samples),'failed':0,'verified_snapshots':True,**latency(read_samples)}
        metrics['combined_requests_per_second']=round((len(samples)+len(read_samples))/elapsed,2)
    return metrics,dict(committed)

def run(size=1000,repeats=3,users=0,requests_per_user=3,companies=1,writes=False,mixed=False):
    if mixed:writes=True
    if not 1<=size<=20000 or not 1<=repeats<=10 or not 0<=users<=25 or not 1<=requests_per_user<=20 or not 1<=companies<=5 or (companies>1 and users<companies):raise ValueError('Invalid benchmark parameters')
    if writes and (not users or size<ceil(users/companies)*requests_per_user):raise ValueError('Insufficient distinct opportunities for writing workload')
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
                directory=client.get(pa+'/users');directory.raise_for_status();uid=directory.json()[0]['id']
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
                    result={'environment':{'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,'platform':platform.platform()},
                            'opportunities':size,'teams':len(tids),'repetitions':repeats,'equivalent':True,
                            'individual_assignments':old,'batch_assignments':new,'dashboard':dm,'forecast':fm}
                if users:
                    from contextlib import ExitStack
                    with ExitStack() as stack:
                        tenants=[(client,pa,size,size*5000)]
                        # Each extra tenant has a distinct monetary total, even for equal record counts.
                        for n in range(1,companies):
                            admin_email=f'benchmark-admin-{n}@example.org'
                            tenant=post(root,'/api/companies',dict(name=f'Synthetic tenant {n}',tax_id=f'BENCH-{n}',region='IGIC',admin_email=admin_email,admin_password=pw))['id']
                            administrator=stack.enter_context(TestClient(erp.app,headers={'X-ERP-Request':'1'}))
                            post(administrator,'/api/login',dict(email=admin_email,password=pw))
                            path='/api/c/'+str(tenant)
                            directory=administrator.get(path+'/users');directory.raise_for_status();actor=directory.json()[0]['id']
                            contact=post(administrator,path+'/contacts',dict(kind='cliente',name=f'Synthetic customer {n}'))['id']
                            team=post(administrator,path+'/crm/teams',dict(code='B',name=f'Team tenant {n}',center_id=None,leader_id=actor,members=[actor],active=True,reason='Benchmark'))['id']
                            amount=10000+n*2000
                            with erp.db() as c:
                                c.execute('BEGIN IMMEDIATE')
                                for k in range(size):
                                    oid=c.execute('INSERT INTO crm_opportunities(company_id,contact_id,created_by) VALUES(?,?,?)',(tenant,contact,actor)).lastrowid
                                    c.execute("""INSERT INTO crm_opportunity_events(company_id,opportunity_id,revision,title,amount_cents,probability_bp,expected_close,stage,reason,actor)
                                        VALUES(?,?,1,?,?,5000,?,'deteccion','Benchmark',?)""",(tenant,oid,f'Opportunity {k}',amount,today,actor))
                                    c.execute("""INSERT INTO crm_assignment_events(company_id,opportunity_id,revision,team_id,owner_id,reason,actor)
                                        VALUES(?,?,1,?,?,'Benchmark',?)""",(tenant,oid,team,actor,actor))
                            tenants.append((administrator,path,size,size*(amount//2)))
                        workloads=[];write_workloads=[];denied=0
                        tenant_positions={}
                        for n in range(users):
                            administrator,path,expected,weighted=tenants[n%companies]
                            email='benchmark-reader-'+str(n)+'@example.org'
                            reader=post(administrator,path+'/users',dict(email=email,password=pw,role='consulta'))['id']
                            rights={k:'none' for k in erp.MODULES};rights.update(crm='read',clientes='read')
                            changed=administrator.put(path+'/users/'+str(reader),json=dict(role='consulta',permissions=rights))
                            changed.raise_for_status()
                            session=stack.enter_context(TestClient(erp.app,headers={'X-ERP-Request':'1'}))
                            post(session,'/api/login',dict(email=email,password=pw))
                            for _,foreign,_,_ in tenants:
                                if foreign!=path:
                                    if session.get(foreign+'/crm/dashboard').status_code!=403:raise AssertionError('Tenant isolation failed')
                                    denied+=1
                            workloads.append((session,path+'/crm/dashboard',expected,weighted))
                            if writes:
                                position=tenant_positions.get(path,0)
                                tenant_positions[path]=position+requests_per_user
                                with erp.db() as c:
                                    records=[tuple(x) for x in c.execute("""SELECT o.id,e.title,e.amount_cents,e.expected_close
                                        FROM crm_opportunities o JOIN crm_opportunity_events e ON e.company_id=o.company_id AND e.opportunity_id=o.id
                                        WHERE o.company_id=? AND e.revision=1 ORDER BY o.id LIMIT ? OFFSET ?""",
                                        (int(path.rsplit('/',1)[1]),requests_per_user,position))]
                                if len(records)!=requests_per_user:raise AssertionError('Insufficient write records')
                                write_workloads.append((session,path,records))
                        result['concurrent_dashboard']=concurrent_reads(workloads,requests_per_user)
                        result['concurrent_dashboard'].update(companies=companies,total_opportunities=size*companies,cross_tenant_denials=denied,
                            expected_weighted_cents=[t[3] for t in tenants])
                        if writes:
                            for n,(session,path,records) in enumerate(write_workloads):
                                administrator=tenants[n%companies][0]
                                directory=administrator.get(path+'/users');directory.raise_for_status()
                                email='benchmark-reader-'+str(n)+'@example.org'
                                reader=next(u['id'] for u in directory.json() if u['email']==email)
                                rights={k:'none' for k in erp.MODULES};rights.update(crm='write',clientes='read')
                                administrator.put(path+'/users/'+str(reader),json=dict(role='consulta',permissions=rights)).raise_for_status()
                            metrics,committed=concurrent_writes(write_workloads,requests_per_user,mixed,
                                {path:(count,weighted) for _,path,count,weighted in tenants})
                            with erp.db() as c:
                                for _,path,records in write_workloads:
                                    tenant=int(path.rsplit('/',1)[1])
                                    for oid,title,amount,day in records:
                                        history=c.execute('SELECT revision,amount_cents FROM crm_opportunity_events WHERE company_id=? AND opportunity_id=? ORDER BY revision',(tenant,oid)).fetchall()
                                        expected=[(1,amount)]+([(2,committed[oid])] if oid in committed else [])
                                        if [tuple(row) for row in history]!=expected:raise AssertionError('Write history mismatch')
                            for administrator,path,count,weighted in tenants:
                                changed=sum(oid in committed for _,p,records in write_workloads if p==path for oid,*_ in records)
                                response=administrator.get(path+'/crm/dashboard');response.raise_for_status()
                                totals=response.json()['totals']
                                if totals['open_count']!=count or totals['weighted_cents']!=weighted+100*changed:raise AssertionError('Write tenant total mismatch')
                            result['concurrent_writes']={**metrics,'verified_histories':True,'verified_tenant_totals':True}
                return result
        finally:erp.DB=original

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--size',type=int,default=1000)
    p.add_argument('--repeats',type=int,default=3)
    p.add_argument('--users',type=int,default=0)
    p.add_argument('--requests-per-user',type=int,default=3)
    p.add_argument('--companies',type=int,default=1)
    p.add_argument('--writes',action='store_true',help='Also benchmark disjoint opportunity updates')
    p.add_argument('--mixed',action='store_true',help='Interleave authenticated dashboard reads with writes')
    a=p.parse_args()
    print(json.dumps(run(a.size,a.repeats,a.users,a.requests_per_user,a.companies,a.writes,a.mixed),indent=2,ensure_ascii=False))
