"""Read-only company-scoped management readiness. Sampled checks are not certification."""
from fastapi import Request,HTTPException
from management_dashboard import access,allowed,economics
from management_budgets import verified as budget_verified,normalize as budget_normalize
from management_analytics import source,verified as allocation_verified,compute_report,get_dimension
from management_allocations import verified as rule_verified,verify_batch
from management_projects import verified as project_verified
from management_kpis import verified as kpi_verified,METRICS
from management_budget_core import compute as budget_compute

LIMIT=200

def register_review(g):
    globals().update({k:g[k] for k in ('app','db','permit','rows')})
    app.add_api_route('/api/c/{co}/management/review',review,methods=['GET'])
    app.add_api_route('/api/c/{co}/management/review/options',options,methods=['GET'])

def review_access(c,r,co):
    u=access(c,r,co)
    for k in ('contabilidad','analitica'):permit(c,u,co,k)
    return u

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');review_access(c,r,co)
        return {'years':rows(c,'SELECT id,label,start_date,end_date FROM accounting_years WHERE company_id=? ORDER BY start_date DESC',(co,)),
            'dimensions':rows(c,'SELECT id,code,name FROM analytic_dimensions WHERE company_id=? ORDER BY code',(co,))}

def previous(c,table,v,keys):
    return c.execute('SELECT * FROM '+table+' WHERE '+' AND '.join(k+'=?' for k in keys)+' AND revision=?',
        tuple(v[k] for k in keys)+(v['revision']-1,)).fetchone()

def sequence(c,table,v,keys,approval=False):
    p=previous(c,table,v,keys)
    if v['revision']>1 and not p:raise ValueError('missing predecessor')
    if 'reason' in v.keys() and not 1<=len(v['reason'].strip())<=500:raise ValueError('reason')
    if approval and v['state']=='approved' and (not p or p['state']!='draft' or p['actor']==v['actor'] or p['snapshot']!=v['snapshot'] or p['digest']!=v['digest']):
        raise ValueError('approval')

def check_budget(c,v):
    x=budget_verified(v)
    b=c.execute('SELECT year_id FROM management_budgets WHERE company_id=? AND id=?',(v['company_id'],v['budget_id'])).fetchone()
    if not b or b['year_id']!=x['year_id'] or budget_normalize(c,v['company_id'],x['year_id'],x['items'],False)!=x['items']:raise ValueError('budget scope')
    sequence(c,'management_budget_revisions',v,('company_id','budget_id'),True)

def check_allocation(c,v):
    co=v['company_id'];get_dimension(c,co,v['dimension_id'])
    l,j=source(c,co,v['line_id']);allocation_verified(c,v,l,j)
    sequence(c,'analytic_allocations',v,('company_id','dimension_id','line_id'))

def check_rule(c,v):
    rule_verified(c,v)
    sequence(c,'analytic_rules',v,('company_id','dimension_id','code'))
    a=c.execute('SELECT * FROM analytic_rule_approvals WHERE company_id=? AND rule_id=?',(v['company_id'],v['id'])).fetchone()
    if a and (a['actor']==v['actor'] or not 1<=len(a['reason'].strip())<=500):raise ValueError('approval')

def check_project(c,v):
    project_verified(c,v)
    sequence(c,'project_budget_events',v,('company_id','year_id','dimension_id','value_id'),True)

def check_goal(c,v):
    kpi_verified(v);sequence(c,'management_kpi_goals',v,('company_id','metric','start_date','end_date'))

def sample(c,table,where,args,order,fn):
    n=c.execute('SELECT COUNT(*) FROM '+table+' WHERE '+where,args).fetchone()[0]
    records=c.execute('SELECT * FROM '+table+' WHERE '+where+' ORDER BY '+order+' LIMIT ?',(*args,LIMIT)).fetchall()
    errors=0
    for v in records:
        try:fn(c,v)
        except (HTTPException,ValueError,TypeError,KeyError,IndexError):errors+=1
    return {'total':n,'checked':len(records),'errors':errors,'status':'issues' if errors else 'partial' if n>len(records) else 'ok'}

def inspect_company(c,u,co,year_id,dimension_id):
    checks={}
    for key,table,order,fn in [
        ('budgets','management_budget_revisions','budget_id DESC,revision DESC',check_budget),
        ('allocations','analytic_allocations','id DESC',check_allocation),
        ('rules','analytic_rules','id DESC',check_rule),
        ('batches','analytic_rule_batches','id DESC',lambda c,v:verify_batch(c,v)),
        ('projects','project_budget_events','created DESC,revision DESC',check_project)]:
        checks[key]=sample(c,table,'company_id=?',(co,),order,fn)
    metrics=[k for k,v in METRICS.items() if allowed(c,u,co,*v[3])]
    if metrics:
        checks['goals']=sample(c,'management_kpi_goals','company_id=? AND metric IN ('+','.join('?' for _ in metrics)+')',(co,*metrics),'created DESC,revision DESC',check_goal)
    else:checks['goals']={'status':'restricted'}
    # Each approved plan is scoped to the selected exercise, but compare one latest plan only.
    reconciliation={'status':'selection_required'}
    if year_id is not None and dimension_id is not None:
        try:
            a=compute_report(c,co,dimension_id,year_id)
            m=a['scope'];e=economics(c,co,year_id,m['start'],m['end'],m['as_of'])
            totals=a['totals'];diff={k:totals[k]-e[k] for k in ('income_cents','expense_cents','margin_cents')}
            b=c.execute("""SELECT v.* FROM management_budget_revisions v JOIN management_budgets b
              ON b.company_id=v.company_id AND b.id=v.budget_id WHERE b.company_id=? AND b.year_id=? AND v.state='approved'
              ORDER BY b.id DESC,v.revision DESC LIMIT 1""",(co,year_id)).fetchone()
            budget_diff=None
            if b:
                check_budget(c,b)
                d=budget_compute(c,co,year_id,budget_verified(b)['items'],m['as_of'])
                budget_diff={k:d['totals']['actual_'+k]-e[k] for k in diff}
            ok=not any(diff.values()) and (budget_diff is None or not any(budget_diff.values()))
            reconciliation={'status':'ok' if ok else 'issues','scope':m,'dimension_id':dimension_id,'allocation_cut':a['allocation_cut'],
                'lines':a['line_count'],'fully_allocated_lines':a['fully_allocated_lines'],'analytic_difference':diff,
                'budget_difference':budget_diff,'budget_revision':b['revision'] if b else None,'budget_id':b['budget_id'] if b else None}
        except HTTPException as e:
            if e.status_code not in (404,409,422,503):raise
            reconciliation={'status':'unavailable','reason':'Ámbito no verificable o superior al límite del motor.'}
        except (ValueError,TypeError,KeyError,IndexError):
            reconciliation={'status':'issues','reason':'Datos incompatibles en la conciliación.'}
    states=[v['status'] for v in checks.values()]+[reconciliation['status']]
    state='issues' if 'issues' in states else 'incomplete' if any(v!='ok' for v in states) else 'ok'
    return {'checks':checks,'reconciliation':reconciliation,'status':state,'sample_limit':LIMIT,'commercial_ready':False,
        'note':'Diagnóstico de gestión de solo lectura. Hasta 200 eventos por familia; no es auditoría completa ni certificación comercial. Objetivos KPI limitados a fuentes autorizadas. Una dimensión por conciliación; no sumar dimensiones. Sin presupuesto aprobado no se realiza esa comparación.'}

def review(co:int,r:Request,year_id:int|None=None,dimension_id:int|None=None):
    if (year_id is None)!=(dimension_id is None):raise HTTPException(422,'Selecciona ejercicio y dimensión conjuntamente')
    with db() as c:
        c.execute('BEGIN');u=review_access(c,r,co)
        return inspect_company(c,u,co,year_id,dimension_id)
