"""Confirmed supplier payments and full compensating corrections, no bank execution."""
import json
from datetime import date
from fastapi import Request,HTTPException,Response
from accounting_periods import parse_date
from accounting_bridge import digest
from accounting_journal import normalize,insert,finalize,get_entry,fingerprint
from fiscal_issuance_lab import canonical,key_of
from treasury_portfolio import access,verified,unmatched
from treasury_maturities import current_installments

def register_payments(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','value','permit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_payments(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          entry_id INTEGER NOT NULL REFERENCES journal_entries(id),
          treasury_id INTEGER NOT NULL REFERENCES treasury_accounts(id),
          method_id INTEGER NOT NULL REFERENCES treasury_methods(id),
          contact_id INTEGER NOT NULL REFERENCES contacts(id),
          kind TEXT NOT NULL CHECK(kind IN ('pago','rectificacion')),
          original_id INTEGER REFERENCES treasury_payments(id),
          event_date TEXT NOT NULL,reference TEXT NOT NULL,
          amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>0),
          data TEXT NOT NULL,data_hash TEXT NOT NULL,journal_hash TEXT NOT NULL,
          request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(entry_id),UNIQUE(company_id,request_key),UNIQUE(original_id),
          CHECK((kind='pago' AND original_id IS NULL) OR (kind='rectificacion' AND original_id IS NOT NULL)))""")
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS payment_reference ON treasury_payments(company_id,treasury_id,reference) WHERE kind='pago'""")
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_payment_allocations(
          payment_id INTEGER NOT NULL REFERENCES treasury_payments(id),portfolio_id INTEGER NOT NULL REFERENCES treasury_portfolio(id),
          maturity_revision INTEGER NOT NULL CHECK(maturity_revision>=0),ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 24),
          amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>0),
          PRIMARY KEY(payment_id,portfolio_id,ordinal))""")
        c.execute('CREATE INDEX IF NOT EXISTS payment_alloc_portfolio ON treasury_payment_allocations(portfolio_id,payment_id)')
        c.execute("""CREATE TRIGGER IF NOT EXISTS payment_scope BEFORE INSERT ON treasury_payments
          WHEN NOT EXISTS(SELECT 1 FROM journal_entries j JOIN treasury_accounts t ON t.id=NEW.treasury_id AND t.company_id=j.company_id
            JOIN treasury_methods m ON m.id=NEW.method_id AND m.company_id=j.company_id
            JOIN contacts p ON p.id=NEW.contact_id AND p.company_id=j.company_id
            WHERE j.id=NEW.entry_id AND j.company_id=NEW.company_id AND j.status='contabilizado' AND j.posted_hash=NEW.journal_hash AND j.entry_date=NEW.event_date AND p.kind='proveedor')
          OR EXISTS(SELECT 1 FROM treasury_receipts r WHERE r.entry_id=NEW.entry_id)
          OR (NEW.original_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM treasury_payments o WHERE o.id=NEW.original_id AND o.company_id=NEW.company_id AND o.kind='pago' AND o.contact_id=NEW.contact_id AND o.treasury_id=NEW.treasury_id AND o.method_id=NEW.method_id AND o.amount=NEW.amount AND o.event_date<=NEW.event_date))
          BEGIN SELECT RAISE(ABORT,'Identidad de pago inválida'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payment_allocation_scope BEFORE INSERT ON treasury_payment_allocations
          WHEN NOT EXISTS(SELECT 1 FROM treasury_payments r JOIN treasury_portfolio p ON p.id=NEW.portfolio_id AND p.company_id=r.company_id
            JOIN accounting_external_documents d ON d.id=p.document_id AND d.company_id=p.company_id
            WHERE r.id=NEW.payment_id AND d.direction='compra' AND d.contact_id=r.contact_id)
          BEGIN SELECT RAISE(ABORT,'Asignación de pago inválida'); END""")
        for table in ('treasury_payments','treasury_payment_allocations'):
            for action in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
                  BEGIN SELECT RAISE(ABORT,'Historial de pagos inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payment_no_generic_reversal BEFORE INSERT ON journal_entries WHEN NEW.source_id IS NOT NULL AND (
          EXISTS(SELECT 1 FROM treasury_payments WHERE entry_id=NEW.source_id)
          OR EXISTS(SELECT 1 FROM treasury_portfolio p JOIN treasury_payment_allocations a ON a.portfolio_id=p.id WHERE p.entry_id=NEW.source_id))
          BEGIN SELECT RAISE(ABORT,'Asiento gestionado por pagos'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS receipt_no_shared_payment_entry BEFORE INSERT ON treasury_receipts
          WHEN EXISTS(SELECT 1 FROM treasury_payments p WHERE p.entry_id=NEW.entry_id)
          BEGIN SELECT RAISE(ABORT,'Asiento ya vinculado a pago'); END""")
        c.execute('PRAGMA user_version=53')
    g['migrate']=migrate
    for method,path,fn in [('GET','treasury/payments',listing),('GET','treasury/payments/{i}',detail),('GET','treasury/payments/{i}/pdf',payment_pdf),
      ('POST','treasury/payments/preview',preview),('POST','treasury/payments',post),
      ('POST','treasury/payments/{i}/reverse/preview',reverse_preview),('POST','treasury/payments/{i}/reverse',reverse)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def writer(c,r,co):
    u=access(c,r,co,True);permit(c,u,co,'contabilidad',True);return u

def read_one(c,sql,args):
    x=c.execute(sql,args).fetchone()
    if not x:raise HTTPException(404,'Registro no encontrado')
    return x

def saved(c,co,i):
    r=read_one(c,'SELECT * FROM treasury_payments WHERE company_id=? AND id=?',(co,i))
    j=read_one(c,'SELECT * FROM journal_entries WHERE company_id=? AND id=?',(co,r['entry_id']))
    try:
        s=json.loads(r['data']);ls=[dict(l) for l in c.execute('SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))]
        alloc=[dict(a) for a in c.execute('SELECT portfolio_id,maturity_revision,ordinal,amount FROM treasury_payment_allocations WHERE payment_id=? ORDER BY portfolio_id,ordinal',(i,))]
        if digest(r['data'])!=r['data_hash'] or j['status']!='contabilizado' or fingerprint(j,ls,j['number'])!=r['journal_hash'] or j['posted_hash']!=r['journal_hash'] or json.loads(j['draft'])!=s['journal'] or alloc!=s['allocations'] or sum(a['amount'] for a in alloc)!=r['amount'] or any(s[k]!=r[k] for k in ('treasury_id','method_id','contact_id','kind','original_id','event_date','reference','amount')):raise ValueError()
        t=read_one(c,'SELECT account_id FROM treasury_accounts WHERE company_id=? AND id=?',(co,r['treasury_id']))
        account=None
        for a in alloc:
            p=read_one(c,"""SELECT p.account_id,d.contact_id,d.direction,j.center_id FROM treasury_portfolio p JOIN accounting_external_documents d ON d.id=p.document_id AND d.company_id=p.company_id JOIN journal_entries j ON j.id=p.entry_id AND j.company_id=p.company_id WHERE p.id=? AND p.company_id=?""",(a['portfolio_id'],co))
            if p['contact_id']!=r['contact_id'] or p['direction']!='compra' or p['center_id']!=j['center_id'] or (account is not None and account!=p['account_id']):raise ValueError()
            account=p['account_id']
        n=r['amount'];expected=[(account,n,0),(t['account_id'],0,n)]
        if r['kind']=='rectificacion':expected=[(a,b2,d2) for a,d2,b2 in expected]
        if [(l['account_id'],l['debit'],l['credit']) for l in ls]!=expected:raise ValueError()
        if r['kind']=='rectificacion':
            old=read_one(c,'SELECT * FROM treasury_payments WHERE company_id=? AND id=? AND kind=?',(co,r['original_id'],'pago'))
            orig=json.loads(old['data'])
            if digest(old['data'])!=old['data_hash'] or s['allocations']!=orig['allocations'] or s['journal']['lines']!=[{**l,'debit':l['credit'],'credit':l['debit']} for l in orig['journal']['lines']]:raise ValueError()
    except (ValueError,TypeError,KeyError):raise HTTPException(409,'Pago o rectificación no íntegros')
    return {**dict(r),'data':s,'journal_number':j['number'],'year_id':j['year_id'],
      'reversed':bool(c.execute('SELECT 1 FROM treasury_payments WHERE company_id=? AND original_id=?',(co,i)).fetchone())}

def settlements(c,co,p,revision,parts,day):
    sums=[0]*len(parts)
    for r in c.execute("""SELECT DISTINCT r.id FROM treasury_payments r JOIN treasury_payment_allocations a ON a.payment_id=r.id
      WHERE r.company_id=? AND a.portfolio_id=? AND r.event_date<=? ORDER BY r.event_date,r.id""",(co,p['id'],day)):
        x=saved(c,co,r['id']);sign=1 if x['kind']=='pago' else -1
        for a in x['data']['allocations']:
            if a['portfolio_id']!=p['id']:continue
            n=a['ordinal']-1
            if a['maturity_revision']!=revision or not 0<=n<len(parts):raise HTTPException(409,'Asignación a vencimiento incoherente')
            sums[n]+=sign*a['amount']
            if not 0<=sums[n]<=parts[n]['amount']:raise HTTPException(409,'Saldo de vencimiento incoherente')
    return sums

def latest(c,co,pid):
    return c.execute("""SELECT MAX(r.event_date) FROM treasury_payments r JOIN treasury_payment_allocations a ON a.payment_id=r.id
       WHERE r.company_id=? AND a.portfolio_id=?""",(co,pid)).fetchone()[0]

def event_day(d):
    day=parse_date(d.get('date')).isoformat()
    if day>date.today().isoformat():raise HTTPException(422,'No se registra un pago futuro')
    return day

def proposal(c,co,d):
    day=event_day(d);tid=d.get('treasury_id');mid=d.get('method_id')
    if type(tid) is not int or type(mid) is not int:raise HTTPException(422,'Cuenta y medio obligatorios')
    t=one(c,"""SELECT t.*,a.active account_active FROM treasury_accounts t JOIN accounting_accounts a ON a.id=t.account_id AND a.company_id=t.company_id WHERE t.company_id=? AND t.id=?""",(co,tid))
    m=one(c,'SELECT * FROM treasury_methods WHERE company_id=? AND id=?',(co,mid))
    if not t['active'] or not t['account_active'] or not m['active'] or m['treasury_id']!=tid:raise HTTPException(422,'Cuenta o medio inactivo o no vinculado')
    reference=value(d,'reference',150);evidence=value(d,'evidence',250)
    if c.execute("SELECT 1 FROM treasury_payments WHERE company_id=? AND treasury_id=? AND reference=? AND kind='pago'",(co,tid,reference)).fetchone():raise HTTPException(409,'Referencia de pago ya registrada')
    raw=d.get('allocations')
    if not isinstance(raw,list) or not 1<=len(raw)<=90:raise HTTPException(422,'Entre 1 y 90 asignaciones')
    allocations=[];seen=set();docs={};identity=None;unknown=unmatched(c,co,'2199-12-31')
    for a in raw:
        if not isinstance(a,dict) or any(type(a.get(k)) is not int for k in ('document_id','maturity_revision','ordinal','amount')) or a['amount']<=0:raise HTTPException(422,'Asignación inválida')
        i=a['document_id']
        if i not in docs:
            x,amount,p=verified(c,co,i)
            if x['direction']!='compra' or not p or not x['account_active'] or x['account_id'] in unknown or x['entry_date']>day or c.execute('SELECT 1 FROM journal_entries WHERE company_id=? AND source_id=?',(co,x['entry_id'])).fetchone():raise HTTPException(409,'Factura no disponible para pago')
            last=latest(c,co,p['id'])
            if last and day<last:raise HTTPException(409,'Fecha anterior al último pago o rectificación')
            pair=(x['contact_id'],x['center_id'],x['account_id'])
            if identity is not None and pair!=identity:raise HTTPException(422,'Selecciona facturas del mismo proveedor, centro y subcuenta')
            identity=pair
            parts,rev=current_installments(c,co,p,x['issued']);paid=settlements(c,co,p,rev,parts,day)
            docs[i]=(p,parts,rev,paid)
        p,parts,rev,paid=docs[i];n=a['ordinal']-1
        from treasury_sepa import reserved
        if reserved(c,p['id'],n+1):raise HTTPException(409,'Cancela primero la remesa interna asociada')
        k=(p['id'],n)
        if k in seen or a['maturity_revision']!=rev or not 0<=n<len(parts) or a['amount']>parts[n]['amount']-paid[n]:raise HTTPException(409,'Vencimiento duplicado, desactualizado o sobrepago')
        seen.add(k);allocations.append({'portfolio_id':p['id'],'maturity_revision':rev,'ordinal':n+1,'amount':a['amount']})
    contact,center,account=identity
    if t['center_id'] is not None and t['center_id']!=center:raise HTTPException(422,'Centro de la cuenta de tesorería incompatible')
    amount=sum(a['amount'] for a in allocations)
    s=normalize(c,co,{'date':day,'description':'Pago a proveedor · '+reference,'reference':reference,'center_id':center,
        'lines':[{'account_id':account,'concept':'Liquidación de cartera','debit':amount,'credit':0},{'account_id':t['account_id'],'concept':'Pago a proveedor','debit':0,'credit':amount}]})
    return {'kind':'pago','original_id':None,'treasury_id':tid,'method_id':mid,'contact_id':contact,'event_date':day,'reference':reference,'evidence':evidence,'amount':amount,
       'allocations':sorted(allocations,key=lambda a:(a['portfolio_id'],a['ordinal'])),'journal':s}

def correction(c,co,i,d):
    old=saved(c,co,i);s=old['data'];day=event_day(d)
    if old['kind']!='pago' or old['reversed'] or day<old['event_date']:raise HTTPException(409,'Solo se rectifica una vez un pago original')
    from treasury_sepa import reserved
    for a in s['allocations']:
        if reserved(c,a['portfolio_id'],a['ordinal']):raise HTTPException(409,'Cancela primero la remesa interna asociada')
        if day<latest(c,co,a['portfolio_id']):raise HTTPException(409,'Fecha anterior al último movimiento de la factura')
    reason=value(d,'reason',200);reference=value(d,'reference',150)
    j=normalize(c,co,{**s['journal'],'date':day,'description':'Rectificación de pago · '+reason,'reference':reference,
       'lines':[{**l,'debit':l['credit'],'credit':l['debit']} for l in s['journal']['lines']]})
    return {**s,'kind':'rectificacion','original_id':i,'event_date':day,'reference':reference,'evidence':reason,'journal':j}

def listing(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return rows(c,"""SELECT r.id,r.kind,r.event_date,r.reference,r.amount,r.entry_id,r.original_id,t.name treasury_name,p.name contact_name,
          EXISTS(SELECT 1 FROM treasury_payments x WHERE x.original_id=r.id) reversed FROM treasury_payments r
          JOIN treasury_accounts t ON t.id=r.treasury_id AND t.company_id=r.company_id JOIN contacts p ON p.id=r.contact_id AND p.company_id=r.company_id
          WHERE r.company_id=? ORDER BY r.event_date DESC,r.id DESC LIMIT 200""",(co,))

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return saved(c,co,i)

def preview(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');writer(c,r,co);p=proposal(c,co,d);return {'proposal':p,'preview_hash':digest(canonical(p))}

def reverse_preview(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');writer(c,r,co);p=correction(c,co,i,d);return {'proposal':p,'preview_hash':digest(canonical(p))}

def execute(c,co,u,d,original=None):
    key=key_of(d);request=canonical({'original_id':original,'payload':{k:v for k,v in d.items() if k!='request_key'}})
    old=c.execute('SELECT id,request_data FROM treasury_payments WHERE company_id=? AND request_key=?',(co,key)).fetchone()
    if old:
        if old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
        return {'id':old['id'],'entry_id':saved(c,co,old['id'])['entry_id'],'replayed':True}
    p=correction(c,co,original,d) if original is not None else proposal(c,co,d)
    raw=canonical(p);h=digest(raw)
    if d.get('confirm') is not True or d.get('preview_hash')!=h:raise HTTPException(409,'Confirma propuesta vigente')
    jkey='treasury-payment-'+digest(key)[:48]
    if c.execute('SELECT 1 FROM journal_entries WHERE company_id=? AND (request_key=? OR post_key=?)',(co,jkey,jkey)).fetchone():raise HTTPException(409,'Identificador de asiento ocupado')
    eid=insert(c,co,u,p['journal'],jkey,canonical({'payment_hash':h}))
    j=finalize(c,co,u,get_entry(c,co,eid),jkey)
    i=c.execute("""INSERT INTO treasury_payments(company_id,entry_id,treasury_id,method_id,contact_id,kind,original_id,event_date,reference,amount,data,data_hash,journal_hash,request_key,request_data,created_by)
       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(co,eid,p['treasury_id'],p['method_id'],p['contact_id'],p['kind'],original,p['event_date'],p['reference'],p['amount'],raw,h,j['posted_hash'],key,request,u['id'])).lastrowid
    c.executemany('INSERT INTO treasury_payment_allocations(payment_id,portfolio_id,maturity_revision,ordinal,amount) VALUES(?,?,?,?,?)',[(i,a['portfolio_id'],a['maturity_revision'],a['ordinal'],a['amount']) for a in p['allocations']])
    audit(c,u,co,'treasury.payment.'+p['kind'],i);return {'id':i,'entry_id':eid,'replayed':False}

def post(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=writer(c,r,co);return execute(c,co,u,d)

def reverse(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=writer(c,r,co);return execute(c,co,u,d,i)

def payment_pdf(co:int,i:int,r:Request):
    from accounting_reports import pdf,sheet
    with db() as c:
        c.execute('BEGIN');access(c,r,co);x=saved(c,co,i)
        company=one(c,'SELECT name,tax_id FROM companies WHERE id=?',(co,))
        contact=one(c,'SELECT name FROM contacts WHERE company_id=? AND id=?',(co,x['contact_id']))
        account=one(c,'SELECT name,code FROM treasury_accounts WHERE company_id=? AND id=?',(co,x['treasury_id']))
        method=one(c,'SELECT name FROM treasury_methods WHERE company_id=? AND id=?',(co,x['method_id']))
        allocations=[]
        for a in x['data']['allocations']:
            d=one(c,'SELECT d.series,d.number FROM treasury_portfolio p JOIN accounting_external_documents d ON d.id=p.document_id AND d.company_id=p.company_id WHERE p.company_id=? AND p.id=?',(co,a['portfolio_id']))
            allocations.append([d['series']+' '+d['number'],a['maturity_revision'],a['ordinal'],a['amount']])
        meta={'informe':'Justificante interno de '+x['kind'],'empresa':company['name'],'ejercicio':str(x['year_id']),'NIF':company['tax_id'],
              'fecha':x['event_date'],'proveedor':contact['name'],'cuenta':account['code']+' · '+account['name'],'medio':method['name'],
              'referencia':x['reference'],'estado':'Rectificado' if x['reversed'] else 'Registrado','evidencia':x['data']['evidence'],'asiento':x['journal_number'],'huella':x['data_hash']}
    b=pdf(meta,[sheet('Asignaciones',['Factura','Revisión','Cuota','Importe'],allocations+[['TOTAL','','',x['amount']]])])
    return Response(b,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="ERP360-pago-{i}.pdf"','Cache-Control':'private, no-store'})
