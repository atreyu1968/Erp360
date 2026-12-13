"""Internal SEPA preparation. Deliberately non-bank-compatible export."""
import json,re
from datetime import date
from xml.etree import ElementTree as ET
from fastapi import Request,HTTPException,Response
from accounting_periods import parse_date
from accounting_bridge import digest
from fiscal_issuance_lab import canonical,key_of
from treasury import access,iban_of,bic_of
from treasury_portfolio import verified,record,unmatched

def register_batches(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_sepa_profiles(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),contact_id INTEGER NOT NULL REFERENCES contacts(id),
          revision INTEGER NOT NULL CHECK(revision>0),data TEXT NOT NULL,data_hash TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,contact_id,revision))""")
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_sepa_batches(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),treasury_id INTEGER NOT NULL REFERENCES treasury_accounts(id),
          code TEXT NOT NULL,data TEXT NOT NULL,data_hash TEXT NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,code),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_sepa_items(
          batch_id INTEGER NOT NULL REFERENCES treasury_sepa_batches(id),portfolio_id INTEGER NOT NULL REFERENCES treasury_portfolio(id),
          revision INTEGER NOT NULL,ordinal INTEGER NOT NULL,amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>0),
          PRIMARY KEY(batch_id,portfolio_id,ordinal))""")
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_sepa_cancellations(
          batch_id INTEGER PRIMARY KEY REFERENCES treasury_sepa_batches(id),company_id INTEGER NOT NULL REFERENCES companies(id),
          reason TEXT NOT NULL,created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        for table in ('treasury_sepa_profiles','treasury_sepa_batches','treasury_sepa_items','treasury_sepa_cancellations'):
            for action in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT,'Historial de remesas inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS sepa_profile_scope BEFORE INSERT ON treasury_sepa_profiles
          WHEN NOT EXISTS(SELECT 1 FROM contacts t WHERE t.id=NEW.contact_id AND t.company_id=NEW.company_id)
          OR NEW.revision<>(SELECT COALESCE(MAX(revision),0)+1 FROM treasury_sepa_profiles WHERE company_id=NEW.company_id AND contact_id=NEW.contact_id)
          BEGIN SELECT RAISE(ABORT,'Perfil incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS sepa_batch_scope BEFORE INSERT ON treasury_sepa_batches
          WHEN NOT EXISTS(SELECT 1 FROM treasury_accounts t WHERE t.id=NEW.treasury_id AND t.company_id=NEW.company_id AND t.kind='banco')
          BEGIN SELECT RAISE(ABORT,'Banco incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS sepa_item_scope BEFORE INSERT ON treasury_sepa_items
          WHEN NOT EXISTS(SELECT 1 FROM treasury_sepa_batches b JOIN treasury_portfolio p ON p.company_id=b.company_id WHERE b.id=NEW.batch_id AND p.id=NEW.portfolio_id)
          OR EXISTS(SELECT 1 FROM treasury_sepa_cancellations z WHERE z.batch_id=NEW.batch_id)
          OR EXISTS(SELECT 1 FROM treasury_sepa_items i WHERE i.portfolio_id=NEW.portfolio_id AND i.ordinal=NEW.ordinal
          AND NOT EXISTS(SELECT 1 FROM treasury_sepa_cancellations z WHERE z.batch_id=i.batch_id))
          BEGIN SELECT RAISE(ABORT,'Vencimiento reservado o incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS sepa_cancel_scope BEFORE INSERT ON treasury_sepa_cancellations
          WHEN NOT EXISTS(SELECT 1 FROM treasury_sepa_batches b WHERE b.id=NEW.batch_id AND b.company_id=NEW.company_id)
          BEGIN SELECT RAISE(ABORT,'Remesa incompatible'); END""")
        c.execute('CREATE INDEX IF NOT EXISTS sepa_item_portfolio ON treasury_sepa_items(portfolio_id,ordinal)')
        c.execute('PRAGMA user_version=56')
        c.execute("""CREATE TRIGGER IF NOT EXISTS sepa_no_generic_reversal BEFORE INSERT ON journal_entries
          WHEN NEW.source_id IS NOT NULL AND EXISTS(SELECT 1 FROM treasury_portfolio p JOIN treasury_sepa_items a ON a.portfolio_id=p.id
            WHERE p.company_id=NEW.company_id AND p.entry_id=NEW.source_id AND NOT EXISTS(SELECT 1 FROM treasury_sepa_cancellations z WHERE z.batch_id=a.batch_id))
          BEGIN SELECT RAISE(ABORT,'Factura reservada en remesa interna'); END""")
        # Final schema number is set by the beta migration, after subsequent modules.
    g['migrate']=migrate
    for method,path,fn in [('GET','treasury/sepa/options',options),('GET','treasury/sepa/profiles/{i}',profile_detail),('POST','treasury/sepa/profiles/{i}',profile_save),
        ('GET','treasury/sepa/batches',listing),('POST','treasury/sepa/batches/preview',preview),('POST','treasury/sepa/batches',create),
        ('GET','treasury/sepa/batches/{i}',detail),('POST','treasury/sepa/batches/{i}/cancel',cancel),('GET','treasury/sepa/batches/{i}/xml',xml_export)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def read(c,sql,args):
    v=c.execute(sql,args).fetchone()
    if not v:raise HTTPException(404,'Registro no encontrado')
    return v

def reserved(c,pid,ordinal=None):
    return bool(c.execute("""SELECT 1 FROM treasury_sepa_items i WHERE i.portfolio_id=? AND (? IS NULL OR i.ordinal=?)
      AND NOT EXISTS(SELECT 1 FROM treasury_sepa_cancellations z WHERE z.batch_id=i.batch_id)""",(pid,ordinal,ordinal)).fetchone())

def profile_history(c,co,i):
    out=[]
    for n,r in enumerate(c.execute('SELECT * FROM treasury_sepa_profiles WHERE company_id=? AND contact_id=? ORDER BY revision',(co,i)),1):
        try:
            s=json.loads(r['data'])
            if digest(r['data'])!=r['data_hash'] or s['contact_id']!=i or s['revision']!=n or r['revision']!=n or type(s['active']) is not bool:raise ValueError()
            if iban_of(s['iban'])!=s['iban'] or bic_of(s['bic'])!=s['bic']:raise ValueError()
        except (ValueError,TypeError,KeyError):raise HTTPException(409,'Perfil histórico no íntegro')
        out.append({**s,'hash':r['data_hash']})
    return out

def profile(c,co,i):
    v=c.execute('SELECT * FROM treasury_sepa_profiles WHERE company_id=? AND contact_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
    if not v:return None
    s=json.loads(v['data'])
    if digest(v['data'])!=v['data_hash'] or s['contact_id']!=i or s['revision']!=v['revision']:raise HTTPException(409,'Perfil no íntegro')
    return {**s,'hash':v['data_hash']}

def profile_detail(co:int,i:int,r:Request):
    with db() as c:
        access(c,r,co);t=one(c,'SELECT id,name,kind FROM contacts WHERE company_id=? AND id=?',(co,i))
        return {'contact':dict(t),'current':profile(c,co,i)}

def profile_save(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);t=one(c,'SELECT * FROM contacts WHERE company_id=? AND id=? AND active=1',(co,i))
        if c.execute("""SELECT 1 FROM treasury_sepa_items a JOIN treasury_portfolio p ON p.id=a.portfolio_id
          JOIN accounting_external_documents d ON d.id=p.document_id AND d.company_id=p.company_id
          WHERE p.company_id=? AND d.contact_id=? AND NOT EXISTS(SELECT 1 FROM treasury_sepa_cancellations z WHERE z.batch_id=a.batch_id)""",(co,i)).fetchone():raise HTTPException(409,'Cancela las reservas activas antes de modificar el perfil bancario')
        old=profile(c,co,i);rev=old['revision'] if old else 0
        if type(d.get('revision')) is not int or d['revision']!=rev:raise HTTPException(409,'Revisión desactualizada')
        if type(d.get('active')) is not bool:raise HTTPException(422,'Estado obligatorio')
        p={'contact_id':i,'revision':rev+1,'active':d['active'],'iban':iban_of(d.get('iban')),'bic':bic_of(d.get('bic')),
          'holder':value(d,'holder',140),'evidence':value(d,'evidence',250),'mandate':None}
        m=d.get('mandate')
        if m is not None:
            if t['kind']!='cliente' or not isinstance(m,dict) or m.get('scheme') not in ('CORE','B2B') or m.get('sequence') not in ('OOFF','RCUR') or m.get('confirmed') is not True:raise HTTPException(422,'Mandato no confirmado o incompatible')
            signed=parse_date(m.get('signed')).isoformat()
            if signed>date.today().isoformat():raise HTTPException(422,'Firma futura')
            p['mandate']={'scheme':m['scheme'],'sequence':m['sequence'],'reference':value(m,'reference',35),'signed':signed,
              'creditor_id':value(m,'creditor_id',35),'evidence':value(m,'evidence',250),'confirmed':True}
        raw=canonical(p);c.execute('INSERT INTO treasury_sepa_profiles(company_id,contact_id,revision,data,data_hash,created_by) VALUES(?,?,?,?,?,?)',(co,i,rev+1,raw,digest(raw),u['id']))
        audit(c,u,co,'treasury.sepa.profile',i);return {'revision':rev+1}

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'contacts':rows(c,'SELECT id,name,kind FROM contacts WHERE company_id=? AND active=1 ORDER BY name',(co,)),
          'banks':rows(c,"SELECT id,code,name FROM treasury_accounts WHERE company_id=? AND kind='banco' AND active=1 ORDER BY code",(co,)),
          'bank_execution_enabled':False}

def proposal(c,co,d):
    kind=d.get('kind')
    if kind not in ('SCT','CORE','B2B'):raise HTTPException(422,'Modalidad inválida')
    tid=d.get('treasury_id')
    if type(tid) is not int:raise HTTPException(422,'Banco obligatorio')
    t=one(c,"SELECT t.* FROM treasury_accounts t JOIN accounting_accounts a ON a.id=t.account_id AND a.company_id=t.company_id WHERE t.id=? AND t.company_id=? AND t.kind='banco' AND t.active=1 AND a.active=1",(tid,co))
    day=parse_date(d.get('execution_date')).isoformat();today=date.today().isoformat()
    if day<today:raise HTTPException(422,'Fecha prevista anterior a hoy')
    code=value(d,'code',35).upper()
    if not re.fullmatch(r'[A-Z0-9_-]+',code):raise HTTPException(422,'Código inválido')
    if c.execute('SELECT 1 FROM treasury_sepa_batches WHERE company_id=? AND code=?',(co,code)).fetchone():raise HTTPException(409,'Código duplicado')
    raw=d.get('items')
    if not isinstance(raw,list) or not 1<=len(raw)<=100:raise HTTPException(422,'Selecciona de 1 a 100 vencimientos')
    unknown=unmatched(c,co,'2199-12-31');items=[];seen=set()
    for a in raw:
        if not isinstance(a,dict) or any(type(a.get(k)) is not int for k in ('document_id','revision','ordinal')):raise HTTPException(422,'Vencimiento inválido')
        x=record(c,co,a['document_id'],today,unknown)
        if x['direction']!=('compra' if kind=='SCT' else 'venta') or x['state']!='confirmado' or not x['account_active'] or x['entry_date']>today or x['maturity_revision']!=a['revision']:raise HTTPException(409,'Factura no disponible')
        if c.execute("SELECT 1 FROM journal_entries WHERE company_id=? AND source_id=? AND status='contabilizado'",(co,x['entry_id'])).fetchone():raise HTTPException(409,'Factura revertida')
        n=a['ordinal'];k=(x['portfolio_id'],n)
        if k in seen or not 1<=n<=len(x['installments']) or reserved(c,*k):raise HTTPException(409,'Cuota duplicada o reservada')
        p=x['installments'][n-1]
        if not p['pending'] or not p['due_date'] or p['due_date']>day:raise HTTPException(422,'Cuota sin saldo, sin fecha o posterior a fecha prevista')
        if t['center_id'] is not None and t['center_id']!=x['center_id']:raise HTTPException(422,'Centro incompatible')
        v=profile(c,co,x['contact_id'])
        if not v or not v['active']:raise HTTPException(409,'Datos bancarios del tercero pendientes')
        if kind!='SCT' and (not v['mandate'] or v['mandate']['scheme']!=kind):raise HTTPException(409,'Mandato confirmado de modalidad correspondiente obligatorio')
        seen.add(k);items.append({'portfolio_id':k[0],'ordinal':n,'revision':a['revision'],'document_id':x['id'],'document':x['series']+' '+x['number'],
          'contact_id':x['contact_id'],'contact_name':x['contact_name'],'amount':p['pending'],'due_date':p['due_date'],'profile':v})
    return {'code':code,'kind':kind,'treasury_id':tid,'execution_date':day,'bank_iban':t['iban'],'currency':'EUR',
      'amount':sum(x['amount'] for x in items),'items':sorted(items,key=lambda x:(x['portfolio_id'],x['ordinal'])),
      'target_message':'pain.001.001.09' if kind=='SCT' else 'pain.008.001.08','bank_execution_enabled':False}

def saved(c,co,i):
    r=read(c,'SELECT * FROM treasury_sepa_batches WHERE company_id=? AND id=?',(co,i));p=json.loads(r['data'])
    items=[dict(x) for x in c.execute('SELECT portfolio_id,ordinal,revision,amount FROM treasury_sepa_items WHERE batch_id=? ORDER BY portfolio_id,ordinal',(i,))]
    if digest(r['data'])!=r['data_hash'] or p['code']!=r['code'] or p['treasury_id']!=r['treasury_id'] or p['bank_execution_enabled'] is not False or items!=[{k:x[k] for k in ('portfolio_id','ordinal','revision','amount')} for x in p['items']] or sum(x['amount'] for x in items)!=p['amount']:raise HTTPException(409,'Remesa no íntegra')
    for x in p['items']:
        v=read(c,'SELECT data,data_hash FROM treasury_sepa_profiles WHERE company_id=? AND contact_id=? AND revision=?',(co,x['contact_id'],x['profile']['revision']))
        if digest(v['data'])!=v['data_hash'] or {**json.loads(v['data']),'hash':v['data_hash']}!=x['profile']:raise HTTPException(409,'Perfil histórico incoherente')
    z=c.execute('SELECT reason,created FROM treasury_sepa_cancellations WHERE batch_id=? AND company_id=?',(i,co)).fetchone()
    return {'id':i,'data':p,'hash':r['data_hash'],'created':r['created'],'cancellation':dict(z) if z else None}

def preview(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');access(c,r,co,True);p=proposal(c,co,d);return {'proposal':p,'preview_hash':digest(canonical(p))}

def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d);req=canonical({k:v for k,v in d.items() if k!='request_key'})
        old=c.execute('SELECT id,request_data FROM treasury_sepa_batches WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['request_data']!=req:raise HTTPException(409,'Identificador reutilizado')
            return {'id':saved(c,co,old['id'])['id'],'replayed':True}
        p=proposal(c,co,d);raw=canonical(p);h=digest(raw)
        if d.get('confirm') is not True or d.get('preview_hash')!=h:raise HTTPException(409,'Confirma propuesta vigente')
        i=c.execute('INSERT INTO treasury_sepa_batches(company_id,treasury_id,code,data,data_hash,request_key,request_data,created_by) VALUES(?,?,?,?,?,?,?,?)',(co,p['treasury_id'],p['code'],raw,h,key,req,u['id'])).lastrowid
        c.executemany('INSERT INTO treasury_sepa_items(batch_id,portfolio_id,revision,ordinal,amount) VALUES(?,?,?,?,?)',[(i,x['portfolio_id'],x['revision'],x['ordinal'],x['amount']) for x in p['items']])
        audit(c,u,co,'treasury.sepa.prepare',i);return {'id':i,'replayed':False}

def listing(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return [{'id':x['id'],'code':x['data']['code'],'kind':x['data']['kind'],'amount':x['data']['amount'],'execution_date':x['data']['execution_date'],'cancelled':bool(x['cancellation'])} for x in
          (saved(c,co,r['id']) for r in c.execute('SELECT id FROM treasury_sepa_batches WHERE company_id=? ORDER BY id DESC LIMIT 200',(co,)))]

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return saved(c,co,i)

def cancel(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=saved(c,co,i)
        if x['cancellation'] or d.get('confirm') is not True or d.get('data_hash')!=x['hash']:raise HTTPException(409,'Remesa cancelada o confirmación inválida')
        c.execute('INSERT INTO treasury_sepa_cancellations(batch_id,company_id,reason,created_by) VALUES(?,?,?,?)',(i,co,value(d,'reason',250),u['id']))
        audit(c,u,co,'treasury.sepa.cancel',i);return {'id':i}

def xml_export(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);x=saved(c,co,i)
    # Custom namespace: intentionally cannot be accepted as a payment initiation message.
    p=x['data'];root=ET.Element('ERP360PreparacionInterna',{'xmlns':'urn:erp360:sepa:internal:1','noAptoBanco':'true','estado':'cancelado' if x['cancellation'] else 'preparado'})
    for k in ('code','kind','target_message','execution_date','currency','amount'):ET.SubElement(root,k).text=str(p[k])
    ET.SubElement(root,'data_hash').text=x['hash']
    for v in p['items']:
        n=ET.SubElement(root,'vencimiento')
        for k in ('document_id','portfolio_id','ordinal','revision','amount','due_date'):ET.SubElement(n,k).text=str(v[k])
        ET.SubElement(n,'iban_ultimos4').text=v['profile']['iban'][-4:]
    return Response(ET.tostring(root,encoding='utf-8',xml_declaration=True),media_type='application/xml',
      headers={'Content-Disposition':f'attachment; filename="ERP360-INTERNO-NO-BANCO-{i}.xml"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
