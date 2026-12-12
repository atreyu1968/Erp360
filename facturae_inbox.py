"""Reception quarantine for individual Facturae 3.2.2 EUR documents.
No posting, payment, stock movement, signature validation or network.
"""
import hashlib,json,os,re
from datetime import date,datetime,timezone
from decimal import Decimal,ROUND_HALF_UP
from pathlib import Path
from lxml import etree as E
from fastapi import Request,Response,HTTPException
from facturae_lab import NS,DS,validate

LIMIT=2_000_000

def register_inbox(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','role','one','rows','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS facturae_inbox(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          seller_nif TEXT NOT NULL,buyer_nif TEXT NOT NULL,series TEXT NOT NULL,number TEXT NOT NULL,
          issued TEXT NOT NULL,received TEXT NOT NULL,received_by INTEGER NOT NULL REFERENCES users(id),
          sha256 TEXT NOT NULL,xml BLOB NOT NULL,summary TEXT NOT NULL,
          UNIQUE(company_id,sha256),UNIQUE(company_id,seller_nif,series,number))""")
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS facturae_inbox_no_{action.lower()} BEFORE {action} ON facturae_inbox
            BEGIN SELECT RAISE(ABORT,'Documento recibido archivado'); END""")
        c.execute('PRAGMA user_version=31')
    g['migrate']=migrate
    for method,path,fn in [('GET','billing/facturae-inbox',listing),('POST','billing/facturae-inbox/preview',preview),('POST','billing/facturae-inbox',receive),('GET','billing/facturae-inbox/{i}',detail),('GET','billing/facturae-inbox/{i}/xml',download)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);role(c,u,co,{'admin'});permit(c,u,co,'facturacion',write);return u

def hash_bytes(raw):return hashlib.sha256(raw).hexdigest().upper()
def nif(v):return re.sub(r'[\s-]','',v).upper()
def text(parent,path,maxlen=250,required=True):
    matches=parent.findall(path)
    if not matches and not required:return ''
    if len(matches)!=1 or len(matches[0]) or matches[0].text is None:raise ValueError('Campo ausente o ambiguo: '+path)
    v=matches[0].text.strip()
    if not v or len(v)>maxlen:raise ValueError('Campo inválido: '+path)
    return v

def element(parent,path):
    x=parent.findall(path)
    if len(x)!=1:raise ValueError('Elemento ausente o ambiguo: '+path)
    return x[0]

def decimal_value(parent,path,required=True):
    s=text(parent,path,32,required)
    if not s:return Decimal(0)
    if not re.fullmatch(r'-?[0-9]{1,14}(?:\.[0-9]{1,8})?',s):raise ValueError('Importe inválido: '+path)
    return Decimal(s)

def cents(v):return int(v.quantize(Decimal('.01'),rounding=ROUND_HALF_UP)*100)

def parse(raw):
    if not raw or len(raw)>LIMIT:raise ValueError('XML vacío o demasiado grande')
    root=E.fromstring(raw,parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False,huge_tree=False))
    if root.getroottree().docinfo.doctype:raise ValueError('DTD no permitida')
    if root.tag!='{'+NS+'}Facturae':raise ValueError('Solo Facturae 3.2.2')
    h=element(root,'FileHeader')
    if text(h,'SchemaVersion')!='3.2.2' or text(h,'Modality')!='I':raise ValueError('Solo documentos individuales 3.2.2')
    parties=element(root,'Parties')
    seller=element(parties,'SellerParty');buyer=element(parties,'BuyerParty')
    sn=nif(text(seller,'TaxIdentification/TaxIdentificationNumber',30));bn=nif(text(buyer,'TaxIdentification/TaxIdentificationNumber',30))
    if not re.fullmatch(r'[A-Z0-9]{3,30}',sn) or not re.fullmatch(r'[A-Z0-9]{3,30}',bn):raise ValueError('Identificación fiscal inválida')
    if sn==bn:raise ValueError('Emisor y destinatario coinciden')
    inv=element(element(root,'Invoices'),'Invoice')
    header=element(inv,'InvoiceHeader');number=text(header,'InvoiceNumber',60);series=text(header,'InvoiceSeriesCode',60,False)
    issue=element(inv,'InvoiceIssueData');issued=text(issue,'IssueDate',10)
    if date.fromisoformat(issued).isoformat()!=issued:raise ValueError('Fecha inválida')
    if text(issue,'InvoiceCurrencyCode')!='EUR':raise ValueError('Solo moneda EUR')
    totals=element(inv,'InvoiceTotals')
    names=('TotalGrossAmount','TotalGrossAmountBeforeTaxes','TotalTaxOutputs','TotalTaxesWithheld','InvoiceTotal','TotalOutstandingAmount','TotalExecutableAmount')
    values={k:decimal_value(totals,k) for k in names}
    warnings=[]
    if cents(values['TotalGrossAmountBeforeTaxes']+values['TotalTaxOutputs']-values['TotalTaxesWithheld'])!=cents(values['InvoiceTotal']):warnings.append('TOTAL_FACTURA_INCONSISTENTE')
    lines=element(inv,'Items').findall('InvoiceLine')
    if not 1<=len(lines)<=500:raise ValueError('Entre 1 y 500 líneas')
    gross=sum((decimal_value(x,'GrossAmount') for x in lines),Decimal(0))
    if cents(gross)!=cents(values['TotalGrossAmount']):warnings.append('SUMA_LINEAS_INCONSISTENTE')
    if cents(values['TotalGrossAmount']-decimal_value(totals,'TotalGeneralDiscounts',False)+decimal_value(totals,'TotalGeneralSurcharges',False))!=cents(values['TotalGrossAmountBeforeTaxes']):warnings.append('BASE_INCONSISTENTE')
    outputs=inv.findall('TaxesOutputs/Tax')
    withheld=inv.findall('TaxesWithheld/Tax')
    if cents(sum((decimal_value(x,'TaxAmount/TotalAmount') for x in outputs),Decimal(0)))!=cents(values['TotalTaxOutputs']):warnings.append('CUOTAS_REPERCUTIDAS_INCONSISTENTES')
    if cents(sum((decimal_value(x,'TaxAmount/TotalAmount') for x in withheld),Decimal(0)))!=cents(values['TotalTaxesWithheld']):warnings.append('RETENCIONES_INCONSISTENTES')
    batch=element(h,'Batch')
    if text(batch,'InvoicesCount')!='1' or text(batch,'InvoiceCurrencyCode')!='EUR':raise ValueError('Lote no individual o moneda no admitida')
    for b,k in [('TotalInvoicesAmount','InvoiceTotal'),('TotalOutstandingAmount','TotalOutstandingAmount'),('TotalExecutableAmount','TotalExecutableAmount')]:
        if cents(decimal_value(batch,b+'/TotalAmount'))!=cents(values[k]):warnings.append('LOTE_'+b+'_INCONSISTENTE')
    signed=bool(root.findall('{'+DS+'}Signature'))
    warnings.append('FIRMA_NO_VERIFICADA' if signed else 'SIN_FIRMA')
    return {'seller_nif':sn,'buyer_nif':bn,'series':series,'number':number,'issued':issued,'currency':'EUR','invoice_class':text(header,'InvoiceClass',4),'totals':{k:str(v) for k,v in values.items()},'lines':len(lines),'signature_present':signed,'signature_verified':False,'warnings':warnings,'sha256':hash_bytes(raw)}

async def raw_body(r):
    if r.headers.get('content-type','').split(';')[0].lower() not in ('application/xml','text/xml','application/octet-stream'):raise HTTPException(415,'Envía un fichero XML')
    chunks=[];size=0
    async for b in r.stream():
        size+=len(b)
        if size>LIMIT:raise HTTPException(413,'XML supera 2 MB')
        chunks.append(b)
    return b''.join(chunks)

def describe(raw):
    try:s=parse(raw)
    except (ValueError,E.LxmlError,ArithmeticError) as ex:raise HTTPException(422,'Facturae no admitido: '+str(ex)[:180])
    v=validate(os.environ.get('ERP_FACTURAE_XSD_DIR',str(Path(__file__).parent/'facturae_xsd')),raw)
    return {**s,'xsd_status':v['status'],'xsd_valid':v['valid'],'xsd_schema_hashes':v['sha256'],'state':'pendiente_revision','posting':False}

def recipient(c,co,s):
    company=one(c,'SELECT tax_id FROM companies WHERE id=?',(co,))
    if not company['tax_id'] or nif(company['tax_id'])!=s['buyer_nif']:raise HTTPException(422,'El NIF destinatario no coincide con la empresa seleccionada')

def duplicate(c,co,s):
    return c.execute('SELECT id,sha256 FROM facturae_inbox WHERE company_id=? AND seller_nif=? AND series=? AND number=?',(co,s['seller_nif'],s['series'],s['number'])).fetchone()

async def preview(co:int,r:Request):
    with db() as c:access(c,r,co,True)
    raw=await raw_body(r);s=describe(raw)
    with db() as c:
        access(c,r,co,True);recipient(c,co,s);old=duplicate(c,co,s)
    return {**s,'duplicate':'exact' if old and old['sha256']==s['sha256'] else 'conflict' if old else None}

async def receive(co:int,r:Request):
    with db() as c:access(c,r,co,True)
    raw=await raw_body(r);s=describe(raw)
    if r.headers.get('X-ERP-XML-SHA256')!=s['sha256']:raise HTTPException(409,'Confirma la vista previa del mismo fichero')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);recipient(c,co,s);old=duplicate(c,co,s)
        if old:
            if old['sha256']==s['sha256']:return {'id':old['id'],'replayed':True}
            raise HTTPException(409,'Mismo proveedor, serie y número con distinto contenido')
        i=c.execute("""INSERT INTO facturae_inbox(company_id,seller_nif,buyer_nif,series,number,issued,received,received_by,sha256,xml,summary) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(co,s['seller_nif'],s['buyer_nif'],s['series'],s['number'],s['issued'],datetime.now(timezone.utc).isoformat(),u['id'],s['sha256'],raw,json.dumps(s,ensure_ascii=False))).lastrowid
        audit(c,u,co,'facturae.inbox.receive',i);return {'id':i,'replayed':False}

def listing(co:int,r:Request):
    with db() as c:
        access(c,r,co)
        return rows(c,'SELECT id,seller_nif,series,number,issued,received,sha256 FROM facturae_inbox WHERE company_id=? ORDER BY id DESC LIMIT 200',(co,))

def detail(co:int,i:int,r:Request):
    with db() as c:
        access(c,r,co);x=one(c,'SELECT * FROM facturae_inbox WHERE company_id=? AND id=?',(co,i))
        if hash_bytes(x['xml'])!=x['sha256']:raise HTTPException(409,'XML archivado alterado')
        return {'id':i,'received':x['received'],**json.loads(x['summary'])}

def download(co:int,i:int,r:Request):
    with db() as c:
        access(c,r,co);x=one(c,'SELECT xml,sha256 FROM facturae_inbox WHERE company_id=? AND id=?',(co,i))
        if hash_bytes(x['xml'])!=x['sha256']:raise HTTPException(409,'XML archivado alterado')
        return Response(x['xml'],media_type='application/octet-stream',headers={'Content-Disposition':f'attachment; filename="ERP360-RECIBIDA-{i}.xml"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
