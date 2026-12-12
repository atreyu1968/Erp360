"""ERP360 logistics: transactional stock ledger and purchase orders (development)."""
from fastapi import Request, HTTPException
from decimal import Decimal
import sqlite3

def register_logistics(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value','scaled','roundint')})
    old=g['migrate']
    def migrate4(c):
        old(c)
        for sql in SCHEMA: c.execute(sql)
        c.execute('PRAGMA user_version=4')
    g['migrate']=migrate4
    for method,path,fn in [
        ('GET','warehouses',warehouses),('POST','warehouses',warehouse),
        ('GET','stock',stock),('GET','movements',movements),
        ('GET','stock-options',stock_options),('POST','stock-move',move),
        ('GET','purchase-options',purchase_options),('GET','purchases',purchases),
        ('POST','purchases',purchase),('GET','purchases/{i}',purchase_detail),
        ('POST','purchases/{i}/receive',receive),('POST','purchases/{i}/cancel',cancel),
        ('POST','documents/{i}/dispatch',dispatch)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

SCHEMA=[
"""CREATE TABLE IF NOT EXISTS warehouses(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,name TEXT NOT NULL,center_id INTEGER REFERENCES centers(id),UNIQUE(company_id,code))""",
"""CREATE TABLE IF NOT EXISTS purchase_orders(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),supplier_id INTEGER NOT NULL REFERENCES contacts(id),warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),status TEXT NOT NULL DEFAULT 'pendiente' CHECK(status IN ('pendiente','recibido','cancelado')),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,received TEXT)""",
"""CREATE TABLE IF NOT EXISTS purchase_lines(id INTEGER PRIMARY KEY,order_id INTEGER NOT NULL REFERENCES purchase_orders(id),product_id INTEGER NOT NULL REFERENCES products(id),description TEXT NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),price INTEGER NOT NULL CHECK(price>=0),tax INTEGER NOT NULL,base INTEGER NOT NULL,tax_amount INTEGER NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS stock_batches(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),kind TEXT NOT NULL,source_id INTEGER,reason TEXT NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(company_id,kind,source_id))""",
"""CREATE TABLE IF NOT EXISTS stock_movements(id INTEGER PRIMARY KEY,batch_id INTEGER NOT NULL REFERENCES stock_batches(id),company_id INTEGER NOT NULL REFERENCES companies(id),warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),product_id INTEGER NOT NULL REFERENCES products(id),quantity INTEGER NOT NULL CHECK(quantity!=0))""",
"""CREATE INDEX IF NOT EXISTS stock_lookup ON stock_movements(company_id,warehouse_id,product_id)""",
"""CREATE INDEX IF NOT EXISTS purchases_company ON purchase_orders(company_id,id)"""
]

def get_warehouse(c,co,i):
    return one(c,'SELECT * FROM warehouses WHERE company_id=? AND id=?',(co,i))

def get_product(c,co,i,active=True):
    return one(c,'SELECT * FROM products WHERE company_id=? AND id=?'+(' AND active=1' if active else ''),(co,i))

def qty(v):
    n=scaled(v,1000,100000000)
    if n<=0: raise HTTPException(422,'La cantidad debe ser positiva')
    return n

def balance(c,co,w,p):
    return c.execute('SELECT COALESCE(SUM(quantity),0) FROM stock_movements WHERE company_id=? AND warehouse_id=? AND product_id=?',(co,w,p)).fetchone()[0]

def batch(c,co,u,kind,source,reason):
    try:
        return c.execute('INSERT INTO stock_batches(company_id,kind,source_id,reason,user_id) VALUES(?,?,?,?,?)',(co,kind,source,reason,u['id'])).lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409,'Movimiento de origen ya registrado')

def entry(c,co,b,w,p,q):
    get_warehouse(c,co,w);get_product(c,co,p,False)
    if balance(c,co,w,p)+q<0: raise HTTPException(409,'Existencias insuficientes')
    c.execute('INSERT INTO stock_movements(batch_id,company_id,warehouse_id,product_id,quantity) VALUES(?,?,?,?,?)',(b,co,w,p,q))

def warehouses(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'almacen')
        return rows(c,'SELECT w.*,ce.name AS center_name FROM warehouses w LEFT JOIN centers ce ON ce.id=w.center_id AND ce.company_id=w.company_id WHERE w.company_id=? ORDER BY w.name',(co,))

def warehouse(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        center=d.get('center_id') or None
        if center is not None:one(c,'SELECT id FROM centers WHERE company_id=? AND id=? AND active=1',(co,center))
        try:i=c.execute('INSERT INTO warehouses(company_id,code,name,center_id) VALUES(?,?,?,?)',(co,value(d,'code',40),value(d,'name'),center)).lastrowid
        except sqlite3.IntegrityError:raise HTTPException(409,'Código de almacén duplicado')
        audit(c,u,co,'warehouse.create',i);return {'id':i}

def stock(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'almacen')
        return rows(c,'SELECT w.id AS warehouse_id,w.name AS warehouse,p.id AS product_id,p.sku,p.name AS product,SUM(m.quantity) AS quantity FROM stock_movements m JOIN warehouses w ON w.id=m.warehouse_id AND w.company_id=m.company_id JOIN products p ON p.id=m.product_id AND p.company_id=m.company_id WHERE m.company_id=? GROUP BY w.id,p.id ORDER BY w.name,p.name',(co,))

def movements(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'almacen')
        return rows(c,'SELECT m.id,b.kind,b.reason,b.source_id,b.created,w.name AS warehouse,p.name AS product,m.quantity FROM stock_movements m JOIN stock_batches b ON b.id=m.batch_id AND b.company_id=m.company_id JOIN warehouses w ON w.id=m.warehouse_id AND w.company_id=m.company_id JOIN products p ON p.id=m.product_id AND p.company_id=m.company_id WHERE m.company_id=? ORDER BY m.id DESC LIMIT 200',(co,))

def stock_options(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'almacen',True)
        return {'warehouses':rows(c,'SELECT id,name FROM warehouses WHERE company_id=? ORDER BY name',(co,)), 'products':rows(c,'SELECT id,name,sku FROM products WHERE company_id=? AND active=1 ORDER BY name',(co,)), 'centers':rows(c,'SELECT id,name FROM centers WHERE company_id=? AND active=1 ORDER BY name',(co,))}

def move(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        k=value(d,'kind');w=get_warehouse(c,co,d.get('warehouse_id'))['id'];p=get_product(c,co,d.get('product_id'),False)['id'];q=qty(d.get('quantity'));reason=value(d,'reason',300)
        if k not in ('entrada','salida','traspaso'):raise HTTPException(422,'Tipo de movimiento inválido')
        b=batch(c,co,u,k,None,reason)
        entry(c,co,b,w,p,q if k=='entrada' else -q)
        if k=='traspaso':
            target=get_warehouse(c,co,d.get('target_id'))['id']
            if target==w:raise HTTPException(422,'Selecciona un almacén diferente')
            entry(c,co,b,target,p,q)
        audit(c,u,co,'stock.move',b);return {'id':b}

def purchase_options(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'compras',True)
        return {'suppliers':rows(c,"SELECT id,name FROM contacts WHERE company_id=? AND kind='proveedor' AND active=1 ORDER BY name",(co,)), 'products':rows(c,'SELECT id,name,cost,tax FROM products WHERE company_id=? AND active=1 ORDER BY name',(co,)), 'warehouses':rows(c,'SELECT id,name FROM warehouses WHERE company_id=? ORDER BY name',(co,))}

def purchases(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'compras')
        return rows(c,'SELECT o.*,s.name AS supplier,w.name AS warehouse,COALESCE(SUM(l.base+l.tax_amount),0) AS total FROM purchase_orders o JOIN contacts s ON s.id=o.supplier_id AND s.company_id=o.company_id JOIN warehouses w ON w.id=o.warehouse_id AND w.company_id=o.company_id LEFT JOIN purchase_lines l ON l.order_id=o.id WHERE o.company_id=? GROUP BY o.id ORDER BY o.id DESC',(co,))

def purchase(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'compras',True)
        s=one(c,"SELECT id FROM contacts WHERE company_id=? AND id=? AND kind='proveedor' AND active=1",(co,d.get('supplier_id')))['id'];w=get_warehouse(c,co,d.get('warehouse_id'))['id']
        ls=d.get('lines')
        if not isinstance(ls,list) or not 1<=len(ls)<=100:raise HTTPException(422,'Añade entre 1 y 100 líneas')
        i=c.execute('INSERT INTO purchase_orders(company_id,supplier_id,warehouse_id) VALUES(?,?,?)',(co,s,w)).lastrowid
        for l in ls:
            if not isinstance(l,dict):raise HTTPException(422,'Línea inválida')
            p=get_product(c,co,l.get('product_id'));q=qty(l.get('quantity'));price=scaled(l.get('price',Decimal(p['cost'])/100));tax=scaled(l.get('tax',Decimal(p['tax'])/100),100,10000)
            base=roundint(Decimal(q)*price/1000);amount=roundint(Decimal(base)*tax/10000)
            c.execute('INSERT INTO purchase_lines(order_id,product_id,description,quantity,price,tax,base,tax_amount) VALUES(?,?,?,?,?,?,?,?)',(i,p['id'],p['name'],q,price,tax,base,amount))
        audit(c,u,co,'purchase.create',i);return {'id':i}

def purchase_detail(co:int,i:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'compras')
        o=one(c,'SELECT * FROM purchase_orders WHERE company_id=? AND id=?',(co,i))
        return {**dict(o),'lines':rows(c,'SELECT * FROM purchase_lines WHERE order_id=? ORDER BY id',(i,))}

def receive(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'compras',True);permit(c,u,co,'almacen',True)
        o=one(c,'SELECT * FROM purchase_orders WHERE company_id=? AND id=?',(co,i))
        if o['status']!='pendiente':raise HTTPException(409,'Pedido no pendiente')
        b=batch(c,co,u,'recepcion',i,'Recepción de pedido de compra')
        for l in c.execute('SELECT * FROM purchase_lines WHERE order_id=?',(i,)):
            entry(c,co,b,o['warehouse_id'],l['product_id'],l['quantity'])
        c.execute("UPDATE purchase_orders SET status='recibido',received=CURRENT_TIMESTAMP WHERE company_id=? AND id=?",(co,i))
        audit(c,u,co,'purchase.receive',i);return {'id':b}

def cancel(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'compras',True)
        o=one(c,'SELECT * FROM purchase_orders WHERE company_id=? AND id=?',(co,i))
        if o['status']!='pendiente':raise HTTPException(409,'Pedido no pendiente')
        c.execute("UPDATE purchase_orders SET status='cancelado' WHERE company_id=? AND id=?",(co,i))
        audit(c,u,co,'purchase.cancel',i);return {'ok':True}

def dispatch(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'ventas',True);permit(c,u,co,'almacen',True)
        doc=one(c,"SELECT * FROM documents WHERE company_id=? AND id=? AND kind='albaran'",(co,i));w=get_warehouse(c,co,d.get('warehouse_id'))
        if doc['center_id'] is not None and w['center_id']!=doc['center_id']:raise HTTPException(422,'El almacén debe pertenecer al centro del albarán')
        b=batch(c,co,u,'expedicion',i,'Salida por albarán de venta')
        for l in c.execute('SELECT * FROM lines WHERE document_id=?',(i,)):
            entry(c,co,b,w['id'],l['product_id'],-l['quantity'])
        audit(c,u,co,'sales.dispatch',i);return {'id':b}
