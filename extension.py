# Additional master data and access management for ERP360 0.3.
from fastapi import Request, HTTPException
def register(g):
    globals().update({k:v for k,v in g.items() if not k.startswith('__') and k!='register'})
    g.update(migrate=migrate,contact_fields=contact_fields,product_fields=product_fields)
    for method,path,fn in [
        ('GET','/api/c/{co}/profile',profile),('PUT','/api/c/{co}/profile',update_profile),
        ('GET','/api/c/{co}/centers',centers),('POST','/api/c/{co}/centers',create_center),('PUT','/api/c/{co}/centers/{i}',update_center),
        ('PUT','/api/c/{co}/contacts/{i}',update_contact),('PUT','/api/c/{co}/products/{i}',update_product),
        ('PUT','/api/c/{co}/users/{i}',update_member),('DELETE','/api/c/{co}/users/{i}',remove_member),
        ('GET','/api/c/{co}/sales-options',sales_options)]:
        app.add_api_route(path,fn,methods=[method])

def migrate(c):
    textcols=lambda names:{x:"TEXT NOT NULL DEFAULT ''" for x in names.split()}
    fields={'companies':textcols('trade_name address postcode city province country email phone website'),
    'contacts':{**textcols('address postcode city province country notes'),'active':'INTEGER NOT NULL DEFAULT 1'},
    'products':{**textcols('category unit barcode notes'),'cost':'INTEGER NOT NULL DEFAULT 0','active':'INTEGER NOT NULL DEFAULT 1'},
    'memberships':{'permissions':'TEXT'},'documents':{'center_id':'INTEGER REFERENCES centers(id)'}}
    c.execute('''CREATE TABLE IF NOT EXISTS centers(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,name TEXT NOT NULL,address TEXT NOT NULL DEFAULT '',postcode TEXT NOT NULL DEFAULT '',city TEXT NOT NULL DEFAULT '',province TEXT NOT NULL DEFAULT '',phone TEXT NOT NULL DEFAULT '',active INTEGER NOT NULL DEFAULT 1,UNIQUE(company_id,code))''')
    for table,cols in fields.items():
        existing={x['name'] for x in c.execute('PRAGMA table_info('+table+')')}
        for k,t in cols.items():
            if k not in existing:c.execute(f'ALTER TABLE {table} ADD COLUMN {k} {t}')
    c.execute('CREATE INDEX IF NOT EXISTS centers_company ON centers(company_id)')
    c.execute('PRAGMA user_version=3')
def optional(d,k,n=150):return value(d,k,n,False)
def flag(d):
    a=d.get('active',1)
    if a not in (0,1,'0','1'):raise HTTPException(422,'Estado inválido')
    return int(a)
def contact_fields(d):return (value(d,'name'),optional(d,'tax_id',30),optional(d,'email',254),optional(d,'phone',40),optional(d,'address',250),optional(d,'postcode',15),optional(d,'city'),optional(d,'province'),optional(d,'country',80),optional(d,'notes',2000))
def product_fields(d):return (value(d,'sku',50),value(d,'name'),scaled(d.get('price')),scaled(d.get('tax'),100,10000),optional(d,'category'),optional(d,'unit',40),optional(d,'barcode',60),scaled(d.get('cost') or 0),optional(d,'notes',2000))
def center_fields(d):return (value(d,'code',40),value(d,'name'),optional(d,'address',250),optional(d,'postcode',15),optional(d,'city'),optional(d,'province'),optional(d,'phone',40))
def profile(co:int,r:Request):
    with db() as c:u=auth(c,r);permit(c,u,co,'empresa');return dict(one(c,'SELECT * FROM companies WHERE id=?',(co,)))
def update_profile(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'empresa',True);c.execute('UPDATE companies SET name=?,trade_name=?,address=?,postcode=?,city=?,province=?,country=?,email=?,phone=?,website=? WHERE id=?',(value(d,'name'),optional(d,'trade_name'),optional(d,'address',250),optional(d,'postcode',15),optional(d,'city'),optional(d,'province'),optional(d,'country',80),optional(d,'email',254),optional(d,'phone',40),optional(d,'website',250),co));audit(c,u,co,'company.update',co);return {'ok':True}
def centers(co:int,r:Request):
    with db() as c:u=auth(c,r);permit(c,u,co,'centros');return rows(c,'SELECT * FROM centers WHERE company_id=? ORDER BY name',(co,))
def create_center(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'centros',True)
        try:i=c.execute('INSERT INTO centers(company_id,code,name,address,postcode,city,province,phone) VALUES(?,?,?,?,?,?,?,?)',(co,*center_fields(d))).lastrowid
        except sqlite3.IntegrityError:raise HTTPException(409,'Código de centro duplicado')
        audit(c,u,co,'center.create',i);return {'id':i}
def update_center(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'centros',True);one(c,'SELECT id FROM centers WHERE company_id=? AND id=?',(co,i))
        if not flag(d) and c.execute('SELECT 1 FROM hr_workers WHERE company_id=? AND center_id=? AND active=1',(co,i)).fetchone():raise HTTPException(409,'Reasigna o desactiva primero los trabajadores activos')
        try:c.execute('UPDATE centers SET code=?,name=?,address=?,postcode=?,city=?,province=?,phone=?,active=? WHERE company_id=? AND id=?',(*center_fields(d),flag(d),co,i))
        except sqlite3.IntegrityError:raise HTTPException(409,'Código de centro duplicado')
        audit(c,u,co,'center.update',i);return {'ok':True}
def update_contact(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);role(c,u,co);x=one(c,'SELECT kind FROM contacts WHERE company_id=? AND id=?',(co,i));permit(c,u,co,'clientes' if x['kind']=='cliente' else 'proveedores',True)
        c.execute('UPDATE contacts SET name=?,tax_id=?,email=?,phone=?,address=?,postcode=?,city=?,province=?,country=?,notes=?,active=? WHERE company_id=? AND id=?',(*contact_fields(d),flag(d),co,i));audit(c,u,co,'contact.update',i);return {'ok':True}
def update_product(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'articulos',True);one(c,'SELECT id FROM products WHERE company_id=? AND id=?',(co,i))
        try:c.execute('UPDATE products SET sku=?,name=?,price=?,tax=?,category=?,unit=?,barcode=?,cost=?,notes=?,active=? WHERE company_id=? AND id=?',(*product_fields(d),flag(d),co,i))
        except sqlite3.IntegrityError:raise HTTPException(409,'Referencia duplicada')
        audit(c,u,co,'product.update',i);return {'ok':True}
def update_member(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);role(c,u,co,{'admin'});old=one(c,'SELECT * FROM memberships WHERE company_id=? AND user_id=?',(co,i));rr=value(d,'role')
        if rr not in ROLES:raise HTTPException(422,'Rol inválido')
        if old['role']=='admin' and rr!='admin':ensure_admin(c,co,i)
        per=d.get('permissions')
        if per is not None and (not isinstance(per,dict) or set(per)!=set(MODULES) or any(v not in ('none','read','write') for v in per.values())):raise HTTPException(422,'Matriz de permisos inválida')
        c.execute('UPDATE memberships SET role=?,permissions=? WHERE company_id=? AND user_id=?',(rr,json.dumps(per) if per is not None and rr!='admin' else None,co,i));audit(c,u,co,'user.permissions',i);return {'ok':True}
def ensure_admin(c,co,i):
    if not c.execute("SELECT 1 FROM memberships WHERE company_id=? AND user_id!=? AND role='admin'",(co,i)).fetchone():raise HTTPException(409,'Debe quedar al menos un administrador')
def remove_member(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);role(c,u,co,{'admin'});old=one(c,'SELECT * FROM memberships WHERE company_id=? AND user_id=?',(co,i))
        if old['role']=='admin':ensure_admin(c,co,i)
        c.execute('DELETE FROM memberships WHERE company_id=? AND user_id=?',(co,i));audit(c,u,co,'user.remove',i);return {'ok':True}
def sales_options(co:int,r:Request):
    with db() as c:
        u=auth(c,r);permit(c,u,co,'ventas',True)
        return {'contacts':rows(c,"SELECT id,name FROM contacts WHERE company_id=? AND kind='cliente' AND active=1 ORDER BY name",(co,)), 'products':rows(c,'SELECT id,name,price,tax FROM products WHERE company_id=? AND active=1 ORDER BY name',(co,)), 'centers':rows(c,'SELECT id,name FROM centers WHERE company_id=? AND active=1 ORDER BY name',(co,))}
