"""Read-only budget execution reporting; exact periods and journal cutoff."""
from fastapi import Request,HTTPException,Response
from management_budgets import access,header,latest,verified,normalize,canonical,hash_of
from management_budget_core import compute
from accounting_reports import sheet,xlsx,pdf

FIELDS=('planned_income_cents','planned_expense_cents','actual_income_cents','actual_expense_cents')
def register_variances(g):
    globals().update({k:g[k] for k in ('app','db','one','rows','audit')})
    app.add_api_route('/api/c/{co}/management/budgets/{i}/execution',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/management/budgets/{i}/execution/export',export,methods=['GET'])

def ratio(n,d):
    """Signed basis points, rounded half away from zero; None for nonpositive budget."""
    if d<=0:return None
    return (1 if n>=0 else -1)*((abs(n)*10000*2+d)//(2*d))

def summarize(items):
    t={k:0 for k in FIELDS}
    for v in items:
        t['planned_'+v['kind']+'_cents']+=v['planned_cents']
        t['actual_'+v['kind']+'_cents']+=v['actual_cents']
    t['planned_margin_cents']=t['planned_income_cents']-t['planned_expense_cents']
    t['actual_margin_cents']=t['actual_income_cents']-t['actual_expense_cents']
    for k in ('income','expense','margin'):
        p,a=t['planned_'+k+'_cents'],t['actual_'+k+'_cents']
        t[k+'_variance_cents']=a-p
        t[k+'_execution_bp']=ratio(a,p)
    return t

def classify(v,threshold):
    p,a,f=v['planned_cents'],v['actual_cents'],v['favorable_cents']
    pct=ratio(v['variance_cents'],p)
    favorable=ratio(f,p)
    # Compare exact integer amounts; displayed percentages never determine threshold.
    alert='unbudgeted' if not v['budgeted'] and a!=0 else 'zero_budget' if p==0 and a!=0 else 'unfavorable' if p>0 and f<0 and -f*10000>=p*threshold else None
    return {**v,'variance_bp':pct,'execution_bp':ratio(a,p),'favorable_bp':favorable,'alert':alert}

def payload(c,co,i,revision,as_of,first,last,center_id,threshold):
    if not 0<=threshold<=100000:raise HTTPException(422,'Umbral entre 0 y 1000 %')
    b=header(c,co,i)
    v=latest(c,co,i,True) if revision is None else one(c,'SELECT * FROM management_budget_revisions WHERE company_id=? AND budget_id=? AND revision=?',(co,i,revision))
    if v is None:raise HTTPException(409,'No existe revisión aprobada; selecciona una revisión para simular')
    x=verified(v);year=b['year_id']
    if x['year_id']!=year or normalize(c,co,year,x['items'],False)!=x['items']:raise HTTPException(503,'Presupuesto histórico incompatible')
    periods=rows(c,'SELECT id,ordinal,start_date,end_date FROM accounting_periods WHERE company_id=? AND year_id=? ORDER BY ordinal',(co,year))
    if not periods:raise HTTPException(409,'Ejercicio sin períodos')
    first=periods[0]['ordinal'] if first is None else first;last=periods[-1]['ordinal'] if last is None else last
    ordinals={p['ordinal'] for p in periods}
    if first not in ordinals or last not in ordinals or first>last:raise HTTPException(422,'Intervalo de períodos inválido')
    centers={z['id']:z for z in rows(c,'SELECT id,code,name FROM centers WHERE company_id=?',(co,))}
    if center_id not in (None,0) and center_id not in centers:raise HTTPException(404,'Centro fuera de ámbito')
    names={a['id']:a['name'] for a in rows(c,'SELECT id,name FROM accounting_accounts WHERE company_id=?',(co,))}
    d=compute(c,co,year,x['items'],as_of)
    pmap={p['id']:p for p in periods}
    scope_periods=[p for p in periods if first<=p['ordinal']<=last]
    selected=[]
    for item in d['rows']:
        p=pmap[item['period_id']]
        if not first<=p['ordinal']<=last:continue
        z=item['center_id']
        if center_id==0 and z is not None or center_id not in (None,0) and z!=center_id:continue
        selected.append(classify({**item,'ordinal':p['ordinal'],'account_name':names[item['account_id']],
             'center_name':centers[z]['name'] if z is not None else 'Sin centro'},threshold))
    by_period=[];accum=[]
    for p in scope_periods:
        group=[v for v in selected if v['period_id']==p['id']];accum.extend(group)
        by_period.append({**p,'totals':summarize(group),'cumulative':summarize(accum)})
    def grouped(key,extra):
        groups={}
        for v in selected:groups.setdefault(v[key],[]).append(v)
        return [{**extra(group[0]),**summarize(group),'alerts':sum(v['alert'] is not None for v in group)}
             for group in groups.values()]
    counts={k:sum(v['alert']==k for v in selected) for k in ('unbudgeted','zero_budget','unfavorable')}
    return {'budget_id':i,'code':b['code'],'name':b['name'],'revision':v['revision'],'state':v['state'],'digest':v['digest'],
        'year_id':year,'year_label':d['year_label'],'as_of':d['as_of'],'latest_number':d['latest_number'],
        'first':first,'last':last,'period_options':periods,'start':scope_periods[0]['start_date'],'end':scope_periods[-1]['end_date'],
        'center_id':center_id,'center_options':list(centers.values()),'threshold_bp':threshold,'currency':'EUR',
        'totals':summarize(selected),'periods':by_period,
        'accounts':grouped('account_id',lambda v:{'account_id':v['account_id'],'code':v['account_code'],'name':v['account_name']}),
        'centers':grouped('center_id',lambda v:{'center_id':v['center_id'],'name':v['center_name']}),
        'alerts':counts,'rows':selected}

def detail(co:int,i:int,r:Request,revision:int|None=None,as_of:int|None=None,first:int|None=None,last:int|None=None,
           center_id:int|None=None,threshold:int=1000,offset:int=0,alerts_only:bool=False):
    if offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=payload(c,co,i,revision,as_of,first,last,center_id,threshold)
        records=[v for v in d['rows'] if not alerts_only or v['alert'] is not None]
        d['row_count']=len(records);d['rows']=records[offset:offset+100];d['offset']=offset;d['alerts_only']=alerts_only
        return d

def sheets(d):
    def pct(bp):return None if bp is None else bp/100
    headers=['Ingresos previstos (EUR)','Ingresos reales (EUR)','Gastos previstos (EUR)','Gastos reales (EUR)','Resultado previsto (EUR)','Resultado real (EUR)','Desviación resultado (EUR)']
    keys=['planned_income_cents','actual_income_cents','planned_expense_cents','actual_expense_cents','planned_margin_cents','actual_margin_cents','margin_variance_cents']
    def vals(v):return [v[k] for k in keys]
    return [sheet('Resumen',headers,[vals(d['totals'])]),
        sheet('Períodos',['Período','Desde','Hasta']+headers,[[v['ordinal'],v['start_date'],v['end_date']]+vals(v['totals']) for v in d['periods']]),
        sheet('Acumulado',['Período']+headers,[[v['ordinal']]+vals(v['cumulative']) for v in d['periods']]),
        sheet('Cuentas',['Cuenta','Denominación']+headers,[[v['code'],v['name']]+vals(v) for v in d['accounts']]),
        sheet('Centros',['Centro']+headers,[[v['name']]+vals(v) for v in d['centers']]),
        sheet('Partidas',['Período','Cuenta','Centro','Previsto (EUR)','Real (EUR)','Favorable (EUR)','Ejecución (%)','Alerta'],
          [[v['ordinal'],v['account_code'],v['center_name'],v['planned_cents'],v['actual_cents'],v['favorable_cents'],pct(v['execution_bp']),v['alert'] or ''] for v in d['rows']])]

def export(co:int,i:int,r:Request,format:str,revision:int|None=None,as_of:int|None=None,first:int|None=None,last:int|None=None,
           center_id:int|None=None,threshold:int=1000):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);d=payload(c,co,i,revision,as_of,first,last,center_id,threshold)
        company=one(c,'SELECT name FROM companies WHERE id=?',(co,))
        meta={'informe':'Ejecución presupuestaria','empresa':company['name'],'ejercicio':d['year_label'],'escenario':d['code'],
          'revisión':d['revision'],'estado':d['state'],'desde':d['start'],'hasta':d['end'],'corte_contable':d['as_of'],
          'centro_id':center_id if center_id is not None else 'Todos','umbral_bp':threshold,'huella_presupuesto':d['digest'],
          'huella_informe':hash_of(canonical(d)),'alcance':'Grupos 6/7; períodos completos; documento interno'}
        docs=sheets(d)
    raw=xlsx(meta,docs) if format=='xlsx' else pdf(meta,docs,footer='ERP360 · Informe interno de gestión · EUR')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co);audit(c,u,co,'management.execution.export',f'{i}/{d["revision"]}/{d["as_of"]}/{meta["huella_informe"]}')
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
        headers={'Content-Disposition':f'attachment; filename="ERP360-presupuesto-{i}-R{d["revision"]}.{format}"','Cache-Control':'no-store'})
