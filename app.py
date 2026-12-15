import os, sqlite3, secrets, hashlib, hmac, re, json, time
from pathlib import Path
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT=Path(__file__).parent
DB=Path(os.environ.get('ERP_DB', ROOT/'data'/'erp.sqlite3'))
app=FastAPI(title='ERP360 Business Suite',version='0.11.0-beta.3-lab.2',docs_url=None,redoc_url=None,openapi_url=None)
ROLES={'admin','ventas','compras','consulta'}
SCHEMA='''
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL, password TEXT NOT NULL, platform INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS companies(id INTEGER PRIMARY KEY,name TEXT NOT NULL,tax_id TEXT NOT NULL,region TEXT NOT NULL CHECK(region IN ('IGIC','IVA')));
CREATE TABLE IF NOT EXISTS memberships(user_id INTEGER REFERENCES users(id),company_id INTEGER REFERENCES companies(id),role TEXT NOT NULL,PRIMARY KEY(user_id,company_id));
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER REFERENCES users(id),expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),kind TEXT NOT NULL,name TEXT NOT NULL,tax_id TEXT NOT NULL,email TEXT NOT NULL,phone TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),sku TEXT NOT NULL,name TEXT NOT NULL,price INTEGER NOT NULL,tax INTEGER NOT NULL,UNIQUE(company_id,sku));
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),kind TEXT NOT NULL,contact_id INTEGER NOT NULL REFERENCES contacts(id),date TEXT NOT NULL,source_id INTEGER REFERENCES documents(id),created_by INTEGER REFERENCES users(id),status TEXT NOT NULL DEFAULT 'borrador',UNIQUE(company_id,source_id));
CREATE TABLE IF NOT EXISTS lines(id INTEGER PRIMARY KEY,document_id INTEGER NOT NULL REFERENCES documents(id),product_id INTEGER REFERENCES products(id),description TEXT NOT NULL,quantity INTEGER NOT NULL,price INTEGER NOT NULL,tax INTEGER NOT NULL,base INTEGER NOT NULL,tax_amount INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,company_id INTEGER,user_id INTEGER NOT NULL,action TEXT NOT NULL,detail TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
'''
@contextmanager
def db():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=10)
    try:
        c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA busy_timeout=10000')
        yield c;c.commit()
    except sqlite3.IntegrityError as e:
        c.rollback()
        if str(e)=='PAYROLL_APPROVAL_LOCK':raise HTTPException(409,'Nómina en revisión, aprobada o cerrada; modificación bloqueada') from e
        raise
    except sqlite3.OperationalError as e:
        c.rollback()
        code=getattr(e,'sqlite_errorcode',None)
        if isinstance(code,int) and (code & 255) in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED):
            raise HTTPException(503,'Base de datos temporalmente ocupada. Comprueba el resultado antes de repetir la operación.',headers={'Retry-After':'1'}) from e
        raise
    except: c.rollback();raise
    finally:c.close()
def init():
    with db() as c:
        c.execute('PRAGMA journal_mode=WAL');c.executescript(SCHEMA)
        c.execute('BEGIN IMMEDIATE')
        if c.execute('PRAGMA user_version').fetchone()[0]>112:raise RuntimeError('Base de datos de una versión posterior')
        migrate(c)
def password(p,salt=None):
    salt=salt or secrets.token_hex(16)
    return salt+':'+hashlib.scrypt(p.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1).hex()
def validate_password(p):
    if not isinstance(p,str) or not 12<=len(p)<=128: raise HTTPException(422,'La contraseña debe tener entre 12 y 128 caracteres.')
    return p
def value(d,k,maxlen=150,required=True):
    v=d.get(k,'');v=v.strip() if isinstance(v,str) else ''
    if len(v)>maxlen or (required and not v):raise HTTPException(422,'Campo inválido: '+k)
    return v
def email(d):
    e=value(d,'email',254).lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',e):raise HTTPException(422,'Correo no válido')
    return e
def scaled(v,scale=100,maxv=1000000000):
    try:
        a=Decimal(str(v));b=a*scale
        if not a.is_finite() or b!=b.to_integral_value() or b<0 or b>maxv:raise ValueError()
        return int(b)
    except (InvalidOperation,ValueError,TypeError):raise HTTPException(422,'Importe, cantidad o porcentaje inválido')
def roundint(v):return int(v.quantize(Decimal('1'),rounding=ROUND_HALF_UP))
def one(c,q,p=()):
    r=c.execute(q,p).fetchone()
    if not r:raise HTTPException(404,'Registro no encontrado')
    return r
def rows(c,q,p=()):return [dict(x) for x in c.execute(q,p)]
def audit(c,u,co,action,detail):c.execute('INSERT INTO audit(company_id,user_id,action,detail) VALUES(?,?,?,?)',(co,u['id'],action,str(detail)))
def auth(c,r):
    t=r.cookies.get('erp_session','');h=hashlib.sha256(t.encode()).hexdigest()
    u=c.execute('SELECT u.id,u.email,u.platform FROM users u JOIN sessions s ON s.user_id=u.id WHERE s.token=? AND s.expires>?',(h,int(time.time()))).fetchone()
    if not u:raise HTTPException(401,'Inicia sesión')
    return u
def role(c,u,co,allowed=None):
    m=c.execute('SELECT role FROM memberships WHERE user_id=? AND company_id=?',(u['id'],co)).fetchone()
    if not m or (allowed and m['role'] not in allowed):raise HTTPException(403,'Acceso no autorizado a esta empresa u operación')
    return m['role']
MODULES=('clientes','proveedores','articulos','ventas','centros','empresa','compras','almacen','facturacion','contabilidad','tesoreria','rrhh','rrhh_privado','nominas','nominas_aprobacion','nominas_intercambio','gestion','gestion_aprobacion','analitica','analitica_aprobacion','crm')
def permissions(m):
    rr=m['role']
    if rr=='admin':return {k:'write' for k in MODULES}
    if m['permissions'] is not None:return {k:json.loads(m['permissions']).get(k,'none') for k in MODULES}
    d={k:'read' for k in MODULES};d['facturacion']='none';d['contabilidad']='none';d['tesoreria']='none';d['rrhh']='none';d['rrhh_privado']='none';d['nominas']='none';d['nominas_aprobacion']='none';d['nominas_intercambio']='none';d['gestion']='none';d['gestion_aprobacion']='none';d['analitica']='none';d['analitica_aprobacion']='none';d['crm']='none'
    for k in {'ventas':('clientes','ventas'),'compras':('proveedores','articulos','compras','almacen'),'consulta':()}[rr]:d[k]='write'
    return d
def permit(c,u,co,k,write=False):
    m=one_membership(c,u,co);a=permissions(m).get(k,'none')
    if a=='none' or (write and a!='write'):raise HTTPException(403,'Permiso de módulo insuficiente')
def one_membership(c,u,co):
    role(c,u,co);return one(c,'SELECT * FROM memberships WHERE user_id=? AND company_id=?',(u['id'],co))
def platform(u):
    if not u['platform']:raise HTTPException(403,'Solo administración de plataforma')
def session(c,response,uid):
    token=secrets.token_urlsafe(32);c.execute('INSERT INTO sessions VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),uid,int(time.time())+28800));response.set_cookie('erp_session',token,max_age=28800,httponly=True,samesite='strict',secure=os.getenv('ERP_SECURE_COOKIE')=='1')
@app.middleware('http')
async def protections(r,call_next):
    if r.method in ('POST','PUT','PATCH','DELETE') and r.headers.get('x-erp-request')!='1':
        res=Response('Solicitud no autorizada',403)
    else:
        res=await call_next(r)
    res.headers['X-Content-Type-Options']='nosniff';res.headers['X-Frame-Options']='DENY';res.headers['Cache-Control']='no-store';return res
@app.on_event('startup')
def startup():init()
@app.get('/')
def home():return FileResponse(ROOT/'static'/'index.html')
@app.get('/api/setup')
def setup_state():
    with db() as c:return {'needed':not bool(c.execute('SELECT 1 FROM users LIMIT 1').fetchone())}
@app.post('/api/setup')
def setup(d:dict,response:Response):
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM users LIMIT 1').fetchone():raise HTTPException(409,'Instalación ya configurada')
        uid=c.execute('INSERT INTO users(email,password,platform) VALUES(?,?,1)',(email(d),password(validate_password(d.get('password'))))).lastrowid
        company=d.get('company')
        if company is not None:
            if not isinstance(company,dict):raise HTTPException(422,'Empresa inicial inválida')
            reg=value(company,'region')
            if reg not in ('IVA','IGIC'):raise HTTPException(422,'Régimen no válido')
            co=c.execute('INSERT INTO companies(name,tax_id,region) VALUES(?,?,?)',(value(company,'name'),value(company,'tax_id',30),reg)).lastrowid
            c.execute('INSERT INTO memberships(user_id,company_id,role) VALUES(?,?,?)',(uid,co,'admin'))
            audit(c,{'id':uid},co,'company.create',co)
            center=company.get('center')
            if center is not None:
                if not isinstance(center,dict):raise HTTPException(422,'Centro inicial inválido')
                i=c.execute('INSERT INTO centers(company_id,code,name) VALUES(?,?,?)',(co,value(center,'code',40),value(center,'name'))).lastrowid
                audit(c,{'id':uid},co,'center.create',i)
        session(c,response,uid);return {'ok':True}
@app.post('/api/login')
def login(d:dict,response:Response):
    with db() as c:
        u=c.execute('SELECT * FROM users WHERE email=?',(email(d),)).fetchone();p=d.get('password','')
        if not isinstance(p,str) or len(p)>128:raise HTTPException(401,'Credenciales incorrectas')
        expected=u['password'] if u else password('invalid-password')
        if not hmac.compare_digest(password(p,expected.split(':')[0]),expected) or not u or c.execute('SELECT 1 FROM hr_portal_accounts WHERE actor_id=?',(u['id'],)).fetchone():raise HTTPException(401,'Credenciales incorrectas')
        session(c,response,u['id']);return {'ok':True}
@app.post('/api/logout')
def logout(r:Request,response:Response):
    with db() as c:c.execute('DELETE FROM sessions WHERE token=?',(hashlib.sha256(r.cookies.get('erp_session','').encode()).hexdigest(),))
    response.delete_cookie('erp_session');return {'ok':True}
@app.get('/api/me')
def me(r:Request):
    with db() as c:
        u=auth(c,r);return {**dict(u),'version':app.version,'companies':[{**x,'permissions':permissions(x)} for x in rows(c,'SELECT c.*,m.role,m.permissions FROM companies c JOIN memberships m ON c.id=m.company_id WHERE m.user_id=? ORDER BY c.name',(u['id'],))]}
@app.get('/api/companies')
def companies(r:Request):
    with db() as c:u=auth(c,r);platform(u);return rows(c,'SELECT * FROM companies ORDER BY name')
@app.post('/api/companies')
def create_company(r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);platform(u);reg=value(d,'region')
        if reg not in ('IVA','IGIC'):raise HTTPException(422,'Régimen no válido')
        e=email({'email':d.get('admin_email')});p=d.get('admin_password');existing=c.execute('SELECT id FROM users WHERE email=?',(e,)).fetchone()
        if existing and c.execute('SELECT 1 FROM hr_portal_accounts WHERE actor_id=?',(existing['id'],)).fetchone():raise HTTPException(409,'Identidad exclusiva del portal')
        uid=existing['id'] if existing else c.execute('INSERT INTO users(email,password) VALUES(?,?)',(e,password(validate_password(p)))).lastrowid
        co=c.execute('INSERT INTO companies(name,tax_id,region) VALUES(?,?,?)',(value(d,'name'),value(d,'tax_id',30),reg)).lastrowid
        c.execute('INSERT INTO memberships(user_id,company_id,role) VALUES(?,?,?)',(uid,co,'admin'));audit(c,u,co,'company.create',co);return {'id':co}
@app.get('/api/c/{co}/users')
def users(co:int,r:Request):
    with db() as c:u=auth(c,r);role(c,u,co,{'admin'});return [{**m,'permissions':permissions(m)} for m in rows(c,'SELECT u.id,u.email,m.role,m.permissions FROM users u JOIN memberships m ON m.user_id=u.id WHERE m.company_id=?',(co,))]
@app.post('/api/c/{co}/users')
def add_user(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);role(c,u,co,{'admin'});e=email(d);rr=value(d,'role')
        if rr not in ROLES:raise HTTPException(422,'Rol inválido')
        existing=c.execute('SELECT id FROM users WHERE email=?',(e,)).fetchone()
        if existing and c.execute('SELECT 1 FROM hr_portal_accounts WHERE actor_id=?',(existing['id'],)).fetchone():raise HTTPException(409,'Identidad exclusiva del portal')
        uid=existing['id'] if existing else c.execute('INSERT INTO users(email,password) VALUES(?,?)',(e,password(validate_password(d.get('password'))))).lastrowid
        if c.execute('SELECT 1 FROM memberships WHERE user_id=? AND company_id=?',(uid,co)).fetchone():raise HTTPException(409,'Usuario ya asignado')
        c.execute('INSERT INTO memberships(user_id,company_id,role) VALUES(?,?,?)',(uid,co,rr));audit(c,u,co,'user.add',uid);return {'id':uid}
@app.get('/api/c/{co}/contacts')
def contacts(co:int,r:Request):
    with db() as c:
        u=auth(c,r);per=permissions(one_membership(c,u,co));return [x for x in rows(c,'SELECT * FROM contacts WHERE company_id=? ORDER BY name',(co,)) if per['clientes' if x['kind']=='cliente' else 'proveedores']!='none']
@app.post('/api/c/{co}/contacts')
def contact(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);k=value(d,'kind');allowed={'cliente':{'admin','ventas'},'proveedor':{'admin','compras'}}
        if k not in allowed:raise HTTPException(422,'Tipo inválido')
        permit(c,u,co,'clientes' if k=='cliente' else 'proveedores',True);i=c.execute('INSERT INTO contacts(company_id,kind,name,tax_id,email,phone,address,postcode,city,province,country,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(co,k,*contact_fields(d))).lastrowid;audit(c,u,co,'contact.create',i);return {'id':i}
@app.get('/api/c/{co}/products')
def products(co:int,r:Request):
    with db() as c:u=auth(c,r);permit(c,u,co,'articulos');return rows(c,'SELECT p.*,COALESCE(t.mode,\'voluntaria\') AS trace_mode FROM products p LEFT JOIN product_trace_policy t ON t.product_id=p.id AND t.company_id=p.company_id WHERE p.company_id=? ORDER BY p.name',(co,))
@app.post('/api/c/{co}/products')
def product(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'articulos',True);sku=value(d,'sku',50)
        if c.execute('SELECT 1 FROM products WHERE company_id=? AND sku=?',(co,sku)).fetchone():raise HTTPException(409,'Referencia duplicada')
        i=c.execute('INSERT INTO products(company_id,sku,name,price,tax,category,unit,barcode,cost,notes) VALUES(?,?,?,?,?,?,?,?,?,?)',(co,*product_fields(d))).lastrowid;audit(c,u,co,'product.create',i);return {'id':i}
KINDS=['presupuesto','pedido','albaran','factura_borrador']
@app.get('/api/c/{co}/documents')
def documents(co:int,r:Request):
    with db() as c:u=auth(c,r);permit(c,u,co,'ventas');return rows(c,'''SELECT d.*,ct.name AS customer,ce.name AS center_name,COALESCE(SUM(l.base),0) AS base,COALESCE(SUM(l.tax_amount),0) AS tax,COALESCE(SUM(l.base+l.tax_amount),0) AS total FROM documents d JOIN contacts ct ON ct.id=d.contact_id LEFT JOIN centers ce ON ce.id=d.center_id AND ce.company_id=d.company_id LEFT JOIN lines l ON l.document_id=d.id WHERE d.company_id=? GROUP BY d.id ORDER BY d.id DESC''',(co,))
@app.get('/api/c/{co}/documents/{i}')
def document(co:int,i:int,r:Request):
    with db() as c:u=auth(c,r);permit(c,u,co,'ventas');d=one(c,'SELECT * FROM documents WHERE company_id=? AND id=?',(co,i));return {**dict(d),'lines':rows(c,'SELECT * FROM lines WHERE document_id=?',(i,))}
def document_plan(c,co,d):
    k=value(d,'kind')
    if k not in KINDS:raise HTTPException(422,'Tipo inválido')
    ct=one(c,"SELECT id FROM contacts WHERE id=? AND company_id=? AND kind='cliente' AND active=1",(d.get('contact_id'),co));ls=d.get('lines')
    if not isinstance(ls,list) or not 1<=len(ls)<=100:raise HTTPException(422,'Añade entre 1 y 100 líneas')
    center=d.get('center_id') or None
    if center is not None:one(c,'SELECT id FROM centers WHERE company_id=? AND id=? AND active=1',(co,center))
    lines=[]
    for l in ls:
        if not isinstance(l,dict):raise HTTPException(422,'Línea inválida')
        p=one(c,'SELECT * FROM products WHERE company_id=? AND id=? AND active=1',(co,l.get('product_id')));q=scaled(l.get('quantity'),1000,100000000)
        if not q:raise HTTPException(422,'Cantidad debe ser positiva')
        b=roundint(Decimal(q)*p['price']/1000);t=roundint(Decimal(b)*p['tax']/10000)
        lines.append(dict(product_id=p['id'],description=p['name'],quantity=q,price=p['price'],tax=p['tax'],base=b,tax_amount=t))
    return dict(kind=k,contact_id=ct['id'],center_id=center,lines=lines)

def insert_document(c,u,co,plan):
    from datetime import date
    i=c.execute('INSERT INTO documents(company_id,kind,contact_id,date,created_by,center_id) VALUES(?,?,?,?,?,?)',(co,plan['kind'],plan['contact_id'],date.today().isoformat(),u['id'],plan['center_id'])).lastrowid
    for l in plan['lines']:
        c.execute('INSERT INTO lines(document_id,product_id,description,quantity,price,tax,base,tax_amount) VALUES(?,?,?,?,?,?,?,?)',(i,*[l[k] for k in ('product_id','description','quantity','price','tax','base','tax_amount')]))
    audit(c,u,co,'document.create',i)
    return i

@app.post('/api/c/{co}/documents')
def create_document(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'ventas',True)
        return {'id':insert_document(c,u,co,document_plan(c,co,d))}
def convert_document(c,u,co,i):
    from datetime import date
    d=one(c,'SELECT * FROM documents WHERE company_id=? AND id=?',(co,i));pos=KINDS.index(d['kind'])
    if pos==len(KINDS)-1:raise HTTPException(422,'La factura es solo borrador; emisión fiscal no habilitada')
    if c.execute('SELECT 1 FROM documents WHERE company_id=? AND source_id=?',(co,i)).fetchone():raise HTTPException(409,'Documento ya convertido')
    j=c.execute('INSERT INTO documents(company_id,kind,contact_id,date,source_id,created_by,center_id) VALUES(?,?,?,?,?,?,?)',(co,KINDS[pos+1],d['contact_id'],date.today().isoformat(),i,u['id'],d['center_id'])).lastrowid
    c.execute('INSERT INTO lines(document_id,product_id,description,quantity,price,tax,base,tax_amount) SELECT ?,product_id,description,quantity,price,tax,base,tax_amount FROM lines WHERE document_id=?',(j,i))
    audit(c,u,co,'document.convert',f'{i}>{j}')
    return j

@app.post('/api/c/{co}/documents/{i}/convert')
def convert(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'ventas',True)
        return {'id':convert_document(c,u,co,i)}
@app.get('/api/c/{co}/audit')
def logs(co:int,r:Request):
    with db() as c:u=auth(c,r);role(c,u,co,{'admin'});return rows(c,'SELECT a.*,u.email FROM audit a JOIN users u ON a.user_id=u.id WHERE a.company_id=? ORDER BY a.id DESC LIMIT 200',(co,))
from extension import register
register(globals())
from logistics import register_logistics
register_logistics(globals())
from inventory import register_inventory
register_inventory(globals())
from traceability import register_trace
register_trace(globals())
from valuation import register_valuation
register_valuation(globals())
from planning import register_planning
register_planning(globals())
from procurement import register_procurement
register_procurement(globals())
from catalogue_transfer import register_transfer
register_transfer(globals())
from reservations import register_reservations
register_reservations(globals())
from document_trace import register_document_trace
register_document_trace(globals())
from trace_returns import register_trace_returns
register_trace_returns(globals())
from quality import register_quality
register_quality(globals())
from trace_policy import register_trace_policy
register_trace_policy(globals())
from paging import register_paging
register_paging(globals())
from billing import register_billing
register_billing(globals())
from billing_edit import register_billing_edit
register_billing_edit(globals())
from payment_plan import register_payment_plan
register_payment_plan(globals())
from billing_pdf import register_billing_pdf
register_billing_pdf(globals())
from recurring import register_recurring
register_recurring(globals())
from special_billing import register_special
register_special(globals())
from billing_lab import register_ledger
register_ledger(globals())
from verifactu_test import register_verifactu_test
register_verifactu_test(globals())
from verifactu_xml import register_vf_xml
register_vf_xml(globals())
from verifactu_qr import register_qr
register_qr(globals())
from certificate_vault import register_vault
register_vault(globals())
from verifactu_connection import register_connection
register_connection(globals())
from verifactu_queue import register_queue
register_queue(globals())
from billing_readiness import register_readiness
register_readiness(globals())
from fiscal_issuance_lab import register_issuance
register_issuance(globals())
from fiscal_lab_pdf import register_lab_pdf
register_lab_pdf(globals())
from fiscal_lab_export import register_export
register_export(globals())
from facturae_lab import register_facturae
register_facturae(globals())
from facturae_inbox import register_inbox
register_inbox(globals())
from facturae_sign_lab import register_signing
register_signing(globals())
from face_routes import register_face
register_face(globals())
from ubl_lab import register_ubl
register_ubl(globals())
from b2b_lab import register_b2b
register_b2b(globals())
from accounting_bridge import register_accounting_bridge
register_accounting_bridge(globals())
from billing_audit import register_billing_audit
register_billing_audit(globals())
from accounting_chart import register_chart
register_chart(globals())
from accounting_periods import register_periods
register_periods(globals())
from accounting_journal import register_journal
register_journal(globals())
from accounting_ledger import register_ledger
register_ledger(globals())
from accounting_documents import register_document_accounting
register_document_accounting(globals())
from accounting_tax_books import register_tax_books
register_tax_books(globals())
from accounting_assets import register_assets
register_assets(globals())
from accounting_adjustments import register_adjustments
register_adjustments(globals())
from accounting_trial_balance import register_trial_balance
register_trial_balance(globals())
from accounting_statements import register_financial_statements
register_financial_statements(globals())
from accounting_year_end import register_year_end
register_year_end(globals())
from accounting_reports import register_reports
register_reports(globals())
from accounting_audit import register_accounting_audit
register_accounting_audit(globals())
from treasury import register_treasury
register_treasury(globals())
from treasury_portfolio import register_portfolio
register_portfolio(globals())
from treasury_maturities import register_maturities
register_maturities(globals())
from treasury_receipts import register_receipts
register_receipts(globals())
from treasury_payments import register_payments
register_payments(globals())
from treasury_statements import register_statements
register_statements(globals())
from treasury_reconciliation import register_reconciliation
register_reconciliation(globals())
from treasury_sepa import register_batches
register_batches(globals())
from treasury_forecast import register_forecast
register_forecast(globals())
from treasury_dashboard import register_dashboard
register_dashboard(globals())
from treasury_beta import register_beta
register_beta(globals())
from hr import register_hr
register_hr(globals())
from hr_contracts import register_contracts
register_contracts(globals())
from hr_private import register_private
register_private(globals())
from hr_lifecycle import register_lifecycle
register_lifecycle(globals())
from hr_leave import register_leave
register_leave(globals())
from hr_schedules import register_schedules
register_schedules(globals())
from hr_attendance import register_attendance
register_attendance(globals())
from hr_portal import register_portal
register_portal(globals())
from hr_reports import register_hr_reports
register_hr_reports(globals())
from hr_beta import register_hr_beta
register_hr_beta(globals())
from hr_rectifications import register_rectifications
register_rectifications(globals())
from hr_qr import register_qr
register_qr(globals())
from hr_documents import register_documents
register_documents(globals())
from hr_security import register_security
register_security(globals())
from hr_periods import register_periods
register_periods(globals())
from payroll import register_payroll
register_payroll(globals())
from payroll_concepts import register_concepts
register_concepts(globals())
from payroll_agreements import register_agreements
register_agreements(globals())
from payroll_contributions import register_contributions
register_contributions(globals())
from payroll_withholding import register_withholding
register_withholding(globals())
from payroll_calculation import register_calculation
register_calculation(globals())
from payroll_adjustments import register_adjustments
register_adjustments(globals())
from payroll_incidents import register_incidents
register_incidents(globals())
from payroll_settlements import register_settlements
register_settlements(globals())
from payroll_pdf import register_payroll_pdf
register_payroll_pdf(globals())
from payroll_accounting import register_payroll_accounting
register_payroll_accounting(globals())
from payroll_approval import register_payroll_approval
register_payroll_approval(globals())
from payroll_remittances import register_remittances
register_remittances(globals())
from payroll_reports import register_payroll_reports
register_payroll_reports(globals())
from payroll_exchange import register_exchange
register_exchange(globals())
from payroll_beta import register_payroll_beta
register_payroll_beta(globals())
from management_budgets import register_budgets
register_budgets(globals())
from management_analytics import register_analytics
register_analytics(globals())
from management_allocations import register_rules
register_rules(globals())
from management_variances import register_variances
register_variances(globals())
from management_profitability import register_profitability
register_profitability(globals())
from management_customers import register_customers
register_customers(globals())
from management_projects import register_projects
register_projects(globals())
from management_forecasts import register_forecasts
register_forecasts(globals())
from management_dashboard import register_management_dashboard
register_management_dashboard(globals())
from management_kpis import register_kpis
register_kpis(globals())
from management_review import register_review
register_review(globals())
from crm_prospects import register_crm
register_crm(globals())
from crm_opportunities import register_opportunities
register_opportunities(globals())
from crm_pipeline import register_pipeline
register_pipeline(globals())
from crm_activities import register_activities
register_activities(globals())
from crm_teams import register_teams
register_teams(globals())
from crm_customer_portfolios import register_portfolios
register_portfolios(globals())
from crm_workspace import register_workspace
register_workspace(globals())
from crm_acl import register_acl
register_acl(globals())
from crm_activity_planning import register_planning
register_planning(globals())
from crm_campaigns import register_campaigns
register_campaigns(globals())
from crm_segments import register_segments
register_segments(globals())
from crm_communications import register_communications
register_communications(globals())
from crm_campaign_recipients import register_recipients
register_recipients(globals())
from crm_campaign_actions import register_campaign_actions
register_campaign_actions(globals())
from crm_campaign_costs import register_campaign_costs
register_campaign_costs(globals())
from crm_campaign_attribution import register_attribution
register_attribution(globals())
from crm_sales import register_crm_sales
register_crm_sales(globals())
from crm_quotes import register_crm_quotes
register_crm_quotes(globals())
from crm_profitability import register_crm_profitability
register_crm_profitability(globals())
from crm_forecast import register_forecast
register_forecast(globals())
from crm_forecast_snapshots import register_snapshots
register_snapshots(globals())
from crm_forecast_reports import register_forecast_reports
register_forecast_reports(globals())
from crm_dashboard import register_crm_dashboard
register_crm_dashboard(globals())
app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
