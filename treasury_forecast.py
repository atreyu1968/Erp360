"""Treasury planning, explicit assumptions; no accounting or bank execution."""
import json,re
from datetime import date,timedelta
from fastapi import Request,HTTPException,Response
from accounting_periods import parse_date,get_year
from accounting_ledger import scope
from accounting_year_end import get_saved
from accounting_bridge import digest
from fiscal_issuance_lab import canonical,key_of
from treasury import access
from treasury_portfolio import record,unmatched

def register_forecast(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_plans(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,
          UNIQUE(company_id,code))""")
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_plan_revisions(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),plan_id INTEGER NOT NULL REFERENCES treasury_plans(id),
          revision INTEGER NOT NULL CHECK(revision>0),data TEXT NOT NULL,data_hash TEXT NOT NULL,previous_hash TEXT,
          request_key TEXT NOT NULL,request_data TEXT NOT NULL,created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,plan_id,revision),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS treasury_plan_scope BEFORE INSERT ON treasury_plan_revisions
          WHEN NOT EXISTS(SELECT 1 FROM treasury_plans p WHERE p.id=NEW.plan_id AND p.company_id=NEW.company_id)
          OR NEW.revision<>(SELECT COALESCE(MAX(revision),0)+1 FROM treasury_plan_revisions WHERE plan_id=NEW.plan_id)
          OR NEW.previous_hash IS NOT (SELECT data_hash FROM treasury_plan_revisions WHERE plan_id=NEW.plan_id ORDER BY revision DESC LIMIT 1)
          BEGIN SELECT RAISE(ABORT,'Historial de previsión incoherente'); END""")
        for table in ('treasury_plans','treasury_plan_revisions'):
            for action in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
                  BEGIN SELECT RAISE(ABORT,'Historial de previsión inmutable'); END""")
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_forecast_snapshots(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),data TEXT NOT NULL,data_hash TEXT NOT NULL,
          request_key TEXT NOT NULL,request_data TEXT NOT NULL,created_by INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(company_id,request_key))""")
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS treasury_forecast_snapshots_no_{action.lower()} BEFORE {action} ON treasury_forecast_snapshots
              BEGIN SELECT RAISE(ABORT,'Previsión guardada inmutable'); END""")
        c.execute('PRAGMA user_version=57')
    g['migrate']=migrate
    for method,path,fn in [('GET','treasury/plans',listing),('POST','treasury/plans',save),('GET','treasury/plans/{i}',detail),
      ('POST','treasury/plans/{i}',revise),('GET','treasury/forecast',forecast),('GET','treasury/forecast/export',export),('GET','treasury/forecast-snapshots',snapshot_list),('POST','treasury/forecast-snapshots',snapshot_create),('GET','treasury/forecast-snapshots/{i}',snapshot_detail)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

CATEGORIES=('personal','impuestos','alquiler','financiacion','inversion','ventas_previstas','compras_previstas','otros')
SCENARIOS={'base':(10000,0,10000),'optimista':(10000,0,9000),'pesimista':(8000,15,11000)}

def read(c,sql,args):
    v=c.execute(sql,args).fetchone()
    if not v:raise HTTPException(404,'Registro no encontrado')
    return v

def history(c,co,i):
    p=read(c,'SELECT * FROM treasury_plans WHERE company_id=? AND id=?',(co,i))
    out=[];prev=None
    for n,r in enumerate(c.execute('SELECT * FROM treasury_plan_revisions WHERE company_id=? AND plan_id=? ORDER BY revision',(co,i)),1):
        try:
            s=json.loads(r['data'])
            if digest(r['data'])!=r['data_hash'] or r['revision']!=n or r['previous_hash']!=prev or (s['revision'],s['company_id'],s['plan_id'],s['code'],s['previous_hash'])!=(n,co,i,p['code'],prev):raise ValueError()
            if s['direction'] not in ('ingreso','gasto') or s['category'] not in CATEGORIES or type(s['amount']) is not int or not 0<s['amount']<=10**12 or type(s['active']) is not bool:raise ValueError()
            parse_date(s['due_date'])
        except (ValueError,TypeError,KeyError):raise HTTPException(409,'Previsión no íntegra')
        out.append({**s,'hash':r['data_hash'],'created':r['created']});prev=r['data_hash']
    if not out:raise HTTPException(409,'Previsión sin revisión')
    return out

def write(c,co,u,i,d):
    key=key_of(d);req=canonical({'plan_id':i,'payload':{k:v for k,v in d.items() if k!='request_key'}})
    old=c.execute('SELECT plan_id,revision,request_data FROM treasury_plan_revisions WHERE company_id=? AND request_key=?',(co,key)).fetchone()
    if old:
        if old['request_data']!=req:raise HTTPException(409,'Identificador reutilizado')
        history(c,co,old['plan_id']);return {'id':old['plan_id'],'revision':old['revision'],'replayed':True}
    h=history(c,co,i) if i is not None else []
    if type(d.get('revision')) is not int or d['revision']!=len(h):raise HTTPException(409,'Revisión desactualizada')
    if d.get('direction') not in ('ingreso','gasto') or d.get('category') not in CATEGORIES or type(d.get('amount')) is not int or not 0<d['amount']<=10**12 or type(d.get('active')) is not bool:raise HTTPException(422,'Datos de previsión inválidos')
    due=parse_date(d.get('due_date')).isoformat()
    description=value(d,'description',200);reason=value(d,'reason',250)
    if i is None:
        code=value(d,'code',40).upper()
        if not re.fullmatch(r'[A-Z0-9_-]+',code):raise HTTPException(422,'Código inválido')
        if c.execute('SELECT 1 FROM treasury_plans WHERE company_id=? AND code=?',(co,code)).fetchone():raise HTTPException(409,'Código duplicado')
        i=c.execute('INSERT INTO treasury_plans(company_id,code) VALUES(?,?)',(co,code)).lastrowid
    else:code=h[-1]['code']
    s={'company_id':co,'plan_id':i,'code':code,'revision':len(h)+1,'previous_hash':h[-1]['hash'] if h else None,
      'direction':d['direction'],'category':d['category'],'amount':d['amount'],'active':d['active'],'due_date':due,'description':description,'reason':reason}
    raw=canonical(s)
    c.execute("""INSERT INTO treasury_plan_revisions(company_id,plan_id,revision,data,data_hash,previous_hash,request_key,request_data,created_by)
      VALUES(?,?,?,?,?,?,?,?,?)""",(co,i,s['revision'],raw,digest(raw),s['previous_hash'],key,req,u['id']))
    audit(c,u,co,'treasury.plan.revision',i);return {'id':i,'revision':s['revision'],'replayed':False}

def save(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);return write(c,co,u,None,d)

def revise(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);return write(c,co,u,i,d)

def listing(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return [history(c,co,x['id'])[-1] for x in c.execute('SELECT id FROM treasury_plans WHERE company_id=? ORDER BY code',(co,))]

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return {'history':history(c,co,i)}

def calculate(c,co,year_id,cutoff,horizon,scenario,minimum):
    if scenario not in SCENARIOS or not 1<=horizon<=366 or not 0<=minimum<=10**14:raise HTTPException(422,'Escenario, horizonte o saldo mínimo inválidos')
    day=parse_date(cutoff);today=date.today()
    if day>today:raise HTTPException(422,'La fecha base no puede ser futura')
    end=day+timedelta(days=horizon);parse_date(end.isoformat())
    y=get_year(c,co,year_id);arch=get_saved(c,co,year_id)
    as_of=arch['preclose_number'] if arch and cutoff==y['end_date'] else None
    meta,where,args=scope(c,co,year_id,None,cutoff,None,as_of)
    opening=0;unmapped=0;accounts=[]
    for a in c.execute(f"""SELECT a.id,a.code,a.name,t.id treasury_id,SUM(l.debit-l.credit) balance
      FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id JOIN accounting_accounts a ON a.id=l.account_id AND a.company_id=j.company_id
      LEFT JOIN treasury_accounts t ON t.account_id=a.id AND t.company_id=a.company_id
      WHERE {where} AND substr(a.code,1,3) IN ('570','572','574') GROUP BY a.id ORDER BY a.code""",args):
        accounts.append(dict(a))
        if a['treasury_id'] is None:unmapped+=a['balance']
        else:opening+=a['balance']
    unknown=unmatched(c,co,cutoff);events=[];excluded={'unknown_receipts':0,'unknown_payments':0,'undated_receipts':0,'undated_payments':0,'outside_horizon_receipts':0,'outside_horizon_payments':0,'past_manual':0}
    ids=list(c.execute("""SELECT d.id FROM accounting_external_documents d JOIN accounting_document_postings p ON p.company_id=d.company_id AND p.document_id=d.id
      JOIN journal_entries j ON j.id=p.entry_id AND j.company_id=d.company_id WHERE d.company_id=? AND j.status='contabilizado' AND j.entry_date<=? LIMIT 2001""",(co,cutoff)))
    if len(ids)>2000:raise HTTPException(422,'Más de 2000 documentos; previsión global excede límite')
    def add(source,direction,amount,due,reference,label,reserved=False):
        side='receipts' if direction=='ingreso' else 'payments'
        if due is None:excluded['undated_'+side]+=amount;return
        target=max(day+timedelta(days=1),parse_date(due))
        bp,delay,expense=SCENARIOS[scenario]
        # Contractual payables are never discounted; scenario expense factor only for manual estimates.
        factor=bp if direction=='ingreso' else expense if source=='manual' else 10000
        if direction=='ingreso':target+=timedelta(days=delay)
        if target>end:excluded['outside_horizon_'+side]+=amount;return
        n=(amount*factor+5000)//10000
        events.append({'source':source,'direction':direction,'amount':n,'original_amount':amount,'due_date':due,'projected_date':target.isoformat(),'reference':reference,'label':label,'reserved':reserved})
    for i in ids:
        x=record(c,co,i['id'],cutoff,unknown);side='receipts' if x['direction']=='venta' else 'payments'
        if x['state']=='revertido':continue
        if x['state']!='confirmado':excluded['unknown_'+side]+=x['amount'];continue
        for p in x['installments']:
            if p['pending']:add('cartera','ingreso' if side=='receipts' else 'gasto',p['pending'],p['due_date'],str(x['id'])+'/'+str(p['ordinal']),x['contact_name'],p.get('reserved',False))
    for r in c.execute('SELECT id FROM treasury_plans WHERE company_id=?',(co,)):
        p=history(c,co,r['id'])[-1]
        if not p['active']:continue
        if p['due_date']<=cutoff:excluded['past_manual']+=1;continue
        add('manual',p['direction'],p['amount'],p['due_date'],p['code'],p['description'])
    sums={}
    for e in events:
        k=e['projected_date'];v=sums.setdefault(k,{'receipts':0,'payments':0});v['receipts' if e['direction']=='ingreso' else 'payments']+=e['amount']
    balance=opening;daily=[]
    for offset in range(1,horizon+1):
        k=(day+timedelta(days=offset)).isoformat();v=sums.get(k,{'receipts':0,'payments':0})
        balance+=v['receipts']-v['payments'];daily.append({'date':k,**v,'balance':balance,'gap':max(0,minimum-balance)})
    low=min([opening]+[v['balance'] for v in daily])
    return {'company_id':co,'account_ids':[r['account_id'] for r in c.execute('SELECT account_id FROM treasury_accounts WHERE company_id=? ORDER BY account_id',(co,))],'year_id':year_id,'cutoff':cutoff,'end':end.isoformat(),'as_of':meta['as_of'],'scenario':scenario,'assumptions':{'receipt_bp':SCENARIOS[scenario][0],'receipt_delay_days':SCENARIOS[scenario][1],'manual_expense_bp':SCENARIOS[scenario][2]},
      'opening':opening,'unmapped_net':unmapped,'accounts':accounts,'minimum':minimum,'closing':balance,'lowest_balance':low,'maximum_gap':max(0,minimum-low),
      'first_gap_date':cutoff if opening<minimum else next((v['date'] for v in daily if v['gap']),None),'daily':daily,'events':sorted(events,key=lambda e:(e['projected_date'],e['source'],e['reference'])),'excluded':excluded,
      'warnings':['Saldo inicial contable de cuentas vinculadas, no fondos bancarios disponibles. Las cuentas sin vincular quedan fuera.','Vencimientos vencidos se sitúan en el día siguiente al corte; no se presume cobro efectivo. Las remesas reservadas no se duplican.',
      'Escenarios hipotéticos: optimista reduce solo gastos manuales un 10%; pesimista retrasa cobros 15 días, reduce su importe un 20% y aumenta gastos manuales un 10%.','Las cuotas sin fecha y facturas sin confirmar quedan fuera. Las estimaciones manuales vencidas requieren revisión; desactívalas al facturar o contabilizar para evitar duplicidades.',
      'Usa las condiciones y estimaciones vigentes, no reconstruye una previsión histórica. No incluye financiación automática ni constituye garantía de liquidez.']}

def forecast(co:int,r:Request,year_id:int,cutoff:str,horizon:int=90,scenario:str='base',minimum:int=0):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);v=calculate(c,co,year_id,cutoff,horizon,scenario,minimum);return {**v,'preview_hash':digest(canonical(v))}

def export(co:int,r:Request,year_id:int,cutoff:str,horizon:int=90,scenario:str='base',minimum:int=0):
    from accounting_reports import sheet,xlsx
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=calculate(c,co,year_id,cutoff,horizon,scenario,minimum)
        t=read(c,'SELECT name,tax_id FROM companies WHERE id=?',(co,))
    meta={'informe':'Previsión interna de liquidez','empresa':t['name'],'NIF':t['tax_id'],'ejercicio':str(year_id),'fecha':cutoff,'escenario':scenario,'asiento':d['as_of']}
    sheets=[sheet('Calendario',['Fecha','Cobros (EUR)','Pagos (EUR)','Saldo','Déficit (EUR)'],[[v[k] for k in ('date','receipts','payments','balance','gap')] for v in d['daily']]),
      sheet('Operaciones',['Origen','Dirección','Referencia','Concepto','Fecha prevista','Importe original (EUR)','Importe escenario (EUR)'],[[v[k] for k in ('source','direction','reference','label','projected_date','original_amount','amount')] for v in d['events']]),
      sheet('Exclusiones',['Concepto','Valor'],[[k,str(v) if k=='past_manual' else str(v/100)+' EUR'] for k,v in d['excluded'].items()]),sheet('Advertencias',['Advertencia'],[[w] for w in d['warnings']])]
    return Response(xlsx(meta,sheets),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="ERP360-prevision.xlsx"','Cache-Control':'private, no-store'})

def saved_snapshot(c,co,i):
    r=read(c,'SELECT * FROM treasury_forecast_snapshots WHERE company_id=? AND id=?',(co,i))
    d=json.loads(r['data'])
    if digest(r['data'])!=r['data_hash'] or d['company_id']!=co:raise HTTPException(409,'Previsión guardada no íntegra')
    return {'id':i,'created':r['created'],'hash':r['data_hash'],'forecast':d}

def snapshot_create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d)
        req=canonical({k:v for k,v in d.items() if k!='request_key'})
        old=c.execute('SELECT id,request_data FROM treasury_forecast_snapshots WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['request_data']!=req:raise HTTPException(409,'Identificador reutilizado')
            return {'id':saved_snapshot(c,co,old['id'])['id'],'replayed':True}
        if d.get('cutoff')!=date.today().isoformat():raise HTTPException(422,'Solo se archivan previsiones realizadas con corte de hoy')
        if any(type(d.get(k)) is not int for k in ('year_id','horizon','minimum')):raise HTTPException(422,'Parámetros inválidos')
        p=calculate(c,co,d['year_id'],d['cutoff'],d['horizon'],d.get('scenario'),d['minimum']);raw=canonical(p);h=digest(raw)
        if d.get('confirm') is not True or d.get('preview_hash')!=h:raise HTTPException(409,'La previsión ha cambiado; vuelve a calcular')
        i=c.execute('INSERT INTO treasury_forecast_snapshots(company_id,data,data_hash,request_key,request_data,created_by) VALUES(?,?,?,?,?,?)',(co,raw,h,key,req,u['id'])).lastrowid
        audit(c,u,co,'treasury.forecast.snapshot',i);return {'id':i,'replayed':False}

def snapshot_list(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return [{'id':x['id'],'created':x['created'],**{k:x['forecast'][k] for k in ('cutoff','end','scenario','opening','closing')}} for x in
          (saved_snapshot(c,co,r['id']) for r in c.execute('SELECT id FROM treasury_forecast_snapshots WHERE company_id=? ORDER BY id DESC LIMIT 200',(co,)))]

def snapshot_detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);x=saved_snapshot(c,co,i);d=x['forecast'];until=min(date.today().isoformat(),d['end'])
        ids=d['account_ids'];actual={}
        if ids:
            # Join the immutable account identities captured at preparation. Exclude year-cycle movements.
            for v in c.execute(f"""SELECT j.entry_date,SUM(l.debit-l.credit) net FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id
              WHERE j.company_id=? AND j.status='contabilizado' AND j.entry_date>? AND j.entry_date<=?
              AND l.account_id IN ({','.join('?' for _ in ids)}) AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries e WHERE e.entry_id=j.id)
              GROUP BY j.entry_date""",[co,d['cutoff'],until]+ids):
                actual[v['entry_date']]=v['net']
        balance=d['opening'];comparison=[]
        for v in d['daily']:
            if v['date']>until:break
            net=actual.get(v['date'],0);balance+=net
            comparison.append({'date':v['date'],'forecast_balance':v['balance'],'actual_net':net,'observed_balance':balance,'difference':balance-v['balance']})
        return {**x,'observed_until':until,'comparison':comparison,'comparison_warning':'Variación contable registrada después del corte en las cuentas capturadas; no saldo bancario confirmado. Los asientos retroactivos al corte y cuentas nuevas no se incluyen; no es una conciliación.'}
