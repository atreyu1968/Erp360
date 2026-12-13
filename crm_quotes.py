"""Atomic quotation creation using the existing sales catalogue calculation."""
import hashlib,json,re
from fastapi import Request,HTTPException
from crm_sales import allowed,eligible,write,amounts
from crm_opportunities import latest

FIELDS={'opportunity_revision','center_id','lines'}

def register_crm_quotes(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','document_plan','insert_document')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_quote_requests(
          company_id INTEGER NOT NULL,request_key TEXT NOT NULL,opportunity_id INTEGER NOT NULL,
          quotation_id INTEGER NOT NULL REFERENCES documents(id),payload_hash TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,request_key),UNIQUE(company_id,quotation_id),
          FOREIGN KEY(company_id,opportunity_id) REFERENCES crm_opportunities(company_id,id))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_quote_requests_no_{op.lower()} BEFORE {op} ON crm_quote_requests
              BEGIN SELECT RAISE(ABORT,'Historial de generación protegido'); END""")
        c.execute('PRAGMA user_version=111')
    g['migrate']=migrate
    root='/api/c/{co}/crm/opportunities/{i}/sales/quotation'
    app.add_api_route(root+'/options',options,methods=['GET'])
    app.add_api_route(root+'/preview',preview,methods=['POST'])
    app.add_api_route(root,create,methods=['POST'])

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()

def validate(d):
    if set(d)!=FIELDS or type(d['opportunity_revision']) is not int or d['opportunity_revision']<=0:
        raise HTTPException(422,'Ficha incompatible')
    if d['center_id'] is not None and (type(d['center_id']) is not int or d['center_id']<=0):
        raise HTTPException(422,'Centro inválido')
    if not isinstance(d['lines'],list) or not 1<=len(d['lines'])<=100:raise HTTPException(422,'Añade entre 1 y 100 líneas')
    for line in d['lines']:
        if not isinstance(line,dict) or set(line)!={'product_id','quantity'} or type(line['product_id']) is not int or line['product_id']<=0 or not isinstance(line['quantity'],str) or not re.fullmatch(r'[0-9]{1,6}(?:\.[0-9]{1,3})?',line['quantity']):
            raise HTTPException(422,'Línea incompatible')

def plan(c,co,h,d):
    validate(d)
    ct=eligible(c,co,h)
    if latest(c,co,h['id'])['revision']!=d['opportunity_revision']:raise HTTPException(409,'Oportunidad modificada')
    p=document_plan(c,co,dict(kind='presupuesto',contact_id=ct,center_id=d['center_id'],lines=d['lines']))
    totals={k:sum(l[k] for l in p['lines']) for k in ('base','tax_amount')}
    totals['total']=totals['base']+totals['tax_amount']
    return p,totals,digest({'company_id':co,'opportunity_id':h['id'],'revision':d['opportunity_revision'],'plan':p})

def options(co:int,i:int,r:Request,q:str='',offset:int=0):
    if len(q)>150 or not 0<=offset<=100000:raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');_,h=allowed(c,r,co,i,True);ct=eligible(c,co,h)
        args=[co,q.strip(),q.strip()]
        sql=' FROM products WHERE company_id=? AND active=1 AND (instr(lower(name),lower(?))>0 OR instr(lower(sku),lower(?))>0)'
        n=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0]
        return {'products':rows(c,'SELECT id,sku,name,price,tax'+sql+' ORDER BY name,id LIMIT 100 OFFSET ?',args+[offset]),
          'count':n,'offset':offset,'page_size':100,
          'centers':rows(c,'SELECT id,code,name FROM centers WHERE company_id=? AND active=1 ORDER BY name,id',(co,)),
          'customer':dict(one(c,'SELECT id,name FROM contacts WHERE company_id=? AND id=?',(co,ct))),
          'opportunity_revision':latest(c,co,i)['revision']}

def preview(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');_,h=allowed(c,r,co,i,True)
        p,t,token=plan(c,co,h,d)
        return {'plan':p,'totals':t,'fingerprint':token,'note':'Presupuesto no guardado. Precios e impuestos de catálogo, redondeo por línea. Se revalidan al confirmar.'}

def create(co:int,i:int,r:Request,d:dict):
    if set(d)!=FIELDS|{'fingerprint','request_key','reason'}:raise HTTPException(422,'Ficha incompatible')
    if not isinstance(d['request_key'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',d['request_key']):
        raise HTTPException(422,'Clave de operación inválida')
    if not isinstance(d['fingerprint'],str) or not re.fullmatch(r'[0-9a-f]{64}',d['fingerprint']):
        raise HTTPException(422,'Previsualización inválida')
    if not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:raise HTTPException(422,'Motivo obligatorio')
    x={k:d[k] for k in FIELDS};validate(x)
    payload=digest({'opportunity_id':i,'data':x,'fingerprint':d['fingerprint'],'reason':d['reason'].strip()})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u,h=allowed(c,r,co,i,True)
        old=c.execute('SELECT * FROM crm_quote_requests WHERE company_id=? AND request_key=?',(co,d['request_key'])).fetchone()
        if old:
            if old['payload_hash']!=payload:raise HTTPException(409,'Clave de operación ya utilizada')
            return {'id':old['quotation_id'],'repeated':True}
        p,t,token=plan(c,co,h,x)
        if token!=d['fingerprint']:raise HTTPException(409,'Catálogo o selección modificados; previsualiza de nuevo')
        j=insert_document(c,u,co,p)
        write(c,u,co,i,j,1,'linked',d['reason'])
        c.execute('INSERT INTO crm_quote_requests(company_id,request_key,opportunity_id,quotation_id,payload_hash,actor) VALUES(?,?,?,?,?,?)',
          (co,d['request_key'],i,j,payload,u['id']))
        return {'id':j,'repeated':False,'totals':t}
