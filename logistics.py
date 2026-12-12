"""ERP360 logistics: transactional stock ledger and purchase orders (development)."""
from fastapi import Request, HTTPException
from decimal import Decimal
import sqlite3, json, secrets

def register_logistics(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value','scaled','roundint')})
    old=g['migrate']
    def migrate4(c):
        old(c)
        for sql in SCHEMA: c.execute(sql)
        cols={x['name'] for x in c.execute('PRAGMA table_info(purchase_lines)')}
        if 'received_qty' not in cols:
            c.execute('ALTER TABLE purchase_lines ADD COLUMN received_qty INTEGER NOT NULL DEFAULT 0 CHECK(received_qty>=0 AND received_qty<=quantity)')
            c.execute("UPDATE purchase_lines SET received_qty=quantity WHERE order_id IN (SELECT id FROM purchase_orders WHERE status='recibido')")
        cols={x['name'] for x in c.execute('PRAGMA table_info(purchase_lines)')}
        for name,typ in [('tariff_id','INTEGER REFERENCES supplier_tariffs(id)'),('supplier_ref',"TEXT NOT NULL DEFAULT ''"),('list_price','INTEGER'),('discount','INTEGER'),('lead_days','INTEGER')]:
            if name not in cols:c.execute('ALTER TABLE purchase_lines ADD COLUMN '+name+' '+typ)
        c.execute('PRAGMA user_version=7')
    g['migrate']=migrate4
    for method,path,fn in [
        ('GET','warehouses',warehouses),('POST','warehouses',warehouse),
        ('GET','stock',stock),('GET','movements',movements),
        ('GET','stock-options',stock_options),('POST','stock-move',move),
        ('GET','purchase-options',purchase_options),('GET','purchases',purchases),
        ('POST','purchases',purchase),('GET','purchases/{i}',purchase_detail),
        ('POST','purchases/{i}/receive',receive),('POST','purchases/{i}/receipts',partial_receive),('POST','purchases/{i}/cancel',cancel),
        ('POST','documents/{i}/dispatch',dispatch),('GET','returns',returns_list),('POST','returns',create_return),('GET','tariffs',tariffs),('GET','tariff-options',tariff_options),('POST','tariffs',create_tariff),('PUT','tariffs/{i}',update_tariff)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

SCHEMA=[
"""CREATE TABLE IF NOT EXISTS warehouses(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,name TEXT NOT NULL,center_id INTEGER REFERENCES centers(id),UNIQUE(company_id,code))""",
"""CREATE TABLE IF NOT EXISTS purchase_orders(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),supplier_id INTEGER NOT NULL REFERENCES contacts(id),warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),status TEXT NOT NULL DEFAULT 'pendiente' CHECK(status IN ('pendiente','recibido','cancelado')),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,received TEXT)""",
"""CREATE TABLE IF NOT EXISTS purchase_lines(id INTEGER PRIMARY KEY,order_id INTEGER NOT NULL REFERENCES purchase_orders(id),product_id INTEGER NOT NULL REFERENCES products(id),description TEXT NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),price INTEGER NOT NULL CHECK(price>=0),tax INTEGER NOT NULL,base INTEGER NOT NULL,tax_amount INTEGER NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS stock_batches(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),kind TEXT NOT NULL,source_id INTEGER,reason TEXT NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(company_id,kind,source_id))""",
"""CREATE TABLE IF NOT EXISTS stock_movements(id INTEGER PRIMARY KEY,batch_id INTEGER NOT NULL REFERENCES stock_batches(id),company_id INTEGER NOT NULL REFERENCES companies(id),warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),product_id INTEGER NOT NULL REFERENCES products(id),quantity INTEGER NOT NULL CHECK(quantity!=0))""",
"""CREATE INDEX IF NOT EXISTS stock_lookup ON stock_movements(company_id,warehouse_id,product_id)""",
"""CREATE INDEX IF NOT EXISTS purchases_company ON purchase_orders(company_id,id)""",
"""CREATE TABLE IF NOT EXISTS purchase_receipts(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),order_id INTEGER NOT NULL REFERENCES purchase_orders(id),request_key TEXT NOT NULL,payload TEXT NOT NULL,batch_id INTEGER REFERENCES stock_batches(id),reference TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(company_id,order_id,request_key))""",
"""CREATE TABLE IF NOT EXISTS receipt_lines(receipt_id INTEGER NOT NULL REFERENCES purchase_receipts(id),line_id INTEGER NOT NULL REFERENCES purchase_lines(id),quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(receipt_id,line_id))""",
"""CREATE TABLE IF NOT EXISTS stock_returns(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),original_movement_id INTEGER NOT NULL REFERENCES stock_movements(id),request_key TEXT NOT NULL,quantity INTEGER NOT NULL CHECK(quantity>0),reason TEXT NOT NULL,batch_id INTEGER REFERENCES stock_batches(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(company_id,request_key))""",
"""CREATE INDEX IF NOT EXISTS returns_origin ON stock_returns(company_id,original_movement_id)""",
"""CREATE TABLE IF NOT EXISTS supplier_tariffs(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),supplier_id INTEGER NOT NULL REFERENCES contacts(id),product_id INTEGER NOT NULL REFERENCES products(id),min_qty INTEGER NOT NULL CHECK(min_qty>0),list_price INTEGER NOT NULL CHECK(list_price>=0),discount INTEGER NOT NULL CHECK(discount BETWEEN 0 AND 10000),supplier_ref TEXT NOT NULL,lead_days INTEGER NOT NULL CHECK(lead_days>=0),active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),UNIQUE(company_id,supplier_id,product_id,min_qty))""",
"""CREATE INDEX IF NOT EXISTS tariffs_lookup ON supplier_tariffs(company_id,supplier_id,product_id,active,min_qty)"""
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

def entry(c,co,b,w,p,q,unit_cost=None,identified=False):
    from trace_policy import require_complete
    require_complete(c,co,p,abs(q),abs(q) if identified else 0)
    get_warehouse(c,co,w);get_product(c,co,p,False)
    if balance(c,co,w,p)+q<0: raise HTTPException(409,'Existencias insuficientes')
    if q<0:
        from traceability import reserved
        from reservations import reserved_sales
        if balance(c,co,w,p)+q<reserved(c,co,w,p)+reserved_sales(c,co,w,p):raise HTTPException(409,'La salida consumiría existencias reservadas para ventas o asignadas a lotes/series')
    return c.execute('INSERT INTO stock_movements(batch_id,company_id,warehouse_id,product_id,quantity,unit_cost) VALUES(?,?,?,?,?,?)',(b,co,w,p,q,unit_cost)).lastrowid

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
        c.execute('BEGIN')
        permit(c,auth(c,r),co,'almacen')
        result=rows(c,'SELECT w.id AS warehouse_id,w.name AS warehouse,p.id AS product_id,p.sku,p.name AS product,SUM(m.quantity) AS quantity FROM stock_movements m JOIN warehouses w ON w.id=m.warehouse_id AND w.company_id=m.company_id JOIN products p ON p.id=m.product_id AND p.company_id=m.company_id WHERE m.company_id=? GROUP BY w.id,p.id ORDER BY w.name,p.name',(co,))
        from reservations import reserved_map,reserved_sales
        from traceability import reserved
        committed=reserved_map(c,co)
        for x in result:
            x['reserved_qty']=committed.get((x['warehouse_id'],x['product_id']),0)
            x['traced_qty']=reserved(c,co,x['warehouse_id'],x['product_id'])
            x['available_qty']=x['quantity']-reserved_sales(c,co,x['warehouse_id'],x['product_id'])-x['traced_qty']
        return result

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
        cost=None
        if k=='entrada' and d.get('unit_cost') not in (None,''):
            permit(c,u,co,'compras',True);cost=scaled(d['unit_cost'])
        entry(c,co,b,w,p,q if k=='entrada' else -q,cost)
        if k=='traspaso':
            target=get_warehouse(c,co,d.get('target_id'))['id']
            if target==w:raise HTTPException(422,'Selecciona un almacén diferente')
            entry(c,co,b,target,p,q)
        audit(c,u,co,'stock.move',b);return {'id':b}

def purchase_options(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'compras',True)
        return {'suppliers':rows(c,"SELECT id,name FROM contacts WHERE company_id=? AND kind='proveedor' AND active=1 ORDER BY name",(co,)), 'products':rows(c,'SELECT id,name,sku,cost,tax FROM products WHERE company_id=? AND active=1 ORDER BY name',(co,)), 'warehouses':rows(c,'SELECT id,name FROM warehouses WHERE company_id=? ORDER BY name',(co,)), 'tariffs':rows(c,'SELECT * FROM supplier_tariffs WHERE company_id=? AND active=1',(co,))}

def purchases(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'compras')
        return rows(c,'SELECT o.*,s.name AS supplier,w.name AS warehouse,COALESCE(SUM(l.base+l.tax_amount),0) AS total,COALESCE(SUM(l.quantity),0) AS ordered_qty,COALESCE(SUM(l.received_qty),0) AS received_qty FROM purchase_orders o JOIN contacts s ON s.id=o.supplier_id AND s.company_id=o.company_id JOIN warehouses w ON w.id=o.warehouse_id AND w.company_id=o.company_id LEFT JOIN purchase_lines l ON l.order_id=o.id WHERE o.company_id=? GROUP BY o.id ORDER BY o.id DESC',(co,))

def purchase(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'compras',True)
        s=one(c,"SELECT id FROM contacts WHERE company_id=? AND id=? AND kind='proveedor' AND active=1",(co,d.get('supplier_id')))['id'];w=get_warehouse(c,co,d.get('warehouse_id'))['id']
        ls=d.get('lines')
        if not isinstance(ls,list) or not 1<=len(ls)<=100:raise HTTPException(422,'Añade entre 1 y 100 líneas')
        i=c.execute('INSERT INTO purchase_orders(company_id,supplier_id,warehouse_id) VALUES(?,?,?)',(co,s,w)).lastrowid
        for l in ls:
            if not isinstance(l,dict):raise HTTPException(422,'Línea inválida')
            p=get_product(c,co,l.get('product_id'));q=qty(l.get('quantity'))
            tariff=None
            if 'price' in l:price=scaled(l['price'])
            else:
                tariff=c.execute('SELECT * FROM supplier_tariffs WHERE company_id=? AND supplier_id=? AND product_id=? AND active=1 AND min_qty<=? ORDER BY min_qty DESC LIMIT 1',(co,s,p['id'],q)).fetchone()
                if tariff is None and c.execute('SELECT 1 FROM supplier_tariffs WHERE company_id=? AND supplier_id=? AND product_id=? AND active=1',(co,s,p['id'])).fetchone():raise HTTPException(422,'Cantidad inferior al mínimo de tarifa; ajusta la cantidad o indica un precio manual')
                price=net_price(tariff) if tariff else p['cost']
            tax=scaled(l.get('tax',Decimal(p['tax'])/100),100,10000)
            base=roundint(Decimal(q)*price/1000);amount=roundint(Decimal(base)*tax/10000)
            c.execute('INSERT INTO purchase_lines(order_id,product_id,description,quantity,price,tax,base,tax_amount,tariff_id,supplier_ref,list_price,discount,lead_days) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(i,p['id'],p['name'],q,price,tax,base,amount,tariff['id'] if tariff else None,tariff['supplier_ref'] if tariff else '',tariff['list_price'] if tariff else None,tariff['discount'] if tariff else None,tariff['lead_days'] if tariff else None))
        audit(c,u,co,'purchase.create',i);return {'id':i}

def purchase_detail(co:int,i:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'compras')
        o=one(c,'SELECT * FROM purchase_orders WHERE company_id=? AND id=?',(co,i))
        return {**dict(o),'lines':rows(c,'SELECT * FROM purchase_lines WHERE order_id=? ORDER BY id',(i,)),
                'receipts':rows(c,'SELECT id,reference,created,batch_id FROM purchase_receipts WHERE company_id=? AND order_id=? ORDER BY id',(co,i))}

def receive(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'compras',True);permit(c,u,co,'almacen',True)
        o=one(c,'SELECT * FROM purchase_orders WHERE company_id=? AND id=?',(co,i))
        if o['status']!='pendiente':raise HTTPException(409,'Pedido no pendiente')
        amounts={x['id']:x['quantity']-x['received_qty'] for x in c.execute('SELECT * FROM purchase_lines WHERE order_id=?',(i,)) if x['quantity']>x['received_qty']}
        return record_receipt(c,co,u,o,amounts,secrets.token_hex(24),'Recepción íntegra del pendiente')

def partial_receive(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'compras',True);permit(c,u,co,'almacen',True)
        o=one(c,'SELECT * FROM purchase_orders WHERE company_id=? AND id=?',(co,i))
        key=value(d,'request_key',100);ref=value(d,'reference',150,False);ls=d.get('lines')
        if not isinstance(ls,list) or not 1<=len(ls)<=100:raise HTTPException(422,'Indica entre 1 y 100 líneas')
        amounts={};allocations={}
        from trace_returns import parse_allocations
        for x in ls:
            if not isinstance(x,dict) or type(x.get('line_id')) is not int or x['line_id']<=0:raise HTTPException(422,'Línea inválida')
            if x['line_id'] in amounts:raise HTTPException(422,'Línea repetida')
            amounts[x['line_id']]=qty(x.get('quantity'))
            a=parse_allocations(x.get('allocations',[]))
            if sum(a.values())>amounts[x['line_id']]:raise HTTPException(422,'Identificación superior a la cantidad recibida')
            if a:allocations[x['line_id']]=a
        return record_receipt(c,co,u,o,amounts,key,ref,allocations)

def record_receipt(c,co,u,o,amounts,key,ref,allocations=None):
    allocations=allocations or {}
    i=o['id'];parts=[ref,sorted(amounts.items())]
    if allocations:parts.append(sorted((lid,sorted(a.items())) for lid,a in allocations.items()))
    payload=json.dumps(parts,ensure_ascii=False,separators=(',',':'))
    previous=c.execute('SELECT * FROM purchase_receipts WHERE company_id=? AND order_id=? AND request_key=?',(co,i,key)).fetchone()
    if previous:
        if previous['payload']!=payload:raise HTTPException(409,'La clave de recepción ya se usó con otros datos')
        return {'id':previous['batch_id'],'receipt_id':previous['id'],'replayed':True}
    if o['status']!='pendiente':raise HTTPException(409,'Pedido no pendiente')
    if not amounts:raise HTTPException(422,'No hay cantidades pendientes')
    lines={x['id']:x for x in c.execute('SELECT * FROM purchase_lines WHERE order_id=?',(i,))}
    for line_id,q in amounts.items():
        line=lines.get(line_id)
        if line is None:raise HTTPException(404,'Línea no encontrada en este pedido')
        if q<=0 or q>line['quantity']-line['received_qty']:raise HTTPException(409,'La recepción supera la cantidad pendiente')
    from trace_policy import require_complete
    for line_id,q in amounts.items():require_complete(c,co,lines[line_id]['product_id'],q,sum(allocations.get(line_id,{}).values()))
    receipt=c.execute('INSERT INTO purchase_receipts(company_id,order_id,request_key,payload,reference) VALUES(?,?,?,?,?)',(co,i,key,payload,ref)).lastrowid
    b=batch(c,co,u,'recepcion_parcial',receipt,'Recepción PC-'+str(i)+' '+ref)
    for line_id,q in amounts.items():
        mid=entry(c,co,b,o['warehouse_id'],lines[line_id]['product_id'],q,lines[line_id]['price'],identified=sum(allocations.get(line_id,{}).values())==q)
        if line_id in allocations:
            from trace_returns import receipt_allocations
            receipt_allocations(c,co,u,o['warehouse_id'],lines[line_id]['product_id'],receipt,line_id,mid,b,allocations[line_id])
        c.execute('UPDATE purchase_lines SET received_qty=received_qty+? WHERE id=? AND order_id=?',(q,line_id,i))
        c.execute('INSERT INTO receipt_lines(receipt_id,line_id,quantity) VALUES(?,?,?)',(receipt,line_id,q))
    c.execute('UPDATE purchase_receipts SET batch_id=? WHERE id=?',(b,receipt))
    if not c.execute('SELECT 1 FROM purchase_lines WHERE order_id=? AND received_qty<quantity',(i,)).fetchone():
        c.execute("UPDATE purchase_orders SET status='recibido',received=CURRENT_TIMESTAMP WHERE company_id=? AND id=?",(co,i))
    audit(c,u,co,'purchase.receive',f'{i}:{receipt}');return {'id':b,'receipt_id':receipt,'replayed':False}

def cancel(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'compras',True)
        o=one(c,'SELECT * FROM purchase_orders WHERE company_id=? AND id=?',(co,i))
        if o['status']!='pendiente':raise HTTPException(409,'Pedido no pendiente')
        if c.execute('SELECT 1 FROM purchase_lines WHERE order_id=? AND received_qty>0',(i,)).fetchone():raise HTTPException(409,'Pedido parcialmente recibido; no se puede cancelar sin regularizar la mercancía')
        c.execute("UPDATE purchase_orders SET status='cancelado' WHERE company_id=? AND id=?",(co,i))
        audit(c,u,co,'purchase.cancel',i);return {'ok':True}

def dispatch(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'ventas',True);permit(c,u,co,'almacen',True)
        doc=one(c,"SELECT * FROM documents WHERE company_id=? AND id=? AND kind='albaran'",(co,i));w=get_warehouse(c,co,d.get('warehouse_id'))
        if doc['center_id'] is not None and w['center_id']!=doc['center_id']:raise HTTPException(422,'El almacén debe pertenecer al centro del albarán')
        from reservations import consume
        mode=d.get('trace_mode','ordinary')
        if mode not in ('ordinary','fefo'):raise HTTPException(422,'Modo de expedición inválido')
        plan=None
        if mode=='fefo':
            from document_trace import make_plan,apply_plan
            plan=make_plan(c,co,doc,w)
            if not plan['ready']:raise HTTPException(409,'No hay mercancía elegible suficiente')
            if d.get('fingerprint')!=plan['fingerprint']:raise HTTPException(409,'La selección de mercancía ha cambiado; revisa el plan')
        consume(c,co,u,doc,w['id'],mode)
        b=batch(c,co,u,'expedicion',i,'Salida por albarán de venta')
        if plan:
            for line in plan['lines']:apply_plan(c,co,u,b,w['id'],line,entry)
        else:
            for l in c.execute('SELECT * FROM lines WHERE document_id=?',(i,)):
                entry(c,co,b,w['id'],l['product_id'],-l['quantity'])
        audit(c,u,co,'sales.dispatch',i);return {'id':b}

# Returns reverse physical quantities against an actual posted stock movement.
# They do not modify original orders, issue credit notes or create fiscal entries.
RETURN_KINDS={'recepcion':'compras','recepcion_parcial':'compras','expedicion':'ventas'}
RETURN_QUERY="""SELECT m.id,m.warehouse_id,m.product_id,m.quantity,b.kind,b.source_id,b.created,
w.name AS warehouse,p.name AS product,
COALESCE((SELECT SUM(rt.quantity) FROM stock_returns rt WHERE rt.company_id=m.company_id AND rt.original_movement_id=m.id),0) AS returned_qty
FROM stock_movements m JOIN stock_batches b ON b.id=m.batch_id AND b.company_id=m.company_id
JOIN warehouses w ON w.id=m.warehouse_id AND w.company_id=m.company_id
JOIN products p ON p.id=m.product_id AND p.company_id=m.company_id
WHERE m.company_id=? AND b.kind IN ('recepcion','recepcion_parcial','expedicion')"""

def returns_list(co:int,r:Request):
    with db() as c:
        u=auth(c,r);permit(c,u,co,'almacen')
        allowed=[]
        for k in ('compras','ventas'):
            try:permit(c,u,co,k);allowed.append(k)
            except HTTPException as e:
                if e.status_code!=403:raise
        origins=[x for x in rows(c,RETURN_QUERY+' ORDER BY m.id DESC LIMIT 200',(co,)) if RETURN_KINDS[x['kind']] in allowed]
        for x in origins:x['remaining_qty']=abs(x['quantity'])-x['returned_qty']
        history=rows(c,"""SELECT rt.id,rt.original_movement_id,rt.quantity,rt.reason,rt.created,b.kind,w.name AS warehouse,p.name AS product
        FROM stock_returns rt JOIN stock_movements m ON m.id=rt.original_movement_id AND m.company_id=rt.company_id
        JOIN stock_batches b ON b.id=m.batch_id AND b.company_id=m.company_id
        JOIN warehouses w ON w.id=m.warehouse_id AND w.company_id=m.company_id
        JOIN products p ON p.id=m.product_id AND p.company_id=m.company_id WHERE rt.company_id=? ORDER BY rt.id DESC LIMIT 200""",(co,))
        return {'origins':origins,'history':[x for x in history if RETURN_KINDS.get(x['kind']) in allowed]}

def create_return(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        mid=d.get('movement_id')
        if type(mid) is not int or mid<=0:raise HTTPException(422,'Movimiento de origen inválido')
        origin=one(c,RETURN_QUERY+' AND m.id=?',(co,mid));permit(c,u,co,RETURN_KINDS[origin['kind']],True)
        q=qty(d.get('quantity'));reason=value(d,'reason',300);key=value(d,'request_key',100)
        from trace_returns import origin_allocations
        if origin_allocations(c,co,mid):raise HTTPException(409,'Movimiento con lotes o series; utiliza la devolución trazada')
        prev=c.execute('SELECT * FROM stock_returns WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if prev:
            if (prev['original_movement_id'],prev['quantity'],prev['reason'])!=(mid,q,reason):raise HTTPException(409,'Clave de devolución utilizada con otros datos')
            return {'id':prev['id'],'batch_id':prev['batch_id'],'replayed':True}
        if q>abs(origin['quantity'])-origin['returned_qty']:raise HTTPException(409,'La devolución supera la cantidad disponible del movimiento original')
        i=c.execute('INSERT INTO stock_returns(company_id,original_movement_id,request_key,quantity,reason) VALUES(?,?,?,?,?)',(co,mid,key,q,reason)).lastrowid
        k='devolucion_proveedor' if origin['quantity']>0 else 'devolucion_cliente'
        b=batch(c,co,u,k,i,reason)
        entry(c,co,b,origin['warehouse_id'],origin['product_id'],-q if origin['quantity']>0 else q)
        c.execute('UPDATE stock_returns SET batch_id=? WHERE id=?',(b,i))
        audit(c,u,co,'stock.return',f'{mid}:{i}')
        return {'id':i,'batch_id':b,'replayed':False}

def net_price(t):
    return roundint(Decimal(t['list_price'])*(10000-t['discount'])/10000)

def tariffs(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'compras')
        result=rows(c,"""SELECT t.*,s.name AS supplier,p.name AS product,p.sku FROM supplier_tariffs t
        JOIN contacts s ON s.id=t.supplier_id AND s.company_id=t.company_id
        JOIN products p ON p.id=t.product_id AND p.company_id=t.company_id
        WHERE t.company_id=? ORDER BY p.name,s.name,t.min_qty""",(co,))
        return [{**x,'net_price':net_price(x)} for x in result]

def tariff_options(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'compras',True)
        return {'suppliers':rows(c,"SELECT id,name FROM contacts WHERE company_id=? AND kind='proveedor' AND active=1 ORDER BY name",(co,)),
                'products':rows(c,'SELECT id,name,sku FROM products WHERE company_id=? AND active=1 ORDER BY name',(co,))}

def tariff_fields(c,co,d):
    s=one(c,"SELECT id FROM contacts WHERE company_id=? AND id=? AND kind='proveedor' AND active=1",(co,d.get('supplier_id')))['id']
    p=get_product(c,co,d.get('product_id'))['id']
    active=d.get('active',1)
    if active not in (0,1,'0','1'):raise HTTPException(422,'Estado inválido')
    return (s,p,qty(d.get('min_qty')),scaled(d.get('list_price')),scaled(d.get('discount',0),100,10000),value(d,'supplier_ref',100,False),scaled(d.get('lead_days',0),1,3650),int(active))

def create_tariff(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'compras',True)
        fields=tariff_fields(c,co,d)
        try:i=c.execute('INSERT INTO supplier_tariffs(company_id,supplier_id,product_id,min_qty,list_price,discount,supplier_ref,lead_days,active) VALUES(?,?,?,?,?,?,?,?,?)',(co,*fields)).lastrowid
        except sqlite3.IntegrityError:raise HTTPException(409,'Ya existe una tarifa para este proveedor, artículo y tramo')
        audit(c,u,co,'tariff.create',i);return {'id':i}

def update_tariff(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'compras',True)
        old=one(c,'SELECT * FROM supplier_tariffs WHERE company_id=? AND id=?',(co,i))
        fields=tariff_fields(c,co,d)
        if fields[:3]!=(old['supplier_id'],old['product_id'],old['min_qty']):raise HTTPException(422,'El proveedor, artículo y tramo son inmutables; crea otra tarifa')
        c.execute('UPDATE supplier_tariffs SET list_price=?,discount=?,supplier_ref=?,lead_days=?,active=? WHERE company_id=? AND id=?',(*fields[3:],co,i))
        audit(c,u,co,'tariff.update',i);return {'ok':True}
