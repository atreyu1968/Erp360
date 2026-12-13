"""Project economics over a chosen analytic dimension; no financial journal writes."""
import json
from fastapi import Request,HTTPException,Response
from accounting_periods import get_year
from management_budgets import canonical,hash_of,label,access as budget_access
from management_analytics import get_dimension,catalog,source,selection,latest,verified as analytic_verified,amount,MAX_LINES
from management_budget_core import direction
from management_variances import ratio
from accounting_reports import sheet,xlsx,pdf

def register_projects(g):
    globals().update({k:g[k] for k in ('app','db','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS project_budget_events(
          company_id INTEGER NOT NULL,year_id INTEGER NOT NULL,dimension_id INTEGER NOT NULL,value_id INTEGER NOT NULL,
          revision INTEGER NOT NULL CHECK(revision>0),state TEXT NOT NULL CHECK(state IN ('draft','approved')),
          snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),reason TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,year_id,dimension_id,value_id,revision),
          FOREIGN KEY(company_id,year_id) REFERENCES accounting_years(company_id,id),
          FOREIGN KEY(company_id,dimension_id,value_id) REFERENCES analytic_values(company_id,dimension_id,id))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS project_budget_no_{op.lower()} BEFORE {op} ON project_budget_events
              BEGIN SELECT RAISE(ABORT,'Historial de proyecto protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS project_budget_sequence BEFORE INSERT ON project_budget_events
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM project_budget_events p WHERE p.company_id=NEW.company_id
              AND p.year_id=NEW.year_id AND p.dimension_id=NEW.dimension_id AND p.value_id=NEW.value_id),1)
          OR (NEW.state='approved' AND NOT EXISTS(SELECT 1 FROM project_budget_events p WHERE p.company_id=NEW.company_id
              AND p.year_id=NEW.year_id AND p.dimension_id=NEW.dimension_id AND p.value_id=NEW.value_id
              AND p.revision=NEW.revision-1 AND p.state='draft' AND p.actor<>NEW.actor AND p.snapshot=NEW.snapshot AND p.digest=NEW.digest))
          BEGIN SELECT RAISE(ABORT,'Secuencia de proyecto incompatible'); END""")
        c.execute('PRAGMA user_version=93')
    g['migrate']=migrate
    root='/api/c/{co}/management/projects'
    for method,suffix,fn in [('GET','/options',options),('GET','/{i}/budget',detail),('PUT','/{i}/budget',revise),
        ('POST','/{i}/approve',approve),('GET','/{i}/report',report),('GET','/{i}/report/export',export)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def access(c,r,co,write=False,approval=False):
    u=budget_access(c,r,co,write,approval);permit(c,u,co,'analitica');return u

def identity(c,co,year,dim,i):
    y=get_year(c,co,year);d=get_dimension(c,co,dim)
    v=c.execute('SELECT id,code,name FROM analytic_values WHERE company_id=? AND dimension_id=? AND id=?',(co,dim,i)).fetchone()
    if not v:raise HTTPException(404,'Proyecto fuera de ámbito')
    return y,dict(d),dict(v)

def periods(c,co,year):
    return [dict(v) for v in c.execute('SELECT id,ordinal,start_date,end_date FROM accounting_periods WHERE company_id=? AND year_id=? ORDER BY ordinal',(co,year))]

def normalize(c,co,year,items):
    valid={v['id'] for v in periods(c,co,year)}
    if not isinstance(items,list) or not 1<=len(items)<=len(valid):raise HTTPException(422,'Partidas presupuestarias inválidas')
    seen=set();out=[]
    for v in items:
        if not isinstance(v,dict) or set(v)!={'period_id','income_cents','expense_cents'} or any(type(v[k]) is not int for k in v):raise HTTPException(422,'Partida inválida')
        if v['period_id'] not in valid:raise HTTPException(404,'Período fuera del ejercicio')
        if v['period_id'] in seen or any(not 0<=v[k]<=10**12 for k in ('income_cents','expense_cents')):raise HTTPException(422,'Período duplicado o importe inválido')
        seen.add(v['period_id']);out.append(dict(v))
    return sorted(out,key=lambda v:v['period_id'])

def event(c,co,year,dim,i,revision=None,approved=False):
    sql='SELECT * FROM project_budget_events WHERE company_id=? AND year_id=? AND dimension_id=? AND value_id=?'
    args=[co,year,dim,i]
    if revision is not None:sql+=' AND revision=?';args.append(revision)
    elif approved:sql+=" AND state='approved'"
    return c.execute(sql+' ORDER BY revision DESC LIMIT 1',args).fetchone()

def verified(c,v):
    if hash_of(v['snapshot'])!=v['digest']:raise HTTPException(503,'Presupuesto de proyecto no verificable')
    d=json.loads(v['snapshot'])
    identity(c,v['company_id'],v['year_id'],v['dimension_id'],v['value_id'])
    expected={'year_id':v['year_id'],'dimension_id':v['dimension_id'],'value_id':v['value_id'],'currency':'EUR',
        'items':normalize(c,v['company_id'],v['year_id'],d['items'])}
    if expected!=d:raise HTTPException(503,'Presupuesto histórico incompatible')
    return d

def save(c,u,co,year,dim,i,revision,state,x,reason):
    raw=canonical(x);sha=hash_of(raw)
    c.execute('INSERT INTO project_budget_events(company_id,year_id,dimension_id,value_id,revision,state,snapshot,digest,reason,actor) VALUES(?,?,?,?,?,?,?,?,?,?)',
      (co,year,dim,i,revision,state,raw,sha,reason,u['id']))
    audit(c,u,co,'management.project.'+state,f'{year}/{dim}/{i}/{revision}')
    return {'revision':revision,'state':state,'digest':sha}

def options(co:int,r:Request,year_id:int,dimension_id:int):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);get_year(c,co,year_id);d=get_dimension(c,co,dimension_id)
        return {'dimension':dict(d),'periods':periods(c,co,year_id),'items':rows(c,"""SELECT v.id,v.code,v.name,
          (SELECT MAX(revision) FROM project_budget_events e WHERE e.company_id=v.company_id AND e.dimension_id=v.dimension_id AND e.value_id=v.id AND e.year_id=?) revision,
          (SELECT MAX(revision) FROM project_budget_events e WHERE e.company_id=v.company_id AND e.dimension_id=v.dimension_id AND e.value_id=v.id AND e.year_id=? AND e.state='approved') approved_revision
          FROM analytic_values v WHERE v.company_id=? AND v.dimension_id=? ORDER BY v.code""",(year_id,year_id,co,dimension_id))}

def detail(co:int,i:int,r:Request,year_id:int,dimension_id:int,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);y,d,p=identity(c,co,year_id,dimension_id,i)
        h=event(c,co,year_id,dimension_id,i);v=event(c,co,year_id,dimension_id,i,revision) if revision is not None else h
        if revision is not None and not v:raise HTTPException(404,'Revisión inexistente')
        a=event(c,co,year_id,dimension_id,i,approved=True)
        return {'project':p,'dimension':d,'year_id':year_id,'year_label':y['label'],'periods':periods(c,co,year_id),
            'snapshot':verified(c,v) if v else None,'revision':v['revision'] if v else 0,'state':v['state'] if v else None,
            'digest':v['digest'] if v else None,'own':bool(v and v['actor']==u['id']),'latest_revision':h['revision'] if h else 0,
            'approved_revision':a['revision'] if a else None,'history':rows(c,"""SELECT revision,state,reason,actor,created FROM project_budget_events
            WHERE company_id=? AND year_id=? AND dimension_id=? AND value_id=? ORDER BY revision DESC LIMIT 100""",(co,year_id,dimension_id,i))}

def revise(co:int,i:int,r:Request,year_id:int,dimension_id:int,d:dict):
    if set(d)!={'revision','items','reason'} or type(d['revision']) is not int:raise HTTPException(422,'Revisión inválida')
    reason=label(d['reason'],500)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);identity(c,co,year_id,dimension_id,i)
        v=event(c,co,year_id,dimension_id,i);rev=v['revision'] if v else 0
        if d['revision']!=rev:raise HTTPException(409,'Revisión modificada')
        x={'year_id':year_id,'dimension_id':dimension_id,'value_id':i,'currency':'EUR','items':normalize(c,co,year_id,d['items'])}
        if v and x==verified(c,v):raise HTTPException(409,'Sin cambios')
        return save(c,u,co,year_id,dimension_id,i,rev+1,'draft',x,reason)

def approve(co:int,i:int,r:Request,year_id:int,dimension_id:int,d:dict):
    if set(d)!={'revision','digest','reason'} or type(d['revision']) is not int:raise HTTPException(422,'Revisión inválida')
    reason=label(d['reason'],500)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,approval=True);identity(c,co,year_id,dimension_id,i)
        v=event(c,co,year_id,dimension_id,i)
        if not v or v['revision']!=d['revision'] or v['digest']!=d['digest'] or v['state']!='draft':raise HTTPException(409,'Revisión no aprobable')
        if v['actor']==u['id']:raise HTTPException(403,'Se requiere otro responsable')
        return save(c,u,co,year_id,dimension_id,i,v['revision']+1,'approved',verified(c,v),reason)

def metrics():
    return dict(income_cents=0,expense_cents=0,rule_expense_cents=0,other_expense_cents=0)
def finish(v):
    return {**v,'margin_cents':v['income_cents']-v['expense_cents']}

def compute(c,co,year,dim,i,revision,first,last,as_of,allocation_cut):
    y,d,p=identity(c,co,year,dim,i);ps=periods(c,co,year)
    if not ps:raise HTTPException(409,'Ejercicio sin períodos')
    first=ps[0]['ordinal'] if first is None else first;last=ps[-1]['ordinal'] if last is None else last
    if first>last or first not in {v['ordinal'] for v in ps} or last not in {v['ordinal'] for v in ps}:raise HTTPException(422,'Intervalo inválido')
    selected=[v for v in ps if first<=v['ordinal']<=last]
    meta,where,args=selection(c,co,year,selected[0]['start_date'],selected[-1]['end_date'],None,as_of)
    maximum=c.execute('SELECT COALESCE(MAX(id),0) FROM analytic_allocations WHERE company_id=? AND dimension_id=?',(co,dim)).fetchone()[0]
    cut=maximum if allocation_cut is None else allocation_cut
    if not 0<=cut<=maximum:raise HTTPException(422,'Corte analítico inválido')
    v=event(c,co,year,dim,i,revision,approved=True)
    if revision is not None and not v:raise HTTPException(404,'Revisión inexistente')
    x=verified(c,v) if v else None
    plan={a['period_id']:a for a in x['items']} if x else {}
    ids=c.execute('SELECT l.id FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE '+where+
        " AND substr(l.account_code,1,1) IN ('6','7') ORDER BY j.number,l.ordinal LIMIT ?",args+[MAX_LINES+1]).fetchall()
    if len(ids)>MAX_LINES:raise HTTPException(422,'Acota el intervalo: máximo 5000 partidas')
    actual={a['id']:metrics() for a in selected};company=metrics();unassigned=metrics();other=metrics()
    for row in ids:
        l,j=source(c,co,row['id']);e=latest(c,co,dim,l['id'],cut)
        items=analytic_verified(c,e,l,j)['items'] if e else []
        signed=amount(l);sign=1 if signed>=0 else -1;k=direction(l['account_code'])+'_cents'
        own=sum(a['cents'] for a in items if a['value_id']==i)*sign
        assigned=sum(a['cents'] for a in items)*sign
        company[k]+=signed;unassigned[k]+=signed-assigned;other[k]+=assigned-own
        a=actual[j['period_id']];a[k]+=own
        if k=='expense_cents':
            rule=e and c.execute('SELECT 1 FROM analytic_rule_batch_items WHERE event_id=?',(e['id'],)).fetchone()
            a['rule_expense_cents' if rule else 'other_expense_cents']+=own
    result=[];tot=metrics();pi=pe=0;planned_periods=0
    for p0 in selected:
        a=actual[p0['id']];b=plan.get(p0['id']);bp=b['income_cents'] if b else 0;be=b['expense_cents'] if b else 0
        if b:planned_periods+=1
        for k in tot:tot[k]+=a[k]
        pi+=bp;pe+=be
        result.append({**p0,**finish(a),'budgeted':b is not None,'planned_income_cents':bp if x else None,'planned_expense_cents':be if x else None,
            'variance_cents':a['income_cents']-a['expense_cents']-bp+be if x else None})
    for k in ('income_cents','expense_cents'):
        if tot[k]+unassigned[k]+other[k]!=company[k]:raise HTTPException(503,'Conciliación de proyecto incorrecta')
    if tot['rule_expense_cents']+tot['other_expense_cents']!=tot['expense_cents']:raise HTTPException(503,'Origen de costes incompatible')
    return {'project':p,'dimension':d,'year_label':y['label'],'scope':meta,'first':first,'last':last,'period_options':ps,'periods':result,
        'allocation_cut':cut,'latest_allocation_cut':maximum,'revision':v['revision'] if v else None,'state':v['state'] if v else None,
        'digest':v['digest'] if v else None,'planned_periods':planned_periods,'totals':{**finish(tot),
          'planned_income_cents':pi if x else None,'planned_expense_cents':pe if x else None,'planned_margin_cents':pi-pe if x else None,
          'variance_cents':tot['income_cents']-tot['expense_cents']-pi+pe if x else None,
          'expense_execution_bp':ratio(tot['expense_cents'],pe) if x else None},
        'reconciliation':{'company':finish(company),'other_values':finish(other),'unassigned':finish(unassigned)},
        'currency':'EUR','note':'Proyecto exacto dentro de una dimensión. Resultado de grupos 6/7; no flujo de caja. Costes por regla no equivalen necesariamente a costes indirectos. Períodos sin plan se consideran cero solo si existe revisión de presupuesto.'}

def report(co:int,i:int,r:Request,year_id:int,dimension_id:int,revision:int|None=None,first:int|None=None,last:int|None=None,as_of:int|None=None,allocation_cut:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return compute(c,co,year_id,dimension_id,i,revision,first,last,as_of,allocation_cut)

def export(co:int,i:int,r:Request,year_id:int,dimension_id:int,format:str,revision:int|None=None,first:int|None=None,last:int|None=None,as_of:int|None=None,allocation_cut:int|None=None):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=compute(c,co,year_id,dimension_id,i,revision,first,last,as_of,allocation_cut)
        company=one(c,'SELECT name FROM companies WHERE id=?',(co,))
        meta={'informe':'Resultado económico por proyecto','empresa':company['name'],'ejercicio':d['year_label'],'proyecto':d['project']['code']+' · '+d['project']['name'],
          'dimensión':d['dimension']['code'],'revisión':d['revision'],'estado':d['state'],'corte_contable':d['scope']['as_of'],'corte_analítico':d['allocation_cut'],
          'desde':d['scope']['start'],'hasta':d['scope']['end'],'huella_presupuesto':d['digest'],'huella_datos':hash_of(canonical(d)),'alcance':d['note']}
    heads=['Ingresos (EUR)','Gastos (EUR)','Resultado (EUR)','Gastos por regla (EUR)','Otros gastos (EUR)','Ingresos previstos (EUR)','Gastos previstos (EUR)','Desviación (EUR)']
    keys=('income_cents','expense_cents','margin_cents','rule_expense_cents','other_expense_cents','planned_income_cents','planned_expense_cents','variance_cents')
    vals=lambda v:[v[k] for k in keys]
    docs=[sheet('Resumen',heads,[vals(d['totals'])]),sheet('Períodos',['Período','Presupuestado']+heads,[[v['ordinal'],'Sí' if v['budgeted'] else 'No']+vals(v) for v in d['periods']]),
          sheet('Conciliación',['Ámbito','Ingresos (EUR)','Gastos (EUR)','Resultado (EUR)'],[[k,v['income_cents'],v['expense_cents'],v['margin_cents']] for k,v in [('Proyecto',d['totals']),*d['reconciliation'].items()]])]
    raw=xlsx(meta,docs) if format=='xlsx' else pdf(meta,docs,footer='ERP360 · Informe interno de gestión · EUR')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co);audit(c,u,co,'management.project.export',meta['huella_datos'])
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
        headers={'Content-Disposition':f'attachment; filename="ERP360-proyecto-{i}.{format}"','Cache-Control':'no-store'})
