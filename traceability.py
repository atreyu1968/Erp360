"""Traceable stock: lot/serial allocation to existing physical stock.

Opt-in tracking. Ordinary movements cannot consume reserved traced stock.
Dedicated trace movements preserve both ledgers in one transaction.
"""
from fastapi import Request, HTTPException
from datetime import date
import sqlite3

SCHEMA=[
"""CREATE TABLE IF NOT EXISTS trace_units(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),product_id INTEGER NOT NULL REFERENCES products(id),kind TEXT NOT NULL CHECK(kind IN ('lote','serie')),code TEXT NOT NULL,manufactured TEXT,expires TEXT,UNIQUE(company_id,product_id,kind,code))""",
"""CREATE TABLE IF NOT EXISTS trace_events(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),trace_id INTEGER NOT NULL REFERENCES trace_units(id),warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),quantity INTEGER NOT NULL CHECK(quantity!=0),kind TEXT NOT NULL,reason TEXT NOT NULL,batch_id INTEGER REFERENCES stock_batches(id),user_id INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
"""CREATE INDEX IF NOT EXISTS trace_balances ON trace_events(company_id,warehouse_id,trace_id)""",
"""CREATE TABLE IF NOT EXISTS trace_requests(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),request_key TEXT NOT NULL,payload TEXT NOT NULL,batch_id INTEGER REFERENCES stock_batches(id),UNIQUE(company_id,request_key))"""
]

def register_trace(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value','scaled')})
    from logistics import get_warehouse,get_product,balance,batch,entry
    globals().update(get_warehouse=get_warehouse,get_product=get_product,balance=balance,batch=batch,entry=entry)
    previous=g['migrate']
    def migrate(c):
        previous(c)
        for sql in SCHEMA:c.execute(sql)
        c.execute('PRAGMA user_version=9')
    g['migrate']=migrate
    for method,path,fn in [('GET','trace',trace_list),('POST','trace',create_trace),('POST','trace/{i}/move',trace_move),('GET','trace/{i}',trace_detail)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def iso(d,k):
    v=value(d,k,10,False)
    if not v:return None
    try:
        if date.fromisoformat(v).isoformat()!=v:raise ValueError()
    except ValueError:raise HTTPException(422,'Fecha inválida: '+k)
    return v

def reserved(c,co,w,p):
    return c.execute("""SELECT COALESCE(SUM(e.quantity),0) FROM trace_events e JOIN trace_units t ON t.id=e.trace_id AND t.company_id=e.company_id WHERE e.company_id=? AND e.warehouse_id=? AND t.product_id=?""",(co,w,p)).fetchone()[0]

def trace_qty(c,co,w,i):
    return c.execute('SELECT COALESCE(SUM(quantity),0) FROM trace_events WHERE company_id=? AND warehouse_id=? AND trace_id=?',(co,w,i)).fetchone()[0]

def log_event(c,co,u,i,w,q,k,reason,b=None):
    c.execute('INSERT INTO trace_events(company_id,trace_id,warehouse_id,quantity,kind,reason,batch_id,user_id) VALUES(?,?,?,?,?,?,?,?)',(co,i,w,q,k,reason,b,u['id']))

def trace_list(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'almacen')
        units=rows(c,"""SELECT t.*,p.name AS product,p.sku FROM trace_units t JOIN products p ON p.id=t.product_id AND p.company_id=t.company_id WHERE t.company_id=? ORDER BY t.id DESC""",(co,))
        balances=rows(c,"""SELECT e.trace_id,e.warehouse_id,w.name AS warehouse,SUM(e.quantity) AS quantity FROM trace_events e JOIN warehouses w ON w.id=e.warehouse_id AND w.company_id=e.company_id WHERE e.company_id=? GROUP BY e.trace_id,e.warehouse_id HAVING SUM(e.quantity)>0""",(co,))
        return {'units':units,'balances':balances}

def trace_detail(co:int,i:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'almacen')
        t=one(c,'SELECT * FROM trace_units WHERE company_id=? AND id=?',(co,i))
        return {**dict(t),'events':rows(c,"""SELECT e.*,w.name AS warehouse FROM trace_events e JOIN warehouses w ON w.id=e.warehouse_id AND w.company_id=e.company_id WHERE e.company_id=? AND e.trace_id=? ORDER BY e.id""",(co,i))}

def create_trace(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        p=get_product(c,co,d.get('product_id'),False)['id'];k=value(d,'kind')
        if k not in ('lote','serie'):raise HTTPException(422,'Tipo inválido')
        from trace_policy import require_kind
        require_kind(c,co,p,k)
        code=value(d,'code',100);m=iso(d,'manufactured');e=iso(d,'expires')
        if m and e and e<m:raise HTTPException(422,'Caducidad anterior a fabricación')
        try:i=c.execute('INSERT INTO trace_units(company_id,product_id,kind,code,manufactured,expires) VALUES(?,?,?,?,?,?)',(co,p,k,code,m,e)).lastrowid
        except sqlite3.IntegrityError:raise HTTPException(409,'Lote o serie duplicado para el artículo')
        audit(c,u,co,'trace.create',i);return {'id':i}

def trace_move(co:int,i:int,r:Request,d:dict):
    import json
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        t=one(c,'SELECT * FROM trace_units WHERE company_id=? AND id=?',(co,i))
        w=get_warehouse(c,co,d.get('warehouse_id'))['id'];p=t['product_id'];k=value(d,'kind')
        if k not in ('asignar','desasignar','traspaso','salida'):raise HTTPException(422,'Tipo de operación inválido')
        q=scaled(d.get('quantity'),1000,100000000)
        if q<=0 or (t['kind']=='serie' and q!=1000):raise HTTPException(422,'Cantidad inválida; una serie representa una unidad')
        reason=value(d,'reason',300);key=value(d,'request_key',100)
        target=get_warehouse(c,co,d.get('target_id'))['id'] if k=='traspaso' else None
        if target==w:raise HTTPException(422,'Selecciona otro almacén')
        payload=json.dumps([i,w,k,q,reason,target],ensure_ascii=False)
        prev=c.execute('SELECT * FROM trace_requests WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if prev:
            if prev['payload']!=payload:raise HTTPException(409,'Clave reutilizada con datos distintos')
            return {'id':prev['id'],'batch_id':prev['batch_id'],'replayed':True}
        from trace_policy import mode,require_kind
        require_kind(c,co,p,t['kind'])
        if k=='desasignar' and mode(c,co,p)!='voluntaria':raise HTTPException(409,'No se permite desidentificar mercancía de trazabilidad obligatoria')
        if k in ('desasignar','salida'):
            from quality import unavailable
            if unavailable(c,co,i):raise HTTPException(409,'Identificador bloqueado o caducado; utiliza devolución a proveedor o traspaso trazado')
        if k=='asignar':
            from reservations import reserved_sales
            if balance(c,co,w,p)-reserved(c,co,w,p)-reserved_sales(c,co,w,p)<q:raise HTTPException(409,'Existencias sin asignar insuficientes')
            if t['kind']=='serie' and c.execute('SELECT COALESCE(SUM(quantity),0) FROM trace_events WHERE company_id=? AND trace_id=?',(co,i)).fetchone()[0]!=0:raise HTTPException(409,'Serie ya presente en otro almacén')
        else:
            from reservations import reserved_trace
            if trace_qty(c,co,w,i)-reserved_trace(c,co,w,i)<q:raise HTTPException(409,'Cantidad trazada libre insuficiente')
        req=c.execute('INSERT INTO trace_requests(company_id,request_key,payload) VALUES(?,?,?)',(co,key,payload)).lastrowid
        b=None
        if k=='asignar':
            log_event(c,co,u,i,w,q,k,reason)
        else:
            if k in ('traspaso','salida'):
                b=batch(c,co,u,'traza_'+k,req,reason)
            # Release the reservation before physical movement; all writes atomic.
            log_event(c,co,u,i,w,-q,k,reason,b)
            if b is not None:
                entry(c,co,b,w,p,-q,identified=True)
                if k=='traspaso':
                    entry(c,co,b,target,p,q,identified=True)
                    log_event(c,co,u,i,target,q,k,reason,b)
        c.execute('UPDATE trace_requests SET batch_id=? WHERE id=?',(b,req))
        audit(c,u,co,'trace.'+k,f'{i}:{req}');return {'id':req,'batch_id':b,'replayed':False}
