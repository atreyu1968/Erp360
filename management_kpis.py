"""Defined indicators and immutable, interval-specific goals. No arbitrary formulas."""
from datetime import date,timedelta
from fastapi import Request,HTTPException,Response
from accounting_periods import parse_date
from management_budgets import canonical,hash_of,label
from management_dashboard import access,allowed,section,economics,profitability,treasury,inventory,people,sales
from management_variances import ratio
from accounting_reports import sheet,xlsx,pdf

# key: label, unit, source, source permissions, default direction, comparable across periods
METRICS={
 'income':('Ingresos contabilizados','EUR','economics',('contabilidad',),'min',True),
 'expense':('Gastos contabilizados','EUR','economics',('contabilidad',),'max',True),
 'margin':('Resultado grupos 6/7','EUR','economics',('contabilidad',),'min',True),
 'margin_rate':('Margen económico','percent','economics',('contabilidad',),'min',True),
 'dispatch':('Base comercial expedida','EUR','profitability',('ventas','compras','almacen'),'min',True),
 'fifo_margin':('Margen operativo FIFO','EUR','profitability',('ventas','compras','almacen'),'min',True),
 'fifo_rate':('Margen operativo FIFO (%)','percent','profitability',('ventas','compras','almacen'),'min',True),
 'pmp_margin':('Margen operativo PMP','EUR','profitability',('ventas','compras','almacen'),'min',True),
 'overdue':('Cartera clientes vencida confirmada','EUR','treasury',('tesoreria',),'max',False),
 'overdue_rate':('Porcentaje vencido confirmado','percent','treasury',('tesoreria',),'max',False),
 'unconfirmed':('Cartera clientes por revisar','EUR','treasury',('tesoreria',),'max',False),
 'negative_stock':('Posiciones negativas de stock','count','inventory',('almacen',),'max',False),
 'workers':('Trabajadores activos','count','people',('rrhh',),'min',False),
}

def register_kpis(g):
    globals().update({k:g[k] for k in ('app','db','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS management_kpi_goals(
          company_id INTEGER NOT NULL REFERENCES companies(id),metric TEXT NOT NULL,start_date TEXT NOT NULL,end_date TEXT NOT NULL,
          revision INTEGER NOT NULL CHECK(revision>0),snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),reason TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,metric,start_date,end_date,revision),CHECK(start_date<=end_date))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS management_kpi_goals_no_{op.lower()} BEFORE {op} ON management_kpi_goals
                BEGIN SELECT RAISE(ABORT,'Historial KPI protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS management_kpi_goals_sequence BEFORE INSERT ON management_kpi_goals
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM management_kpi_goals p WHERE p.company_id=NEW.company_id
              AND p.metric=NEW.metric AND p.start_date=NEW.start_date AND p.end_date=NEW.end_date),1)
          BEGIN SELECT RAISE(ABORT,'Revisión KPI incompatible'); END""")
        c.execute('PRAGMA user_version=94')
    g['migrate']=migrate
    root='/api/c/{co}/management/kpis'
    for method,suffix,fn in [('GET','',detail),('GET','/export',export),('GET','/goals/{metric}',history),('PUT','/goals/{metric}',save)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def dates(start,end):
    a,b=parse_date(start),parse_date(end)
    if a>b or (b-a).days>366:raise HTTPException(422,'Intervalo máximo de 367 días')
    return a.isoformat(),b.isoformat()

def spec(metric):
    if metric not in METRICS:raise HTTPException(404,'Indicador inexistente')
    return METRICS[metric]

def goal_access(c,r,co,metric,write=False):
    u=access(c,r,co)
    if write:permit(c,u,co,'gestion',True)
    for k in spec(metric)[3]:permit(c,u,co,k)
    return u

def normalize(metric,start,end,d):
    _,unit,_,_,_,_=spec(metric)
    start,end=dates(start,end)
    if not isinstance(d,dict) or set(d)!={'target','direction','tolerance','active'} or d['direction'] not in ('min','max') or type(d['active']) is not bool:raise HTTPException(422,'Objetivo inválido')
    lim=10**14 if unit=='EUR' else 10**8
    if type(d['target']) is not int or type(d['tolerance']) is not int or not -lim<=d['target']<=lim or not 0<=d['tolerance']<=lim or (unit=='count' and d['target']<0):raise HTTPException(422,'Importe o tolerancia inválidos')
    return {'metric':metric,'start':start,'end':end,'unit':unit,**d}

def verified(v):
    import json
    if hash_of(v['snapshot'])!=v['digest']:raise HTTPException(503,'Objetivo no verificable')
    x=json.loads(v['snapshot'])
    expected=normalize(v['metric'],v['start_date'],v['end_date'],{k:x[k] for k in ('target','direction','tolerance','active')})
    if x!=expected:raise HTTPException(503,'Objetivo incompatible')
    return x

def event(c,co,metric,start,end):
    return c.execute('SELECT * FROM management_kpi_goals WHERE company_id=? AND metric=? AND start_date=? AND end_date=? ORDER BY revision DESC LIMIT 1',(co,metric,start,end)).fetchone()

def history(co:int,metric:str,r:Request,start:str,end:str):
    start,end=dates(start,end)
    with db() as c:
        c.execute('BEGIN');goal_access(c,r,co,metric)
        return {'items':[{**verified(v),'revision':v['revision'],'digest':v['digest'],'reason':v['reason'],'created':v['created']} for v in c.execute('SELECT * FROM management_kpi_goals WHERE company_id=? AND metric=? AND start_date=? AND end_date=? ORDER BY revision DESC LIMIT 100',(co,metric,start,end))]}

def save(co:int,metric:str,r:Request,start:str,end:str,d:dict):
    start,end=dates(start,end)
    if set(d)!={'revision','goal','reason'} or type(d['revision']) is not int:raise HTTPException(422,'Revisión inválida')
    reason=label(d['reason'],500);x=normalize(metric,start,end,d['goal'])
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=goal_access(c,r,co,metric,True)
        v=event(c,co,metric,start,end);rev=v['revision'] if v else 0
        if d['revision']!=rev:raise HTTPException(409,'Revisión modificada')
        if v and x==verified(v):raise HTTPException(409,'Sin cambios')
        raw=canonical(x);sha=hash_of(raw)
        c.execute('INSERT INTO management_kpi_goals(company_id,metric,start_date,end_date,revision,snapshot,digest,actor,reason) VALUES(?,?,?,?,?,?,?,?,?)',(co,metric,start,end,rev+1,raw,sha,u['id'],reason))
        audit(c,u,co,'management.kpi.goal',f'{metric}/{start}/{end}/{rev+1}')
        return {'revision':rev+1,'digest':sha}

def status(value,goal):
    if value is None:return 'unknown'
    if not goal or not goal['active']:return 'no_goal'
    gap=value-goal['target'] if goal['direction']=='min' else goal['target']-value
    return 'met' if gap>=0 else 'warning' if -gap<=goal['tolerance'] else 'missed'

def values(c,u,co,start,end,year,cut):
    today=date.today().isoformat()
    sources={}
    for key,fn in {
      'economics':lambda:economics(c,co,year,start,end,cut),
      'profitability':lambda:profitability(c,co,start,end),
      'treasury':lambda:treasury(c,co,end),
      'inventory':lambda:inventory(c,co) if end==today else {'selection_required':True},
      'people':lambda:people(c,co) if end==today else {'selection_required':True}}.items():
        keys=next(v[3] for v in METRICS.values() if v[2]==key)
        sources[key]=section(c,u,co,keys,fn)
    out={}
    for k,(_,_,src,_,_,_) in METRICS.items():
        s=sources[src];v=s.get('data',{})
        if s['status']=='restricted':continue
        n=None
        if s['status']=='ok' and not v.get('selection_required'):
            if src=='economics':n=v[{'income':'income_cents','expense':'expense_cents','margin':'margin_cents','margin_rate':'margin_bp'}[k]]
            elif src=='profitability':n=v[{'dispatch':'dispatch_base_cents','fifo_margin':'fifo_margin_cents','fifo_rate':'fifo_margin_bp','pmp_margin':'pmp_margin_cents'}[k]]
            elif src=='treasury':
                t=v['sales'];n=ratio(t['overdue'],t['pending']) if k=='overdue_rate' else t['overdue' if k=='overdue' else 'unconfirmed_gross']
            elif src=='inventory':n=v['negative_positions']
            elif src=='people':n=v['active_workers']
        out[k]={'value':n,'source_status':s['status'] if not v.get('selection_required') else 'selection_required','note':v.get('note',s.get('reason',''))}
    return out

def compute(c,r,co,start,end,year_id,as_of,compare_start,compare_end,compare_year_id):
    start,end=dates(start,end);u=access(c,r,co)
    if (compare_start is None)!=(compare_end is None):raise HTTPException(422,'Indica ambas fechas comparativas')
    current=values(c,u,co,start,end,year_id,as_of)
    previous={}
    if compare_start is not None:
        compare_start,compare_end=dates(compare_start,compare_end)
        if compare_end>=start:raise HTTPException(422,'La comparación debe ser anterior y no solapada')
        if (date.fromisoformat(end)-date.fromisoformat(start))!=(date.fromisoformat(compare_end)-date.fromisoformat(compare_start)):raise HTTPException(422,'Los intervalos deben tener igual duración')
        previous=values(c,u,co,compare_start,compare_end,compare_year_id,None)
    items=[]
    for k,v in current.items():
        name,unit,src,keys,direction,comparable=spec(k)
        e=event(c,co,k,start,end);g=verified(e) if e else None
        prior=previous.get(k,{}).get('value') if comparable else None
        val=v['value']
        items.append({'metric':k,'name':name,'unit':unit,'source':src,'default_direction':direction,**v,
            'goal':g,'revision':e['revision'] if e else 0,'goal_digest':e['digest'] if e else None,'status':status(val,g),
            'previous':prior,'difference':val-prior if val is not None and prior is not None else None})
    return {'start':start,'end':end,'year_id':year_id,'as_of':as_of,'compare_start':compare_start,'compare_end':compare_end,'compare_year_id':compare_year_id,
        'items':items,'note':'Objetivos por intervalo exacto; EUR en céntimos, porcentajes en puntos básicos, recuentos enteros. Comparativa de intervalos de igual duración con último corte disponible para el anterior. Cartera no es saldo bancario; stock y plantilla solo actuales. Margen operativo no es beneficio contable. Los objetivos no constituyen previsiones.'}

def detail(co:int,r:Request,start:str,end:str,year_id:int|None=None,as_of:int|None=None,compare_start:str|None=None,compare_end:str|None=None,compare_year_id:int|None=None):
    with db() as c:
        c.execute('BEGIN');return compute(c,r,co,start,end,year_id,as_of,compare_start,compare_end,compare_year_id)

def export(co:int,r:Request,format:str,start:str,end:str,year_id:int|None=None,as_of:int|None=None,compare_start:str|None=None,compare_end:str|None=None,compare_year_id:int|None=None):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');d=compute(c,r,co,start,end,year_id,as_of,compare_start,compare_end,compare_year_id)
        company=one(c,'SELECT name FROM companies WHERE id=?',(co,))
        meta={'informe':'Indicadores ejecutivos','empresa':company['name'],'ejercicio':start+' / '+end,'comparación':(compare_start+' / '+compare_end) if compare_start else 'Sin comparación',
              'corte_contable':as_of if as_of is not None else 'Último disponible','huella_datos':hash_of(canonical(d)),'alcance':d['note']}
    docs=[]
    for unit,title in [('EUR','Importes'),('percent','Porcentajes'),('count','Recuentos')]:
        suffix=' (EUR)' if unit=='EUR' else ' (%)' if unit=='percent' else ''
        def cv(v):return v/100 if unit=='percent' and v is not None else v
        docs.append(sheet(title,['Indicador','Valor'+suffix,'Objetivo'+suffix,'Tolerancia'+suffix,'Dirección','Estado','Anterior'+suffix,'Diferencia'+suffix,'Revisión'],
            [[v['name'],cv(v['value']),cv(v['goal']['target']) if v['goal'] and v['goal']['active'] else None,cv(v['goal']['tolerance']) if v['goal'] and v['goal']['active'] else None,
              v['goal']['direction'] if v['goal'] and v['goal']['active'] else '',v['status'],cv(v['previous']),cv(v['difference']),v['revision']] for v in d['items'] if v['unit']==unit]))
    docs.append(sheet('Fuentes',['Indicador','Estado de fuente','Alcance'],[[v['name'],v['source_status'],v['note']] for v in d['items']]))
    raw=xlsx(meta,docs) if format=='xlsx' else pdf(meta,docs,footer='ERP360 · Informe ejecutivo interno')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co)
        for v in d['items']:
            for k in spec(v['metric'])[3]:permit(c,u,co,k)
        audit(c,u,co,'management.kpi.export',meta['huella_datos'])
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
        headers={'Content-Disposition':f'attachment; filename="ERP360-KPI.{format}"','Cache-Control':'no-store'})
