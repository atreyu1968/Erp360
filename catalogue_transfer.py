"""Validated CSV catalogue transfer and printable barcode data."""
import csv, io, re, hashlib, json
from decimal import Decimal
from fastapi import Request, HTTPException
from fastapi.responses import Response

FIELDS=('sku','name','price','tax','category','unit','barcode','cost','notes')
MAX_ROWS=2000

def register_transfer(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','audit','value','product_fields')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute('CREATE INDEX IF NOT EXISTS barcode_lookup ON products(company_id,barcode)')
        c.execute('PRAGMA user_version=13')
    g['migrate']=migrate
    for method,path,fn in [('GET','catalogue-export',export_csv),('POST','catalogue-import/preview',preview),('POST','catalogue-import/apply',apply),('GET','barcode-search',barcode_search)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def csv_text(d):
    raw=d.get('csv')
    if not isinstance(raw,str) or len(raw.encode('utf-8'))>2000000:raise HTTPException(422,'CSV no válido o superior a 2 MB')
    return raw.removeprefix('\ufeff')

def parse(raw):
    try:
        # Fixed semicolon format, with decimal point or decimal comma.
        reader=csv.DictReader(io.StringIO(raw,newline=''),delimiter=';',strict=True)
        if reader.fieldnames is None or tuple(reader.fieldnames)!=FIELDS:raise HTTPException(422,'Cabecera incorrecta. Utiliza la plantilla CSV.')
        result=[];seen=set()
        for row in reader:
            if len(result)>=MAX_ROWS:raise HTTPException(422,'Máximo 2000 artículos por importación')
            if None in row or any(v is None for v in row.values()):raise HTTPException(422,f'Fila {reader.line_num}: número de columnas incorrecto')
            for k in ('price','tax','cost'):
                row[k]=row[k].strip().replace(',','.')
            try:fields=product_fields(row)
            except HTTPException as e:raise HTTPException(422,f'Fila {reader.line_num}: {e.detail}')
            if fields[0] in seen:raise HTTPException(422,f'Fila {reader.line_num}: referencia repetida')
            seen.add(fields[0]);result.append(fields)
        if not result:raise HTTPException(422,'El CSV no contiene artículos')
        return result
    except csv.Error:raise HTTPException(422,'Formato CSV incorrecto')

def inspect(c,co,items):
    existing={x['sku']:x for x in rows(c,'SELECT * FROM products WHERE company_id=?',(co,))}
    plan=[]
    for f in items:
        old=existing.get(f[0])
        action='crear' if old is None else 'actualizar' if tuple(old[k] for k in FIELDS)!=f else 'sin_cambios'
        plan.append({'sku':f[0],'name':f[1],'action':action,'before':[old[k] for k in FIELDS] if old else None,'after':f})
    token=hashlib.sha256(json.dumps(plan,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    return plan,token

def preview(co:int,r:Request,d:dict):
    items=parse(csv_text(d))
    with db() as c:
        u=auth(c,r);permit(c,u,co,'articulos',True)
        plan,token=inspect(c,co,items)
        return {'token':token,'rows':[{k:x[k] for k in ('sku','name','action')} for x in plan],
                'summary':{k:sum(x['action']==k for x in plan) for k in ('crear','actualizar','sin_cambios')}}

def apply(co:int,r:Request,d:dict):
    items=parse(csv_text(d));token=value(d,'token',64);update=d.get('update_existing') is True
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'articulos',True)
        plan,current=inspect(c,co,items)
        if token!=current:raise HTTPException(409,'El catálogo o CSV cambió; realiza otra vista previa')
        created=updated=skipped=0
        for x in plan:
            f=x['after']
            if x['action']=='crear':
                c.execute('INSERT INTO products(company_id,sku,name,price,tax,category,unit,barcode,cost,notes) VALUES(?,?,?,?,?,?,?,?,?,?)',(co,*f));created+=1
            elif x['action']=='actualizar' and update:
                c.execute('UPDATE products SET name=?,price=?,tax=?,category=?,unit=?,barcode=?,cost=?,notes=? WHERE company_id=? AND sku=?',(*f[1:],co,f[0]));updated+=1
            else:skipped+=1
        audit(c,u,co,'catalogue.import',json.dumps({'created':created,'updated':updated,'skipped':skipped}))
        return {'created':created,'updated':updated,'skipped':skipped}

def safe_cell(v):
    # Prevent formula execution when opening exported text in spreadsheets.
    if isinstance(v,str) and (v.lstrip().startswith(('=','+','-','@')) or v.startswith(('\t','\r','\n'))):return "'"+v
    return v

def export_csv(co:int,r:Request):
    with db() as c:
        u=auth(c,r);permit(c,u,co,'articulos')
        items=rows(c,'SELECT * FROM products WHERE company_id=? ORDER BY sku',(co,))
        out=io.StringIO(newline='');w=csv.writer(out,delimiter=';',lineterminator='\r\n')
        w.writerow(FIELDS)
        for x in items:
            w.writerow([format(Decimal(x[k])/100,'.2f').replace('.',',') if k in ('price','tax','cost') else safe_cell(x[k]) for k in FIELDS])
        return Response('\ufeff'+out.getvalue(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="ERP360_articulos.csv"'})

def barcode_search(co:int,r:Request,code:str):
    code=code.strip()
    if not code or len(code)>100:raise HTTPException(422,'Código inválido')
    with db() as c:
        permit(c,auth(c,r),co,'articulos')
        return rows(c,'SELECT id,sku,name,barcode,price,tax FROM products WHERE company_id=? AND active=1 AND (barcode=? OR sku=?) ORDER BY sku LIMIT 100',(co,code,code))
