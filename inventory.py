"""Structured catalogue and controlled physical stock counts."""
from fastapi import Request, HTTPException
import sqlite3

def register_inventory(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value','scaled')})
    from logistics import get_warehouse,get_product,balance,batch,entry
    globals().update(get_warehouse=get_warehouse,get_product=get_product,balance=balance,batch=batch,entry=entry)
    previous=g['migrate']
    def migrate(c):
        previous(c)
        for sql in SCHEMA:c.execute(sql)
        c.execute('PRAGMA user_version=8')
    g['migrate']=migrate
    for method,path,fn in [
        ('GET','catalogue',catalogue),('POST','families',create_family),('PUT','products/{i}/classification',classify),
        ('GET','inventories',inventories),('POST','inventories',create_inventory),
        ('GET','inventories/{i}',inventory_detail),('POST','inventories/{i}/close',close_inventory),
        ('POST','inventories/{i}/cancel',cancel_inventory)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

SCHEMA=[
"""CREATE TABLE IF NOT EXISTS product_families(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),parent_id INTEGER REFERENCES product_families(id),code TEXT NOT NULL,name TEXT NOT NULL,UNIQUE(company_id,code))""",
"""CREATE TABLE IF NOT EXISTS product_classifications(product_id INTEGER PRIMARY KEY REFERENCES products(id),company_id INTEGER NOT NULL REFERENCES companies(id),family_id INTEGER REFERENCES product_families(id),brand TEXT NOT NULL DEFAULT '',manufacturer TEXT NOT NULL DEFAULT '',pack_qty INTEGER NOT NULL DEFAULT 1000 CHECK(pack_qty>0))""",
"""CREATE TABLE IF NOT EXISTS inventories(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),reason TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'abierto' CHECK(status IN ('abierto','cerrado','cancelado')),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,closed TEXT,created_by INTEGER NOT NULL REFERENCES users(id),closed_by INTEGER REFERENCES users(id),batch_id INTEGER REFERENCES stock_batches(id))""",
"""CREATE TABLE IF NOT EXISTS inventory_lines(id INTEGER PRIMARY KEY,inventory_id INTEGER NOT NULL REFERENCES inventories(id),product_id INTEGER NOT NULL REFERENCES products(id),description TEXT NOT NULL,sku TEXT NOT NULL,expected_qty INTEGER NOT NULL CHECK(expected_qty>=0),revision INTEGER NOT NULL,counted_qty INTEGER CHECK(counted_qty>=0),UNIQUE(inventory_id,product_id))""",
"""CREATE INDEX IF NOT EXISTS inventories_company ON inventories(company_id,id)"""
]

def catalogue(co:int,r:Request,include_classifications:bool=True):
    with db() as c:
        permit(c,auth(c,r),co,'articulos')
        return {'families':rows(c,"""SELECT f.*,p.name AS parent_name FROM product_families f LEFT JOIN product_families p ON p.id=f.parent_id AND p.company_id=f.company_id WHERE f.company_id=? ORDER BY f.code""",(co,)),
        'classifications':rows(c,"""SELECT pc.*,f.name AS family_name,p.name AS parent_name FROM product_classifications pc LEFT JOIN product_families f ON f.id=pc.family_id AND f.company_id=pc.company_id LEFT JOIN product_families p ON p.id=f.parent_id AND p.company_id=pc.company_id WHERE pc.company_id=?""",(co,)) if include_classifications else []}

def create_family(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'articulos',True)
        parent=d.get('parent_id') or None
        if parent is not None:
            p=one(c,'SELECT * FROM product_families WHERE company_id=? AND id=?',(co,parent))
            if p['parent_id'] is not None:raise HTTPException(422,'Solo se permiten familias y subfamilias')
        try:i=c.execute('INSERT INTO product_families(company_id,parent_id,code,name) VALUES(?,?,?,?)',(co,parent,value(d,'code',40),value(d,'name'))).lastrowid
        except sqlite3.IntegrityError:raise HTTPException(409,'Código de familia duplicado')
        audit(c,u,co,'family.create',i);return {'id':i}

def classify(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'articulos',True)
        get_product(c,co,i,False);f=d.get('family_id') or None
        if f is not None:one(c,'SELECT id FROM product_families WHERE company_id=? AND id=?',(co,f))
        pack=scaled(d.get('pack_qty',1),1000,100000000)
        if pack<=0:raise HTTPException(422,'El embalaje debe contener una cantidad positiva')
        c.execute("""INSERT INTO product_classifications(product_id,company_id,family_id,brand,manufacturer,pack_qty) VALUES(?,?,?,?,?,?)
        ON CONFLICT(product_id) DO UPDATE SET family_id=excluded.family_id,brand=excluded.brand,manufacturer=excluded.manufacturer,pack_qty=excluded.pack_qty WHERE product_classifications.company_id=excluded.company_id""",(i,co,f,value(d,'brand',100,False),value(d,'manufacturer',150,False),pack))
        audit(c,u,co,'product.classify',i);return {'ok':True}

def revision(c,co,w,p):
    return c.execute('SELECT COALESCE(MAX(id),0) FROM stock_movements WHERE company_id=? AND warehouse_id=? AND product_id=?',(co,w,p)).fetchone()[0]

def inventories(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'almacen')
        return rows(c,"""SELECT i.*,w.name AS warehouse,COUNT(l.id) AS line_count,SUM(CASE WHEN l.counted_qty IS NOT NULL AND l.counted_qty!=l.expected_qty THEN 1 ELSE 0 END) AS differences FROM inventories i JOIN warehouses w ON w.id=i.warehouse_id AND w.company_id=i.company_id LEFT JOIN inventory_lines l ON l.inventory_id=i.id WHERE i.company_id=? GROUP BY i.id ORDER BY i.id DESC LIMIT 200""",(co,))

def create_inventory(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        w=get_warehouse(c,co,d.get('warehouse_id'))['id'];ids=d.get('product_ids')
        if not isinstance(ids,list) or not 1<=len(ids)<=100 or any(type(x) is not int or x<=0 for x in ids) or len(set(ids))!=len(ids):raise HTTPException(422,'Selecciona entre 1 y 100 artículos distintos')
        i=c.execute('INSERT INTO inventories(company_id,warehouse_id,reason,created_by) VALUES(?,?,?,?)',(co,w,value(d,'reason',300),u['id'])).lastrowid
        for pid in ids:
            p=get_product(c,co,pid,False)
            c.execute('INSERT INTO inventory_lines(inventory_id,product_id,description,sku,expected_qty,revision) VALUES(?,?,?,?,?,?)',(i,pid,p['name'],p['sku'],balance(c,co,w,pid),revision(c,co,w,pid)))
        audit(c,u,co,'inventory.create',i);return {'id':i}

def inventory_detail(co:int,i:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'almacen')
        o=one(c,'SELECT * FROM inventories WHERE company_id=? AND id=?',(co,i))
        return {**dict(o),'lines':rows(c,'SELECT * FROM inventory_lines WHERE inventory_id=? ORDER BY id',(i,))}

def close_inventory(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        o=one(c,'SELECT * FROM inventories WHERE company_id=? AND id=?',(co,i))
        if o['status']!='abierto':raise HTTPException(409,'Inventario no abierto')
        ls=d.get('lines')
        if not isinstance(ls,list) or not 1<=len(ls)<=100:raise HTTPException(422,'Indica todos los recuentos')
        amounts={}
        for x in ls:
            if not isinstance(x,dict) or type(x.get('line_id')) is not int or x['line_id'] in amounts:raise HTTPException(422,'Línea inválida o repetida')
            amounts[x['line_id']]=scaled(x.get('quantity'),1000,100000000)
        records={x['id']:x for x in c.execute('SELECT * FROM inventory_lines WHERE inventory_id=?',(i,))}
        if set(amounts)!=set(records):raise HTTPException(422,'Debes contar exactamente las líneas del inventario')
        w=o['warehouse_id']
        for lid,x in records.items():
            if revision(c,co,w,x['product_id'])!=x['revision'] or balance(c,co,w,x['product_id'])!=x['expected_qty']:raise HTTPException(409,'Se han registrado movimientos desde la apertura; cancela y realiza un nuevo recuento')
        b=None
        if any(amounts[lid]!=x['expected_qty'] for lid,x in records.items()):
            b=batch(c,co,u,'inventario',i,o['reason'])
        for lid,x in records.items():
            delta=amounts[lid]-x['expected_qty']
            if delta:entry(c,co,b,w,x['product_id'],delta)
            c.execute('UPDATE inventory_lines SET counted_qty=? WHERE inventory_id=? AND id=?',(amounts[lid],i,lid))
        c.execute("UPDATE inventories SET status='cerrado',closed=CURRENT_TIMESTAMP,closed_by=?,batch_id=? WHERE company_id=? AND id=?",(u['id'],b,co,i))
        audit(c,u,co,'inventory.close',i);return {'id':i,'batch_id':b}

def cancel_inventory(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        o=one(c,'SELECT * FROM inventories WHERE company_id=? AND id=?',(co,i))
        if o['status']!='abierto':raise HTTPException(409,'Inventario no abierto')
        c.execute("UPDATE inventories SET status='cancelado',closed=CURRENT_TIMESTAMP,closed_by=? WHERE company_id=? AND id=?",(u['id'],co,i))
        audit(c,u,co,'inventory.cancel',i);return {'ok':True}
