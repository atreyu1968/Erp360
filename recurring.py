"""Grouped and recurring preparations; no fiscal issuance or automatic sending."""
import calendar,json
from datetime import date
from fastapi import Request,HTTPException
from billing import identity
from fiscal import group,warnings as fiscal_warnings
from billing_edit import calculate

def register_recurring(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS invoice_source_links(
          source_id INTEGER PRIMARY KEY REFERENCES documents(id),
          preparation_id INTEGER NOT NULL REFERENCES invoice_preparations(id))""")
        c.execute('INSERT OR IGNORE INTO invoice_source_links(source_id,preparation_id) SELECT source_id,id FROM invoice_preparations')
        c.execute("""CREATE TABLE IF NOT EXISTS billing_contracts(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          contact_id INTEGER NOT NULL REFERENCES contacts(id),series_code TEXT NOT NULL,
          label TEXT NOT NULL,lines TEXT NOT NULL,frequency INTEGER NOT NULL CHECK(frequency IN (1,3,6,12)),
          anchor_day INTEGER NOT NULL CHECK(anchor_day BETWEEN 1 AND 31),next_date TEXT NOT NULL,
          active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)))""")
        c.execute("""CREATE TABLE IF NOT EXISTS billing_contract_runs(
          contract_id INTEGER NOT NULL REFERENCES billing_contracts(id),period TEXT NOT NULL,
          preparation_id INTEGER NOT NULL REFERENCES invoice_preparations(id),
          PRIMARY KEY(contract_id,period))""")
        c.execute('CREATE INDEX IF NOT EXISTS ix_contract_company ON billing_contracts(company_id,active,next_date)')
        c.execute('PRAGMA user_version=24')
    g['migrate']=migrate
    for method,path,fn in [('POST','billing/group',grouped),('GET','billing/contracts',contracts),('POST','billing/contracts',new_contract),('PUT','billing/contracts/{i}/status',contract_status),('POST','billing/contracts/{i}/generate',generate)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def iso(v):
    try:
        d=date.fromisoformat(v)
        if d.isoformat()!=v or not 2000<=d.year<=2199:raise ValueError()
        return d
    except (ValueError,TypeError):raise HTTPException(422,'Fecha inválida')

def next_period(d,months,day):
    k=d.year*12+d.month-1+months;y,m=divmod(k,12);m+=1
    return date(y,m,min(day,calendar.monthrange(y,m)[1])).isoformat()

def snapshot(c,co,contact,series,lines,doc_date,ids):
    issuer=identity(one(c,'SELECT * FROM companies WHERE id=?',(co,)),True)
    customer=identity(one(c,"SELECT * FROM contacts WHERE company_id=? AND id=? AND kind='cliente'",(co,contact)))
    warnings=[]
    for label,party in [('Emisor',issuer),('Cliente',customer)]:
        for k,caption in [('name','nombre'),('tax_id','NIF'),('address','domicilio'),('city','municipio')]:
            if not party[k].strip():warnings.append(label+': falta '+caption)
    warnings.extend(fiscal_warnings(lines))
    base=sum(l['base'] for l in lines);tax=sum(l['tax_amount'] for l in lines)
    return dict(source_id=ids[0],source_ids=ids,document_date=doc_date,prepared_date=date.today().isoformat(),
                issuer=issuer,customer=customer,series={k:series[k] for k in ('code','kind','year')},
                lines=lines,taxes=group(lines),totals=dict(base=base,tax=tax,total=base+tax),warnings=warnings,status='borrador_no_fiscal',number=None)

def save(c,co,u,s,series,ids):
    i=c.execute('INSERT INTO invoice_preparations(company_id,source_id,series_id,snapshot,created_by) VALUES(?,?,?,?,?)',(co,ids[0],series['id'],json.dumps(s,ensure_ascii=False),u['id'])).lastrowid
    c.executemany('INSERT INTO invoice_source_links(source_id,preparation_id) VALUES(?,?)',[(x,i) for x in ids])
    return i

def grouped(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True);permit(c,u,co,'ventas')
        ids=d.get('source_ids');sid=d.get('series_id')
        if not isinstance(ids,list) or not 2<=len(ids)<=30 or any(type(i) is not int or i<=0 for i in ids) or len(set(ids))!=len(ids) or type(sid) is not int:raise HTTPException(422,'Selecciona entre 2 y 30 documentos distintos y una serie')
        ids=sorted(ids);series=one(c,"SELECT * FROM invoice_series WHERE company_id=? AND id=? AND kind='ordinaria'",(co,sid))
        docs=[one(c,"SELECT * FROM documents WHERE company_id=? AND id=? AND kind='factura_borrador'",(co,i)) for i in ids]
        if len({x['contact_id'] for x in docs})!=1:raise HTTPException(422,'Agrupa únicamente documentos del mismo cliente')
        if len({x['center_id'] for x in docs})!=1:raise HTTPException(422,'Los documentos deben pertenecer al mismo centro')
        if any(iso(x['date']).year!=series['year'] for x in docs):raise HTTPException(422,'Los documentos deben corresponder al ejercicio de la serie')
        links=[c.execute('SELECT preparation_id FROM invoice_source_links WHERE source_id=?',(i,)).fetchone() for i in ids]
        if any(links):
            if all(links) and len({x[0] for x in links})==1:
                existing=one(c,'SELECT * FROM invoice_preparations WHERE company_id=? AND id=?',(co,links[0][0]))
                old=json.loads(existing['snapshot'])
                if old.get('source_ids')==ids and existing['series_id']==sid:return {'id':existing['id'],'replayed':True}
            raise HTTPException(409,'Algún documento ya está preparado')
        lines=[]
        for i in ids:
            ls=rows(c,'SELECT description,quantity,price,tax,base,tax_amount FROM lines WHERE document_id=? ORDER BY id',(i,))
            if not ls:raise HTTPException(422,'Documento sin líneas')
            for l in ls:l.update(source_id=i,treatment='sujeta' if l['tax'] else 'pendiente',fiscal_reference='',surcharge_rate=0,surcharge_amount=0)
            lines.extend(ls)
        if len(lines)>100:raise HTTPException(422,'Máximo 100 líneas agrupadas')
        s=snapshot(c,co,docs[0]['contact_id'],series,lines,max(x['date'] for x in docs),ids)
        i=save(c,co,u,s,series,ids);audit(c,u,co,'billing.group',i);return {'id':i,'replayed':False}

def contracts(co:int,r:Request):
    with db() as c:
        u=auth(c,r);permit(c,u,co,'facturacion')
        items=rows(c,"""SELECT b.id,b.label,b.series_code,b.frequency,b.next_date,b.active,b.contact_id,ct.name AS customer
        FROM billing_contracts b JOIN contacts ct ON ct.id=b.contact_id AND ct.company_id=b.company_id WHERE b.company_id=? ORDER BY b.active DESC,b.next_date,b.id LIMIT 200""",(co,))
        return {'contracts':items,'customers':rows(c,"SELECT id,name FROM contacts WHERE company_id=? AND kind='cliente' AND active=1 ORDER BY name",(co,)),'today':date.today().isoformat()}

def new_contract(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True);permit(c,u,co,'ventas')
        start=iso(d.get('start_date'));frequency=d.get('frequency');sid=d.get('series_id');contact=d.get('contact_id')
        if type(frequency) is not int or frequency not in (1,3,6,12) or type(sid) is not int or type(contact) is not int:raise HTTPException(422,'Contrato inválido')
        series=one(c,"SELECT * FROM invoice_series WHERE company_id=? AND id=? AND kind='ordinaria' AND year=?",(co,sid,start.year))
        one(c,"SELECT id FROM contacts WHERE company_id=? AND id=? AND kind='cliente' AND active=1",(co,contact))
        label=value(d,'label',150)
        raw=d.get('lines')
        if not isinstance(raw,list) or not 1<=len(raw)<=30:raise HTTPException(422,'Introduce entre 1 y 30 conceptos recurrentes')
        if any(not isinstance(l,dict) or l.get('withholding') or l.get('discount',0) not in (0,'0') or l.get('surcharge_rate',0) not in (0,'0') for l in raw):raise HTTPException(422,'Contrato inicial: conceptos sin retención, descuento ni recargo')
        region=one(c,'SELECT region FROM companies WHERE id=?',(co,))['region']
        calc=calculate({'lines':raw},region)
        i=c.execute('INSERT INTO billing_contracts(company_id,contact_id,series_code,label,lines,frequency,anchor_day,next_date) VALUES(?,?,?,?,?,?,?,?)',(co,contact,series['code'],label,json.dumps(calc['lines'],ensure_ascii=False),frequency,start.day,start.isoformat())).lastrowid
        audit(c,u,co,'billing.contract',i);return {'id':i}

def contract_status(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True)
        one(c,'SELECT id FROM billing_contracts WHERE company_id=? AND id=?',(co,i))
        if type(d.get('active')) is not bool:raise HTTPException(422,'Estado inválido')
        c.execute('UPDATE billing_contracts SET active=? WHERE company_id=? AND id=?',(int(d['active']),co,i));audit(c,u,co,'billing.contract.status',i);return {'ok':True}

def generate(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True);permit(c,u,co,'ventas')
        x=one(c,'SELECT * FROM billing_contracts WHERE company_id=? AND id=?',(co,i));period=iso(d.get('period'))
        prev=c.execute('SELECT preparation_id FROM billing_contract_runs WHERE contract_id=? AND period=?',(i,period.isoformat())).fetchone()
        if prev:return {'id':prev[0],'replayed':True}
        if not x['active'] or x['next_date']!=period.isoformat() or period>date.today():raise HTTPException(409,'Contrato inactivo, periodo futuro o calendario modificado')
        one(c,"SELECT id FROM contacts WHERE company_id=? AND id=? AND kind='cliente' AND active=1",(co,x['contact_id']))
        series=one(c,"SELECT * FROM invoice_series WHERE company_id=? AND code=? AND year=? AND kind='ordinaria'",(co,x['series_code'],period.year))
        lines=json.loads(x['lines'])
        source=c.execute("INSERT INTO documents(company_id,kind,contact_id,date,created_by) VALUES(?,'factura_borrador',?,?,?)",(co,x['contact_id'],period.isoformat(),u['id'])).lastrowid
        c.executemany('INSERT INTO lines(document_id,description,quantity,price,tax,base,tax_amount) VALUES(?,?,?,?,?,?,?)',[(source,l['description'],l['quantity'],l['price'],l['tax'],l['base'],l['tax_amount']) for l in lines])
        s=snapshot(c,co,x['contact_id'],series,lines,period.isoformat(),[source]);s.update(contract_id=i,contract_period=period.isoformat())
        j=save(c,co,u,s,series,[source]);c.execute('INSERT INTO billing_contract_runs VALUES(?,?,?)',(i,period.isoformat(),j))
        c.execute('UPDATE billing_contracts SET next_date=? WHERE company_id=? AND id=?',(next_period(period,x['frequency'],x['anchor_day']),co,i))
        audit(c,u,co,'billing.contract.generate',j);return {'id':j,'replayed':False}
