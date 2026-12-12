"""Invoice preparation only. No fiscal numbering or issuance."""
import json,re
from fiscal import group,warnings as fiscal_warnings
from datetime import date
from fastapi import Request,HTTPException

def register_billing(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS invoice_series(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,
          label TEXT NOT NULL,kind TEXT NOT NULL CHECK(kind IN ('ordinaria','rectificativa','simplificada')),
          year INTEGER NOT NULL CHECK(year BETWEEN 2000 AND 2199),first_number INTEGER NOT NULL CHECK(first_number>0),
          UNIQUE(company_id,code,year))""")
        c.execute("""CREATE TABLE IF NOT EXISTS invoice_preparations(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          source_id INTEGER NOT NULL REFERENCES documents(id),series_id INTEGER NOT NULL REFERENCES invoice_series(id),
          snapshot TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          created_by INTEGER NOT NULL REFERENCES users(id),UNIQUE(company_id,source_id))""")
        c.execute('PRAGMA user_version=21')
    g['migrate']=migrate
    for method,path,fn in [('GET','billing',overview),('POST','billing/series',create_series),('GET','billing/sources',sources),('POST','billing/preparations',prepare),('GET','billing/preparations/{i}',detail)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def overview(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');permit(c,auth(c,r),co,'facturacion')
        items=rows(c,"""SELECT p.id,p.source_id,p.created,p.series_id,p.revision,s.code,s.year,s.kind,p.snapshot FROM invoice_preparations p JOIN invoice_series s ON s.id=p.series_id AND s.company_id=p.company_id WHERE p.company_id=? ORDER BY p.id DESC LIMIT 200""",(co,))
        for x in items:
            d=json.loads(x.pop('snapshot'));x.update(customer=d['customer']['name'],total=d['totals'].get('payable',d['totals']['total']),region=d['issuer']['region'],warnings=d['warnings'])
        return {'series':rows(c,'SELECT * FROM invoice_series WHERE company_id=? ORDER BY year DESC,code',(co,)),'preparations':items,'fiscal_issuance':False}

def create_series(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True)
        code=value(d,'code',20).upper();label=value(d,'label',100);kind=value(d,'kind')
        y=d.get('year');first=d.get('first_number',1)
        if not re.fullmatch(r'[A-Z0-9][A-Z0-9_-]{0,19}',code) or kind not in ('ordinaria','rectificativa','simplificada') or type(y) is not int or not 2000<=y<=2199 or type(first) is not int or not 1<=first<=999999999:raise HTTPException(422,'Configuración de serie inválida')
        if c.execute('SELECT 1 FROM invoice_series WHERE company_id=? AND code=? AND year=?',(co,code,y)).fetchone():raise HTTPException(409,'Serie ya configurada')
        i=c.execute('INSERT INTO invoice_series(company_id,code,label,kind,year,first_number) VALUES(?,?,?,?,?,?)',(co,code,label,kind,y,first)).lastrowid
        audit(c,u,co,'billing.series',i);return {'id':i}

def sources(co:int,r:Request):
    with db() as c:
        u=auth(c,r);permit(c,u,co,'facturacion');permit(c,u,co,'ventas')
        return rows(c,"""SELECT d.id,d.date,d.contact_id,d.center_id,ct.name AS customer,COALESCE(SUM(l.base+l.tax_amount),0) total FROM documents d JOIN contacts ct ON ct.id=d.contact_id AND ct.company_id=d.company_id JOIN lines l ON l.document_id=d.id WHERE d.company_id=? AND d.kind='factura_borrador' AND NOT EXISTS(SELECT 1 FROM invoice_source_links p WHERE p.source_id=d.id) GROUP BY d.id ORDER BY d.id DESC LIMIT 200""",(co,))

def identity(x,issuer=False):
    keys=['name','tax_id','address','postcode','city','province','country']
    if issuer:keys+=['region','trade_name']
    return {k:x[k] for k in keys}

def prepare(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True);permit(c,u,co,'ventas')
        source=d.get('source_id');sid=d.get('series_id')
        if type(source) is not int or type(sid) is not int:raise HTTPException(422,'Selecciona documento y serie')
        doc=one(c,"SELECT * FROM documents WHERE company_id=? AND id=? AND kind='factura_borrador'",(co,source))
        series=one(c,"SELECT * FROM invoice_series WHERE company_id=? AND id=? AND kind IN ('ordinaria','simplificada')",(co,sid))
        if date.fromisoformat(doc['date']).year!=series['year']:raise HTTPException(422,'El documento y la serie deben corresponder al mismo ejercicio')
        old=c.execute('SELECT p.* FROM invoice_preparations p JOIN invoice_source_links l ON l.preparation_id=p.id WHERE p.company_id=? AND l.source_id=?',(co,source)).fetchone()
        if old:
            if old['series_id']!=sid or len(json.loads(old['snapshot']).get('source_ids',[source]))>1:raise HTTPException(409,'El documento ya tiene una preparación')
            return {'id':old['id'],'replayed':True}
        issuer=identity(one(c,'SELECT * FROM companies WHERE id=?',(co,)),True)
        customer=identity(one(c,"SELECT * FROM contacts WHERE company_id=? AND id=? AND kind='cliente'",(co,doc['contact_id'])))
        lines=rows(c,'SELECT description,quantity,price,tax,base,tax_amount FROM lines WHERE document_id=? ORDER BY id',(source,))
        if not lines:raise HTTPException(422,'Documento sin líneas')
        for line in lines:line.update(treatment='sujeta' if line['tax'] else 'pendiente',fiscal_reference='',surcharge_rate=0,surcharge_amount=0)
        taxes=group(lines)
        base=sum(x['base'] for x in lines);tax=sum(x['tax_amount'] for x in lines)
        warnings=[]
        for label,party in [('Emisor',issuer),('Cliente',customer)]:
            for k,caption in [('name','nombre'),('tax_id','NIF'),('address','domicilio'),('city','municipio')]:
                if not party[k].strip():warnings.append(label+': falta '+caption)
        warnings.extend(fiscal_warnings(lines))
        if series['kind']=='simplificada':warnings.append('Candidata a factura simplificada: verificar límites, actividad y requisitos antes de emitir.')
        snapshot={'source_id':source,'document_date':doc['date'],'prepared_date':date.today().isoformat(),
                  'issuer':issuer,'customer':customer,'series':{k:series[k] for k in ('code','kind','year')},
                  'lines':lines,'taxes':taxes,'totals':{'base':base,'tax':tax,'total':base+tax},'warnings':warnings,
                  'status':'borrador_no_fiscal','number':None}
        i=c.execute('INSERT INTO invoice_preparations(company_id,source_id,series_id,snapshot,created_by) VALUES(?,?,?,?,?)',(co,source,sid,json.dumps(snapshot,ensure_ascii=False),u['id'])).lastrowid
        c.execute('INSERT INTO invoice_source_links VALUES(?,?)',(source,i))
        audit(c,u,co,'billing.prepare',i);return {'id':i,'replayed':False}

def detail(co:int,i:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'facturacion')
        x=one(c,'SELECT * FROM invoice_preparations WHERE company_id=? AND id=?',(co,i))
        return {'id':i,'created':x['created'],'revision':x['revision'],**json.loads(x['snapshot'])}
