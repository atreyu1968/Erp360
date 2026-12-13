"""Salary remittance laboratory. No bank identifiers, bank XML, payment or journal writes."""
import hashlib,json,re
from datetime import date
from fastapi import Request,HTTPException,Response
from payroll import access
from treasury import access as treasury_access
from payroll_concepts import draft
from payroll_approval import latest as approval_latest,verified as approval_verified,readiness

def register_remittances(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','permit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_remittances(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,
          month TEXT NOT NULL,treasury_id INTEGER NOT NULL REFERENCES treasury_accounts(id),
          snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,code),UNIQUE(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_remittance_items(
          company_id INTEGER NOT NULL,batch_id INTEGER NOT NULL,draft_id INTEGER NOT NULL,
          approval_revision INTEGER NOT NULL,amount_cents INTEGER NOT NULL CHECK(typeof(amount_cents)='integer' AND amount_cents>0),
          PRIMARY KEY(batch_id,draft_id),FOREIGN KEY(company_id,batch_id) REFERENCES payroll_remittances(company_id,id),
          FOREIGN KEY(company_id,draft_id,approval_revision) REFERENCES payroll_approval_events(company_id,draft_id,revision))""")
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_remittance_events(
          company_id INTEGER NOT NULL,batch_id INTEGER NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
          state TEXT NOT NULL CHECK(state IN ('authorized','cancelled')),reason TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(batch_id,revision),FOREIGN KEY(company_id,batch_id) REFERENCES payroll_remittances(company_id,id))""")
        for table in ('payroll_remittances','payroll_remittance_items','payroll_remittance_events'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table}
                BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_remittance_scope BEFORE INSERT ON payroll_remittances
          WHEN NOT EXISTS(SELECT 1 FROM treasury_accounts t WHERE t.company_id=NEW.company_id AND t.id=NEW.treasury_id AND t.kind='banco' AND t.active=1)
          BEGIN SELECT RAISE(ABORT,'Banco incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_remittance_item_scope BEFORE INSERT ON payroll_remittance_items
          WHEN NOT EXISTS(SELECT 1 FROM payroll_approval_events e JOIN payroll_drafts d ON d.id=e.draft_id AND d.company_id=e.company_id
            JOIN payroll_remittances b ON b.id=NEW.batch_id AND b.company_id=e.company_id
            WHERE e.company_id=NEW.company_id AND e.draft_id=NEW.draft_id AND e.revision=NEW.approval_revision AND e.state='closed'
            AND d.month=b.month AND e.revision=(SELECT MAX(q.revision) FROM payroll_approval_events q WHERE q.company_id=e.company_id AND q.draft_id=e.draft_id))
          OR EXISTS(SELECT 1 FROM payroll_remittance_events WHERE batch_id=NEW.batch_id)
          OR EXISTS(SELECT 1 FROM payroll_remittance_items i WHERE i.company_id=NEW.company_id AND i.draft_id=NEW.draft_id
            AND NOT EXISTS(SELECT 1 FROM payroll_remittance_events e WHERE e.batch_id=i.batch_id AND e.state='cancelled'))
          BEGIN SELECT RAISE(ABORT,'Nómina incompatible o reservada'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_remittance_event_scope BEFORE INSERT ON payroll_remittance_events
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM payroll_remittance_events WHERE batch_id=NEW.batch_id),1)
          OR EXISTS(SELECT 1 FROM payroll_remittance_events WHERE batch_id=NEW.batch_id AND state='cancelled')
          OR (NEW.state='authorized' AND (NEW.revision<>1 OR EXISTS(SELECT 1 FROM payroll_remittances b WHERE b.id=NEW.batch_id AND b.actor=NEW.actor)))
          BEGIN SELECT RAISE(ABORT,'Decisión incompatible'); END""")
        c.execute('PRAGMA user_version=86')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','/options',options),('GET','',listing),('POST','',create),
                             ('GET','/{i}',detail),('POST','/{i}/decision',decision),('GET','/{i}/export',export)]:
        app.add_api_route('/api/c/{co}/payroll-remittances'+suffix,fn,methods=[method])

def auth(c,r,co,write=False):
    u=access(c,r,co);treasury_access(c,r,co,write);return u

def month_of(v):
    if not isinstance(v,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}',v):raise HTTPException(422,'Mes inválido')
    try:date.fromisoformat(v+'-01')
    except ValueError:raise HTTPException(422,'Mes inválido')
    return v

def bank(c,co,i):
    return dict(one(c,"""SELECT t.id,t.code,t.name,t.revision,t.center_id FROM treasury_accounts t JOIN accounting_accounts a
      ON a.company_id=t.company_id AND a.id=t.account_id WHERE t.company_id=? AND t.id=? AND t.kind='banco' AND t.active=1 AND a.active=1""",(co,i)))

def reserved(c,co,i):
    return bool(c.execute("""SELECT 1 FROM payroll_remittance_items a WHERE a.company_id=? AND a.draft_id=?
      AND NOT EXISTS(SELECT 1 FROM payroll_remittance_events e WHERE e.batch_id=a.batch_id AND e.state='cancelled')""",(co,i)).fetchone())

def salary(c,co,i,rev,month):
    h=draft(c,co,i);e=approval_latest(c,co,i)
    if not e or e['state']!='closed' or e['revision']!=rev or h['month']!=month:raise HTTPException(409,'Nómina no cerrada o revisión modificada')
    data=approval_verified(e);current,problems=readiness(c,co,i,h)
    if problems or current!=data:raise HTTPException(409,'Orígenes salariales modificados')
    cents=data['totals']['net_cents']
    if type(cents) is not int or cents<=0:raise HTTPException(422,'Líquido no positivo')
    if hashlib.sha256(h['input_snapshot'].encode()).hexdigest()!=h['input_digest']:raise HTTPException(503,'Borrador no verificable')
    w=json.loads(h['input_snapshot'])['worker']
    return {'draft_id':i,'approval_revision':rev,'approval_digest':e['digest'],'worker_code':w['code'],'amount_cents':cents}

def options(co:int,r:Request,month:str,offset:int=0):
    month_of(month)
    if offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');auth(c,r,co)
        candidates=rows(c,"""SELECT d.id,e.revision,e.snapshot FROM payroll_drafts d JOIN payroll_approval_events e
          ON e.company_id=d.company_id AND e.draft_id=d.id WHERE d.company_id=? AND d.month=? AND e.state='closed'
          AND e.revision=(SELECT MAX(q.revision) FROM payroll_approval_events q WHERE q.company_id=e.company_id AND q.draft_id=e.draft_id)
          AND NOT EXISTS(SELECT 1 FROM payroll_remittance_items a WHERE a.company_id=d.company_id AND a.draft_id=d.id
            AND NOT EXISTS(SELECT 1 FROM payroll_remittance_events z WHERE z.batch_id=a.batch_id AND z.state='cancelled'))
          ORDER BY d.id LIMIT 101 OFFSET ?""",(co,month,offset))
        items=[]
        for x in candidates[:100]:
            try:items.append(salary(c,co,x['id'],x['revision'],month))
            except HTTPException as e:
                if e.status_code not in (409,422):raise
        return {'items':items,'more':len(candidates)>100,'banks':rows(c,"""SELECT t.id,t.code,t.name,t.revision FROM treasury_accounts t JOIN accounting_accounts a
          ON a.id=t.account_id AND a.company_id=t.company_id WHERE t.company_id=? AND t.kind='banco' AND t.active=1 AND a.active=1 AND t.center_id IS NULL ORDER BY t.code""",(co,)),
          'bank_execution_enabled':False}

def listing(co:int,r:Request,month:str,offset:int=0):
    month_of(month)
    if offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        auth(c,r,co)
        return {'items':rows(c,"""SELECT b.id,b.code,b.month,b.created,b.actor,COALESCE((SELECT state FROM payroll_remittance_events e WHERE e.batch_id=b.id ORDER BY revision DESC LIMIT 1),'prepared') state,
          (SELECT SUM(amount_cents) FROM payroll_remittance_items a WHERE a.batch_id=b.id) total_cents
          FROM payroll_remittances b WHERE b.company_id=? AND b.month=? ORDER BY b.id DESC LIMIT 100 OFFSET ?""",(co,month,offset))}

def canonical(d):
    return json.dumps(d,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)

def create(co:int,r:Request,d:dict):
    if set(d)!={'code','month','treasury_id','bank_revision','execution_date','items','confirm_lab'} or d['confirm_lab'] is not True or any(type(d[k]) is not int for k in ('treasury_id','bank_revision')) or not isinstance(d['code'],str) or not re.fullmatch(r'[A-Z0-9_-]{1,35}',d['code']) or not isinstance(d['items'],list) or not 1<=len(d['items'])<=100:raise HTTPException(422,'Datos inválidos')
    month=month_of(d['month'])
    try:day=date.fromisoformat(d['execution_date'])
    except (ValueError,TypeError):raise HTTPException(422,'Fecha inválida')
    if day.isoformat()!=d['execution_date'] or day<date.today() or day.isoformat()[:7]<month:raise HTTPException(422,'Fecha prevista incompatible')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r,co,True);t=bank(c,co,d['treasury_id'])
        if t['revision']!=d['bank_revision']:raise HTTPException(409,'Banco modificado')
        if t['center_id'] is not None:raise HTTPException(422,'Solo banco general; falta imputación salarial por centros')
        if c.execute('SELECT 1 FROM payroll_remittances WHERE company_id=? AND code=?',(co,d['code'])).fetchone():raise HTTPException(409,'Código duplicado')
        items=[];seen=set()
        for v in d['items']:
            if not isinstance(v,dict) or set(v)!={'draft_id','approval_revision'} or any(type(n) is not int for n in v.values()):raise HTTPException(422,'Nómina inválida')
            i=v['draft_id']
            if i in seen or reserved(c,co,i):raise HTTPException(409,'Nómina duplicada o reservada')
            seen.add(i);items.append(salary(c,co,i,v['approval_revision'],month))
        items.sort(key=lambda v:v['draft_id'])
        data={'code':d['code'],'month':month,'bank':t,'execution_date':day.isoformat(),'items':items,
              'total_cents':sum(v['amount_cents'] for v in items),'currency':'EUR','mode':'laboratory','bank_execution_enabled':False}
        raw=canonical(data);digest=hashlib.sha256(raw.encode()).hexdigest()
        i=c.execute('INSERT INTO payroll_remittances(company_id,code,month,treasury_id,snapshot,digest,actor) VALUES(?,?,?,?,?,?,?)',(co,d['code'],month,t['id'],raw,digest,u['id'])).lastrowid
        c.executemany('INSERT INTO payroll_remittance_items(company_id,batch_id,draft_id,approval_revision,amount_cents) VALUES(?,?,?,?,?)',[(co,i,v['draft_id'],v['approval_revision'],v['amount_cents']) for v in items])
        audit(c,u,co,'payroll.remittance.create',i);return {'id':i,'state':'prepared','snapshot':data}

def verify_batch(c,b):
    if hashlib.sha256(b['snapshot'].encode()).hexdigest()!=b['digest']:raise HTTPException(503,'Remesa no verificable')
    d=json.loads(b['snapshot']);items=[dict(v) for v in c.execute('SELECT draft_id,approval_revision,amount_cents FROM payroll_remittance_items WHERE company_id=? AND batch_id=? ORDER BY draft_id',(b['company_id'],b['id']))]
    if items!=[{k:v[k] for k in ('draft_id','approval_revision','amount_cents')} for v in d['items']] or not items or sum(v['amount_cents'] for v in items)!=d['total_cents'] or d['bank_execution_enabled'] is not False or d['mode']!='laboratory' or d['code']!=b['code'] or d['month']!=b['month'] or d['bank']['id']!=b['treasury_id']:raise HTTPException(503,'Remesa no conciliada')
    for v in d['items']:
        e=c.execute('SELECT * FROM payroll_approval_events WHERE company_id=? AND draft_id=? AND revision=?',(b['company_id'],v['draft_id'],v['approval_revision'])).fetchone()
        h=c.execute('SELECT * FROM payroll_drafts WHERE company_id=? AND id=?',(b['company_id'],v['draft_id'])).fetchone()
        if not e or not h or e['state']!='closed' or h['month']!=b['month'] or e['digest']!=v['approval_digest'] or approval_verified(e)['totals']['net_cents']!=v['amount_cents']:
            raise HTTPException(503,'Origen histórico de remesa no conciliado')
        if hashlib.sha256(h['input_snapshot'].encode()).hexdigest()!=h['input_digest'] or json.loads(h['input_snapshot'])['worker']['code']!=v['worker_code']:
            raise HTTPException(503,'Trabajador histórico no verificable')
    return d

def read_batch(c,co,i):
    b=one(c,'SELECT * FROM payroll_remittances WHERE company_id=? AND id=?',(co,i));d=verify_batch(c,b)
    events=rows(c,'SELECT revision,state,reason,actor,created FROM payroll_remittance_events WHERE company_id=? AND batch_id=? ORDER BY revision',(co,i))
    return b,d,events

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=auth(c,r,co);b,d,e=read_batch(c,co,i)
        return {'snapshot':d,'digest':b['digest'],'actor':b['actor'],'state':e[-1]['state'] if e else 'prepared','revision':len(e),'history':e,'own_batch':b['actor']==u['id']}

def decision(co:int,i:int,r:Request,d:dict):
    if set(d)!={'revision','action','reason'} or type(d['revision']) is not int or d['action'] not in ('authorize','cancel') or not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:raise HTTPException(422,'Decisión inválida')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r,co,True);b,data,e=read_batch(c,co,i)
        if d['revision']!=len(e) or (e and e[-1]['state']=='cancelled'):raise HTTPException(409,'Estado modificado')
        if d['action']=='authorize':
            permit(c,u,co,'nominas_aprobacion',True)
            if u['id']==b['actor']:raise HTTPException(403,'Se requiere otro responsable')
            if e:raise HTTPException(409,'Remesa ya autorizada')
            if bank(c,co,b['treasury_id'])!=data['bank'] or data['execution_date']<date.today().isoformat():raise HTTPException(409,'Banco o fecha modificados')
            if any(salary(c,co,v['draft_id'],v['approval_revision'],b['month'])!=v for v in data['items']):raise HTTPException(409,'Importes modificados')
        elif e:
            permit(c,u,co,'nominas_aprobacion',True)
            if u['id']==b['actor']:raise HTTPException(403,'Cancelación autorizada requiere otro responsable')
        state='authorized' if d['action']=='authorize' else 'cancelled'
        rev=len(e)+1;c.execute('INSERT INTO payroll_remittance_events(company_id,batch_id,revision,state,reason,actor) VALUES(?,?,?,?,?,?)',(co,i,rev,state,d['reason'].strip(),u['id']))
        audit(c,u,co,'payroll.remittance.'+d['action'],i);return {'state':state,'revision':rev}

def export(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r,co);b,d,e=read_batch(c,co,i)
        state=e[-1]['state'] if e else 'prepared'
        if state!='authorized':raise HTTPException(409,'Se requiere remesa autorizada de ensayo')
        if bank(c,co,b['treasury_id'])!=d['bank'] or d['execution_date']<date.today().isoformat():raise HTTPException(409,'Banco o fecha desactualizados; cancela y prepara otra remesa')
        if any(salary(c,co,v['draft_id'],v['approval_revision'],b['month'])!=v for v in d['items']):raise HTTPException(409,'Orígenes salariales modificados')
        raw=canonical({'warning':'ENSAYO - NO ES SEPA NI ORDEN BANCARIA','state':state,'digest':b['digest'],'snapshot':d})
        audit(c,u,co,'payroll.remittance.export',i)
        return Response(raw,media_type='application/json',headers={'Content-Disposition':f'attachment; filename="ERP360-ENSAYO-{i}.json"','Cache-Control':'no-store'})
