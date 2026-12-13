"""Versioned payment terms and invoice maturity schedules (planning only)."""
import json
from datetime import date,timedelta
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from accounting_bridge import digest
from fiscal_issuance_lab import canonical,key_of
from treasury_portfolio import access,verified,unmatched

def register_maturities(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        for table,target,foreign in [('treasury_payment_terms','contact_id','contacts'),('treasury_maturity_plans','portfolio_id','treasury_portfolio')]:
            c.execute(f"""CREATE TABLE IF NOT EXISTS {table}(
              id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
              {target} INTEGER NOT NULL REFERENCES {foreign}(id),revision INTEGER NOT NULL CHECK(revision>0),
              data TEXT NOT NULL,data_hash TEXT NOT NULL,previous_hash TEXT,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
              created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
              UNIQUE(company_id,{target},revision),UNIQUE(company_id,request_key))""")
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_scope BEFORE INSERT ON {table}
              WHEN NOT EXISTS(SELECT 1 FROM {foreign} t WHERE t.id=NEW.{target} AND t.company_id=NEW.company_id)
              OR NEW.revision<>(SELECT COALESCE(MAX(revision),0)+1 FROM {table} WHERE company_id=NEW.company_id AND {target}=NEW.{target})
              OR NEW.previous_hash IS NOT (SELECT data_hash FROM {table} WHERE company_id=NEW.company_id AND {target}=NEW.{target} ORDER BY revision DESC LIMIT 1)
              BEGIN SELECT RAISE(ABORT,'Identidad o secuencia de vencimientos inválida'); END""")
            for action in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
                  BEGIN SELECT RAISE(ABORT,'Historial de vencimientos inmutable'); END""")
        c.execute('PRAGMA user_version=51')
    g['migrate']=migrate
    for method,path,fn in [('GET','treasury/terms/{i}',terms_detail),('POST','treasury/terms/{i}',terms_save),
      ('GET','treasury/portfolio/documents/{i}/maturities',detail),('POST','treasury/portfolio/documents/{i}/maturities/preview',preview),
      ('POST','treasury/portfolio/documents/{i}/maturities',save)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def history(c,co,table,target,i):
    # Table/column arguments are internal constants, never request inputs.
    out=[];prev=None
    for n,r in enumerate(c.execute(f'SELECT * FROM {table} WHERE company_id=? AND {target}=? ORDER BY revision',(co,i)),1):
        try:
            s=json.loads(r['data'])
            if r['revision']!=n or r['previous_hash']!=prev or digest(r['data'])!=r['data_hash'] or s['revision']!=n or s[target]!=i or s['company_id']!=co or s['previous_hash']!=prev:raise ValueError()
        except (ValueError,TypeError,KeyError):raise HTTPException(409,'Historial de vencimientos incoherente')
        out.append({**s,'id':r['id'],'hash':r['data_hash'],'created':r['created'],'created_by':r['created_by']});prev=r['data_hash']
    return out

def terms_history(c,co,i):
    h=history(c,co,'treasury_payment_terms','contact_id',i)
    for v in h:
        if term_rows(v['terms'])!=v['terms']:raise HTTPException(409,'Condiciones incoherentes')
    return h

def term_rows(raw):
    if not isinstance(raw,list) or not 1<=len(raw)<=24:raise HTTPException(422,'Entre 1 y 24 tramos')
    out=[]
    for r in raw:
        if not isinstance(r,dict) or type(r.get('days')) is not int or type(r.get('basis_points')) is not int or not 0<=r['days']<=3650 or not 1<=r['basis_points']<=10000:raise HTTPException(422,'Días y porcentaje inválidos')
        out.append({'days':r['days'],'basis_points':r['basis_points']})
    if sum(r['basis_points'] for r in out)!=10000 or [r['days'] for r in out]!=sorted(set(r['days'] for r in out)):raise HTTPException(422,'Porcentajes al 100 % y días estrictamente crecientes')
    return out

def terms_detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);t=one(c,'SELECT id,name,kind FROM contacts WHERE company_id=? AND id=?',(co,i))
        h=terms_history(c,co,i);return {'contact':dict(t),'current':h[-1] if h else None,'history':h}

def replay(c,co,table,target,i,key,request):
    old=c.execute(f'SELECT * FROM {table} WHERE company_id=? AND request_key=?',(co,key)).fetchone()
    if old:
        if old[target]!=i or old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
        return {'id':old['id'],'revision':old['revision'],'replayed':True}
    return None

def persist(c,co,u,table,target,i,p,key,request):
    raw=canonical(p);rev=p['revision']
    j=c.execute(f"""INSERT INTO {table}(company_id,{target},revision,data,data_hash,previous_hash,request_key,request_data,created_by)
       VALUES(?,?,?,?,?,?,?,?,?)""",(co,i,rev,raw,digest(raw),p['previous_hash'],key,request,u['id'])).lastrowid
    audit(c,u,co,'treasury.'+table+'.revision',j)
    return {'id':j,'revision':rev,'replayed':False}

def terms_save(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d);request=canonical({'contact_id':i,'payload':{k:v for k,v in d.items() if k!='request_key'}})
        old=replay(c,co,'treasury_payment_terms','contact_id',i,key,request)
        if old:return old
        one(c,'SELECT id FROM contacts WHERE company_id=? AND id=? AND active=1',(co,i))
        h=terms_history(c,co,i)
        if type(d.get('revision')) is not int or d['revision']!=len(h):raise HTTPException(409,'Revisión de condiciones desactualizada')
        p={'company_id':co,'contact_id':i,'revision':len(h)+1,'previous_hash':h[-1]['hash'] if h else None,
           'terms':term_rows(d.get('terms')),'reason':value(d,'reason',250)}
        return persist(c,co,u,'treasury_payment_terms','contact_id',i,p,key,request)

def allocate(issued,amount,terms):
    start=parse_date(issued);out=[];total=0;previous=0
    for r in term_rows(terms):
        total+=r['basis_points'];n=(amount*total+5000)//10000
        due=(start+timedelta(days=r['days'])).isoformat();parse_date(due)
        if n<=previous:raise HTTPException(422,'El fraccionamiento produce una cuota de cero céntimos')
        out.append({'due_date':due,'amount':n-previous});previous=n
    return out

def installments(raw,issued,amount):
    if not isinstance(raw,list) or not 1<=len(raw)<=24:raise HTTPException(422,'Entre 1 y 24 vencimientos')
    out=[]
    for v in raw:
        if not isinstance(v,dict) or type(v.get('amount')) is not int or not 0<v['amount']<=amount:raise HTTPException(422,'Importe de vencimiento inválido')
        due=parse_date(v.get('due_date')).isoformat()
        if due<issued:raise HTTPException(422,'Vencimiento anterior a expedición')
        out.append({'due_date':due,'amount':v['amount']})
    if sum(v['amount'] for v in out)!=amount or [v['due_date'] for v in out]!=sorted(set(v['due_date'] for v in out)):raise HTTPException(422,'Fechas estrictamente crecientes y suma igual a factura')
    return out

def plan_history(c,co,p,issued):
    h=history(c,co,'treasury_maturity_plans','portfolio_id',p['id'])
    contact=c.execute('SELECT contact_id FROM accounting_external_documents WHERE company_id=? AND id=?',(co,p['document_id'])).fetchone()
    if not contact:raise HTTPException(409,'Origen documental ausente')
    terms=terms_history(c,co,contact['contact_id']) if any(s['mode']=='condiciones' for s in h) else []
    for s in h:
        if s['mode']=='condiciones':
            v=next((v for v in terms if v['revision']==s['terms_revision'] and v['hash']==s['terms_hash']),None)
            if not v or allocate(issued,p['amount'],v['terms'])!=s['installments']:raise HTTPException(409,'Condiciones de origen incoherentes')
        elif s['mode']!='manual' or s['terms_revision'] is not None or s['terms_hash'] is not None:raise HTTPException(409,'Modo de vencimiento incoherente')
        if s['document_id']!=p['document_id'] or s['document_hash']!=p['document_hash'] or s['amount']!=p['amount'] or installments(s['installments'],issued,p['amount'])!=s['installments']:raise HTTPException(409,'Plan de vencimientos incoherente')
    return h

def current_installments(c,co,p,issued):
    h=plan_history(c,co,p,issued)
    return (h[-1]['installments'],len(h)) if h else ([{'due_date':p['due_date'],'amount':p['amount']}],0)

def eligible(c,co,i):
    x,amount,p=verified(c,co,i)
    if not p:raise HTTPException(409,'Admite primero la factura en cartera')
    if x['account_id'] in unmatched(c,co,'2199-12-31') or c.execute("SELECT 1 FROM journal_entries WHERE company_id=? AND source_id=? AND status='contabilizado'",(co,x['entry_id'])).fetchone():raise HTTPException(409,'Factura revertida o movimientos sin asignar')
    return x,amount,p

def proposal(c,co,i,d):
    x,amount,p=eligible(c,co,i);h=plan_history(c,co,p,x['issued'])
    from treasury_sepa import reserved
    if reserved(c,p['id']):raise HTTPException(409,'Vencimiento reservado en remesa interna')
    if c.execute('SELECT 1 FROM treasury_receipt_allocations WHERE portfolio_id=? UNION ALL SELECT 1 FROM treasury_payment_allocations WHERE portfolio_id=?',(p['id'],p['id'])).fetchone():raise HTTPException(409,'El calendario ya tiene liquidaciones registradas; renegociación con liquidaciones pendiente')
    if type(d.get('revision')) is not int or d['revision']!=len(h):raise HTTPException(409,'Plan de vencimientos desactualizado')
    mode=d.get('mode');term=None
    if mode=='condiciones':
        th=terms_history(c,co,x['contact_id'])
        if not th:raise HTTPException(409,'No hay condiciones de pago del tercero')
        term=th[-1];ls=allocate(x['issued'],amount,term['terms'])
    elif mode=='manual':ls=installments(d.get('installments'),x['issued'],amount)
    else:raise HTTPException(422,'Modo de vencimiento inválido')
    return {'company_id':co,'portfolio_id':p['id'],'document_id':i,'document_hash':p['document_hash'],'amount':amount,
        'revision':len(h)+1,'previous_hash':h[-1]['hash'] if h else None,'mode':mode,
        'terms_revision':term['revision'] if term else None,'terms_hash':term['hash'] if term else None,
        'installments':ls,'reason':value(d,'reason',250)}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);x,amount,p=verified(c,co,i)
        if not p:raise HTTPException(409,'Admite primero la factura')
        h=plan_history(c,co,p,x['issued']);ls,rev=current_installments(c,co,p,x['issued']);th=terms_history(c,co,x['contact_id'])
        from treasury_sepa import reserved
        return {'reserved':reserved(c,p['id']),'document_id':i,'amount':amount,'issued':x['issued'],'contact_id':x['contact_id'],'revision':rev,
          'installments':ls,'history':h,'terms':th[-1] if th else None,'locked_by_receipts':bool(c.execute('SELECT 1 FROM treasury_receipt_allocations WHERE portfolio_id=? UNION ALL SELECT 1 FROM treasury_payment_allocations WHERE portfolio_id=?',(p['id'],p['id'])).fetchone())}

def preview(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');access(c,r,co,True);p=proposal(c,co,i,d);return {'proposal':p,'preview_hash':digest(canonical(p))}

def save(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d)
        x,amount,p=verified(c,co,i)
        if not p:raise HTTPException(409,'Admite primero la factura')
        request=canonical({'document_id':i,'payload':{k:v for k,v in d.items() if k!='request_key'}})
        old=replay(c,co,'treasury_maturity_plans','portfolio_id',p['id'],key,request)
        if old:return old
        v=proposal(c,co,i,d)
        if d.get('confirm') is not True or d.get('preview_hash')!=digest(canonical(v)):raise HTTPException(409,'Confirma propuesta vigente')
        return persist(c,co,u,'treasury_maturity_plans','portfolio_id',p['id'],v,key,request)
