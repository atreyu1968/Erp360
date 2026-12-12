"""Accounting registration of externally issued real documents, with explicit review.
No fiscal issuance, no posting of internal drafts or laboratory records.
"""
import json,re
from fastapi import Request,HTTPException
from accounting_journal import normalize,insert,finalize,get_entry
from accounting_periods import parse_date
from fiscal_issuance_lab import canonical,key_of
from accounting_bridge import digest
from facturae_inbox import nif

def register_document_accounting(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_contact_links(
          company_id INTEGER NOT NULL REFERENCES companies(id),contact_id INTEGER NOT NULL REFERENCES contacts(id),
          account_id INTEGER NOT NULL REFERENCES accounting_accounts(id),PRIMARY KEY(company_id,contact_id),UNIQUE(company_id,account_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_product_links(
          company_id INTEGER NOT NULL REFERENCES companies(id),product_id INTEGER NOT NULL REFERENCES products(id),
          sale_account_id INTEGER REFERENCES accounting_accounts(id),purchase_account_id INTEGER REFERENCES accounting_accounts(id),
          PRIMARY KEY(company_id,product_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_external_documents(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          direction TEXT NOT NULL CHECK(direction IN ('venta','compra')),
          contact_id INTEGER NOT NULL REFERENCES contacts(id),issuer_nif TEXT NOT NULL,recipient_nif TEXT NOT NULL,
          series TEXT NOT NULL,number TEXT NOT NULL,issued TEXT NOT NULL,
          preparation_id INTEGER REFERENCES invoice_preparations(id),purchase_order_id INTEGER REFERENCES purchase_orders(id),
          data TEXT NOT NULL,data_hash TEXT NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,direction,issuer_nif,series,number),UNIQUE(company_id,request_key),UNIQUE(company_id,preparation_id),UNIQUE(company_id,purchase_order_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_document_postings(
          company_id INTEGER NOT NULL REFERENCES companies(id),document_id INTEGER NOT NULL REFERENCES accounting_external_documents(id),
          entry_id INTEGER NOT NULL REFERENCES journal_entries(id),request_key TEXT NOT NULL,
          approved_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,document_id),UNIQUE(entry_id),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS external_doc_tenant BEFORE INSERT ON accounting_external_documents
          WHEN NOT EXISTS(SELECT 1 FROM contacts t WHERE t.id=NEW.contact_id AND t.company_id=NEW.company_id
              AND t.kind=CASE NEW.direction WHEN 'venta' THEN 'cliente' ELSE 'proveedor' END)
          BEGIN SELECT RAISE(ABORT,'Contacto de otra empresa o tipo incorrecto'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS accounting_document_posting_tenant BEFORE INSERT ON accounting_document_postings
          WHEN NOT EXISTS(SELECT 1 FROM accounting_external_documents d JOIN journal_entries j ON j.id=NEW.entry_id AND j.company_id=d.company_id
            WHERE d.id=NEW.document_id AND d.company_id=NEW.company_id AND j.status='contabilizado')
          BEGIN SELECT RAISE(ABORT,'Vínculo documental inválido'); END""")
        for table in ('accounting_external_documents','accounting_document_postings'):
            for action in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
                    BEGIN SELECT RAISE(ABORT,'Registro documental inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS contact_account_tenant BEFORE INSERT ON accounting_contact_links
          WHEN NOT EXISTS(SELECT 1 FROM contacts t JOIN accounting_accounts a ON a.id=NEW.account_id AND a.company_id=t.company_id
            WHERE t.id=NEW.contact_id AND t.company_id=NEW.company_id AND length(a.code)>3 AND a.active=1
            AND ((t.kind='cliente' AND substr(a.code,1,3)='430') OR (t.kind='proveedor' AND substr(a.code,1,3) IN ('400','410'))))
          BEGIN SELECT RAISE(ABORT,'Subcuenta de contacto inválida'); END""")
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS contact_account_no_{action.lower()} BEFORE {action} ON accounting_contact_links
                BEGIN SELECT RAISE(ABORT,'Asignación individual inmutable'); END""")
        c.execute('PRAGMA user_version=40')
    g['migrate']=migrate
    for method,path,fn in [('GET','accounting/document-options',options),('PUT','accounting/contact-account/{i}',contact_link),('POST','accounting/contact-account/{i}/generate',generate_contact),
      ('PUT','accounting/product-accounts/{i}',product_link),('GET','accounting/external-documents',listing),
      ('POST','accounting/external-documents',create),('POST','accounting/external-documents/preview',preview),
      ('GET','accounting/external-documents/{i}',detail),('POST','accounting/external-documents/{i}/post',post)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'contabilidad',write);return u

def account(c,co,i,prefixes):
    if type(i) is not int:raise HTTPException(422,'Cuenta obligatoria')
    a=one(c,'SELECT * FROM accounting_accounts WHERE company_id=? AND id=? AND active=1',(co,i))
    if not any(a['code'].startswith(p) for p in prefixes):raise HTTPException(422,'Cuenta incompatible con la operación')
    return a

def contact_link(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        t=one(c,'SELECT * FROM contacts WHERE company_id=? AND id=? AND active=1',(co,i))
        a=account(c,co,d.get('account_id'),('430',) if t['kind']=='cliente' else ('400','410'))
        if len(a['code'])<=3:raise HTTPException(422,'Selecciona una subcuenta individualizada')
        if c.execute('SELECT 1 FROM accounting_contact_links WHERE company_id=? AND account_id=? AND contact_id<>?',(co,a['id'],i)).fetchone():raise HTTPException(409,'Subcuenta asignada a otro contacto')
        old=c.execute('SELECT account_id FROM accounting_contact_links WHERE company_id=? AND contact_id=?',(co,i)).fetchone()
        if old and old[0]!=a['id']:raise HTTPException(409,'La subcuenta asignada es permanente en esta versión')
        c.execute('INSERT OR IGNORE INTO accounting_contact_links VALUES(?,?,?)',(co,i,a['id']))
        audit(c,u,co,'accounting.contact.link',i);return {'ok':True}

def generate_contact(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        t=one(c,'SELECT * FROM contacts WHERE company_id=? AND id=? AND active=1',(co,i))
        old=c.execute('SELECT account_id FROM accounting_contact_links WHERE company_id=? AND contact_id=?',(co,i)).fetchone()
        if old:return {'account_id':old[0],'replayed':True}
        prefix='430' if t['kind']=='cliente' else '400'
        p=one(c,'SELECT id FROM accounting_accounts WHERE company_id=? AND code=? AND active=1',(co,prefix))
        used={x[0] for x in c.execute('SELECT code FROM accounting_accounts WHERE company_id=? AND code LIKE ?',(co,prefix+'%'))}
        number=1
        while prefix+str(number).zfill(5) in used:number+=1
        if number>99999:raise HTTPException(409,'Numeración de subcuentas agotada')
        a=c.execute("INSERT INTO accounting_accounts(company_id,code,name,parent_id,origin) VALUES(?,?,?,?,'custom')",(co,prefix+str(number).zfill(5),t['name'][:180],p['id'])).lastrowid
        c.execute('INSERT INTO accounting_contact_links VALUES(?,?,?)',(co,i,a))
        audit(c,u,co,'accounting.contact.generate',i);return {'account_id':a,'replayed':False}

def product_link(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        one(c,'SELECT id FROM products WHERE company_id=? AND id=?',(co,i))
        sale=d.get('sale_account_id');purchase=d.get('purchase_account_id')
        if sale is not None:account(c,co,sale,('70',))
        if purchase is not None:account(c,co,purchase,('60','62','2'))
        c.execute('INSERT INTO accounting_product_links VALUES(?,?,?,?) ON CONFLICT(company_id,product_id) DO UPDATE SET sale_account_id=excluded.sale_account_id,purchase_account_id=excluded.purchase_account_id',(co,i,sale,purchase))
        audit(c,u,co,'accounting.product.link',i);return {'ok':True}

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'contacts':rows(c,"""SELECT t.id,t.kind,t.name,t.tax_id,a.account_id FROM contacts t LEFT JOIN accounting_contact_links a
                  ON a.company_id=t.company_id AND a.contact_id=t.id WHERE t.company_id=? AND t.active=1 ORDER BY t.name""",(co,)),
                'products':rows(c,"""SELECT p.id,p.sku,p.name,a.sale_account_id,a.purchase_account_id FROM products p LEFT JOIN accounting_product_links a
                  ON a.company_id=p.company_id AND a.product_id=p.id WHERE p.company_id=? AND p.active=1 ORDER BY p.name""",(co,)),
                'accounts':rows(c,'SELECT id,code,name FROM accounting_accounts WHERE company_id=? AND active=1 ORDER BY code',(co,)),
                'centers':rows(c,'SELECT id,code,name FROM centers WHERE company_id=? AND active=1 ORDER BY name',(co,)),
                'region':one(c,'SELECT region FROM companies WHERE id=?',(co,))['region']}

def cents(v):
    if type(v) is not int or not 0<=v<=10**12:raise HTTPException(422,'Importe en céntimos inválido')
    return v

def prepare(c,co,d):
    direction=d.get('direction')
    if direction not in ('venta','compra') or d.get('external_confirmed') is not True:raise HTTPException(422,'Confirma una factura real externa')
    if d.get('source') not in ('externa_manual',):raise HTTPException(422,'Solo documentos reales registrados manualmente')
    day=parse_date(d.get('issued')).isoformat();date=parse_date(d.get('date')).isoformat()
    if date<day:raise HTTPException(422,'Fecha contable anterior a la fecha documental no admitida en esta versión')
    if type(d.get('contact_id')) is not int:raise HTTPException(422,'Contacto obligatorio')
    t=one(c,'SELECT * FROM contacts WHERE company_id=? AND id=? AND kind=? AND active=1',(co,d['contact_id'],'cliente' if direction=='venta' else 'proveedor'))
    company=one(c,'SELECT * FROM companies WHERE id=?',(co,))
    own,other=nif(company['tax_id']),nif(t['tax_id'])
    if any(not re.fullmatch(r'[A-Z0-9]{3,30}',x) for x in (own,other)) or own==other:raise HTTPException(422,'Identificadores fiscales diferenciados obligatorios')
    series=value(d,'series',60,False).upper();number=value(d,'number',60).upper()
    if number.startswith('LAB-') or series.startswith('LAB-'):raise HTTPException(422,'Numeración de laboratorio no admitida')
    contact_id=d.get('contact_account_id')
    if contact_id is None:
        link=c.execute('SELECT account_id FROM accounting_contact_links WHERE company_id=? AND contact_id=?',(co,t['id'])).fetchone()
        contact_id=link[0] if link else None
    counter=account(c,co,contact_id,('430',) if direction=='venta' else ('400','410'))
    mapped=c.execute('SELECT contact_id FROM accounting_contact_links WHERE company_id=? AND account_id=?',(co,counter['id'])).fetchone()
    if len(counter['code'])<=3 or not mapped or mapped[0]!=t['id']:raise HTTPException(409,'Asigna primero una subcuenta individual al contacto')
    tax=d.get('tax');retained=cents(d.get('withholding',0));surcharge=cents(d.get('surcharge',0))
    if tax!=company['region'] or (surcharge and (direction!='venta' or tax!='IVA')):raise HTTPException(422,'Régimen fiscal o recargo no admitido')
    raw=d.get('lines')
    if not isinstance(raw,list) or not 1<=len(raw)<=90:raise HTTPException(422,'Entre 1 y 90 líneas')
    base=quota=0;legs=[];details=[];sale=direction=='venta'
    def leg(a,n,debit,concept):
        if n:legs.append({'account_id':a['id'],'concept':concept,'debit':n if debit else 0,'credit':0 if debit else n})
    for l in raw:
        if not isinstance(l,dict):raise HTTPException(422,'Línea inválida')
        net=cents(l.get('base'));vat=cents(l.get('tax_amount'));gross=cents(l.get('gross',net));discount=cents(l.get('discount',0))
        if not net or gross-discount!=net or vat>net:raise HTTPException(422,'Base, descuento o cuota incoherente')
        product=l.get('product_id');aid=l.get('account_id')
        if product is not None:
            if type(product) is not int:raise HTTPException(422,'Artículo inválido')
            one(c,'SELECT id FROM products WHERE company_id=? AND id=? AND active=1',(co,product))
            if aid is None:
                m=c.execute('SELECT sale_account_id,purchase_account_id FROM accounting_product_links WHERE company_id=? AND product_id=?',(co,product)).fetchone()
                aid=m[0 if sale else 1] if m else None
        a=account(c,co,aid,('70',) if sale else ('60','62','2'))
        concept=value(l,'description',250)
        details.append(dict(product_id=product,account_id=a['id'],description=concept,gross=gross,discount=discount,base=net,tax_amount=vat))
        leg(a,net,not sale,concept);base+=net;quota+=vat
    payable=base+quota+surcharge-retained
    if payable<=0 or retained>base:raise HTTPException(422,'Total o retención incoherentes')
    if d.get('total')!=payable or type(d.get('total')) is not int:raise HTTPException(422,'El líquido de la factura no coincide')
    if quota:leg(account(c,co,d.get('tax_account_id'),('477',) if sale else ('472',)),quota,not sale,tax)
    if surcharge:leg(account(c,co,d.get('surcharge_account_id'),('477',)),surcharge,False,'Recargo de equivalencia')
    if retained:leg(account(c,co,d.get('withholding_account_id'),('473',) if sale else ('4751',)),retained,sale,'Retención')
    leg(counter,payable,sale,'Contrapartida comercial')
    normalized=normalize(c,co,{'date':date,'description':('Venta' if sale else 'Compra')+' externa '+series+' '+number,
        'reference':series+' '+number,'center_id':d.get('center_id'),'lines':legs})
    return {'direction':direction,'source':'externa_manual','contact_id':t['id'],'issuer_nif':own if sale else other,'recipient_nif':other if sale else own,
        'series':series,'number':number,'issued':day,'tax':tax,'lines':details,'base':base,'tax_amount':quota,'withholding':retained,
        'surcharge':surcharge,'total':payable,'journal':normalized,'external_confirmed':True,'fiscal_issuance':False,
        'warnings':['Cuotas transcritas de documento externo; revisar deducibilidad, devengo, tipo y autenticidad. No es validación fiscal.']}

def origin(c,co,u,s,d):
    prep=d.get('preparation_id');order=d.get('purchase_order_id')
    if prep is None and order is None:return s
    if prep is not None and order is not None:raise HTTPException(422,'Solo un origen comercial')
    if prep is not None:
        if s['direction']!='venta' or type(prep) is not int:raise HTTPException(422,'Origen de venta inválido')
        permit(c,u,co,'facturacion')
        x=one(c,"""SELECT p.*,d.contact_id,d.center_id FROM invoice_preparations p JOIN documents d ON d.id=p.source_id AND d.company_id=p.company_id
              WHERE p.company_id=? AND p.id=?""",(co,prep))
        snap=json.loads(x['snapshot']);t=snap['totals']
        if x['contact_id']!=s['contact_id'] or x['center_id']!=s['journal']['center_id'] or snap.get('correction') or snap.get('status')!='borrador_no_fiscal' or snap.get('number') is not None or nif(snap['customer']['tax_id'])!=s['recipient_nif'] or nif(snap['issuer']['tax_id'])!=s['issuer_nif'] or snap['issuer']['region']!=s['tax'] or (t['base'],t['tax'],t.get('surcharge',0),t.get('withholding',0),t.get('payable',t['total']))!=(s['base'],s['tax_amount'],s['surcharge'],s['withholding'],s['total']):raise HTTPException(409,'La preparación no coincide con la factura externa')
        s['commercial_origin']={'kind':'preparation','id':prep,'revision':x['revision'],'hash':digest(x['snapshot'])}
    else:
        if s['direction']!='compra' or type(order) is not int:raise HTTPException(422,'Origen de compra inválido')
        permit(c,u,co,'compras')
        x=one(c,"""SELECT o.*,w.center_id FROM purchase_orders o JOIN warehouses w ON w.id=o.warehouse_id AND w.company_id=o.company_id
            WHERE o.company_id=? AND o.id=?""",(co,order))
        ls=rows(c,'SELECT * FROM purchase_lines WHERE order_id=? ORDER BY id',(order,))
        if x['status']!='recibido' or x['supplier_id']!=s['contact_id'] or x['center_id']!=s['journal']['center_id'] or not ls or any(l['received_qty']!=l['quantity'] for l in ls) or (sum(l['base'] for l in ls),sum(l['tax_amount'] for l in ls))!=(s['base'],s['tax_amount']) or s['withholding'] or s['surcharge']:raise HTTPException(409,'Solo pedido íntegramente recibido y coincidente')
        s['commercial_origin']={'kind':'purchase_order','id':order,'hash':digest(canonical({'order':dict(x),'lines':ls}))}
    return s

def preview(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co,True);s=origin(c,co,u,prepare(c,co,d),d)
        return {'document':s,'preview_hash':digest(canonical(s))}

def listing(co:int,r:Request):
    with db() as c:
        access(c,r,co)
        return rows(c,"""SELECT d.id,d.direction,d.series,d.number,d.issued,d.issuer_nif,t.name contact_name,p.entry_id
          FROM accounting_external_documents d JOIN contacts t ON t.id=d.contact_id AND t.company_id=d.company_id
          LEFT JOIN accounting_document_postings p ON p.company_id=d.company_id AND p.document_id=d.id WHERE d.company_id=? ORDER BY d.id DESC LIMIT 200""",(co,))

def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d);request=canonical({k:v for k,v in d.items() if k!='request_key'})
        old=c.execute('SELECT id,request_data FROM accounting_external_documents WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
            return {'id':old['id'],'replayed':True}
        s=origin(c,co,u,prepare(c,co,d),d);raw=canonical(s);h=digest(raw)
        if d.get('preview_hash')!=h:raise HTTPException(409,'Revisa de nuevo la propuesta')
        if c.execute('SELECT 1 FROM accounting_external_documents WHERE company_id=? AND direction=? AND issuer_nif=? AND series=? AND number=?',(co,s['direction'],s['issuer_nif'],s['series'],s['number'])).fetchone():raise HTTPException(409,'Documento ya registrado')
        prep=d.get('preparation_id');order=d.get('purchase_order_id')
        if c.execute('SELECT 1 FROM accounting_external_documents WHERE company_id=? AND (preparation_id=? OR purchase_order_id=?)',(co,prep,order)).fetchone():raise HTTPException(409,'Origen comercial ya vinculado')
        i=c.execute("""INSERT INTO accounting_external_documents(company_id,direction,contact_id,issuer_nif,recipient_nif,series,number,issued,preparation_id,purchase_order_id,data,data_hash,request_key,request_data,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(co,*[s[k] for k in ('direction','contact_id','issuer_nif','recipient_nif','series','number','issued')],prep,order,raw,h,key,request,u['id'])).lastrowid
        audit(c,u,co,'accounting.external.register',i);return {'id':i,'replayed':False}

def read_doc(c,co,i):
    x=one(c,'SELECT * FROM accounting_external_documents WHERE company_id=? AND id=?',(co,i))
    if digest(x['data'])!=x['data_hash']:raise HTTPException(409,'Huella documental inconsistente')
    return x,json.loads(x['data'])

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);x,s=read_doc(c,co,i)
        p=c.execute('SELECT * FROM accounting_document_postings WHERE company_id=? AND document_id=?',(co,i)).fetchone()
        return {'id':i,'document':s,'data_hash':x['data_hash'],'posting':dict(p) if p else None}

def post(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x,s=read_doc(c,co,i);key=key_of(d)
        if d.get('confirm') is not True or d.get('data_hash')!=x['data_hash']:raise HTTPException(422,'Confirma la revisión del documento exacto')
        old=c.execute('SELECT * FROM accounting_document_postings WHERE company_id=? AND document_id=?',(co,i)).fetchone()
        if old:
            if old['request_key']!=key:raise HTTPException(409,'Documento ya contabilizado')
            return {'entry_id':old['entry_id'],'replayed':True}
        if c.execute('SELECT 1 FROM accounting_document_postings WHERE company_id=? AND request_key=?',(co,key)).fetchone():raise HTTPException(409,'Identificador reutilizado')
        if s.get('commercial_origin'):
            o=s['commercial_origin']
            current=origin(c,co,u,dict(s),{'preparation_id':x['preparation_id'],'purchase_order_id':x['purchase_order_id']})
            if current['commercial_origin']!=o:raise HTTPException(409,'Origen comercial modificado desde la revisión')
        j=normalize(c,co,s['journal'],s['journal']['year_id'])
        if j!=s['journal']:raise HTTPException(409,'Propuesta modificada')
        journal_key='external-document-'+str(i)
        if c.execute('SELECT 1 FROM journal_entries WHERE company_id=? AND (request_key=? OR post_key=?)',(co,journal_key,journal_key)).fetchone():raise HTTPException(409,'Identificador contable ocupado')
        eid=insert(c,co,u,j,journal_key,canonical({'external_document_id':i,'hash':x['data_hash']}))
        result=finalize(c,co,u,get_entry(c,co,eid),journal_key)
        c.execute('INSERT INTO accounting_document_postings(company_id,document_id,entry_id,request_key,approved_by) VALUES(?,?,?,?,?)',(co,i,eid,key,u['id']))
        audit(c,u,co,'accounting.external.post',i)
        return {'entry_id':eid,'number':result['number'],'replayed':False}
