"""Full-order reservations of untraced or fully identified stock."""
from fastapi import Request, HTTPException

def register_reservations(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit')})
    from logistics import get_warehouse,balance
    from traceability import reserved
    globals().update(get_warehouse=get_warehouse,balance=balance,traced=reserved)
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS sale_reservations(id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),order_id INTEGER NOT NULL REFERENCES documents(id),warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),status TEXT NOT NULL CHECK(status IN ('activa','liberada','expedida')),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,closed TEXT,created_by INTEGER NOT NULL REFERENCES users(id),closed_by INTEGER REFERENCES users(id))""")
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS reservation_active ON sale_reservations(company_id,order_id) WHERE status='activa'""")
        c.execute("""CREATE TABLE IF NOT EXISTS sale_reservation_lines(reservation_id INTEGER NOT NULL REFERENCES sale_reservations(id),product_id INTEGER NOT NULL REFERENCES products(id),quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(reservation_id,product_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS sale_reservation_trace(reservation_id INTEGER NOT NULL REFERENCES sale_reservations(id),trace_id INTEGER NOT NULL REFERENCES trace_units(id),quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(reservation_id,trace_id))""")
        c.execute('PRAGMA user_version=14')
    g['migrate']=migrate
    for method,path,fn in [('GET','reservations',list_reservations),('POST','documents/{i}/reserve',reserve_order),('POST','reservations/{i}/release',release_order)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def reserved_sales(c,co,w,p):
    return c.execute("""SELECT COALESCE(SUM(l.quantity),0) FROM sale_reservation_lines l JOIN sale_reservations r ON r.id=l.reservation_id WHERE r.company_id=? AND r.warehouse_id=? AND l.product_id=? AND r.status='activa' AND NOT EXISTS(SELECT 1 FROM sale_reservation_trace t WHERE t.reservation_id=r.id)""",(co,w,p)).fetchone()[0]

def reserved_trace(c,co,w,tid):
    return c.execute("""SELECT COALESCE(SUM(t.quantity),0) FROM sale_reservation_trace t JOIN sale_reservations r ON r.id=t.reservation_id WHERE r.company_id=? AND r.warehouse_id=? AND t.trace_id=? AND r.status='activa'""",(co,w,tid)).fetchone()[0]

def allocation(c,rid):
    return {x['trace_id']:x['quantity'] for x in rows(c,'SELECT trace_id,quantity FROM sale_reservation_trace WHERE reservation_id=?',(rid,))}

def reserved_map(c,co):
    return {(x['warehouse_id'],x['product_id']):x['quantity'] for x in rows(c,"""SELECT r.warehouse_id,l.product_id,SUM(l.quantity) AS quantity FROM sale_reservations r JOIN sale_reservation_lines l ON l.reservation_id=r.id WHERE r.company_id=? AND r.status='activa' GROUP BY r.warehouse_id,l.product_id""",(co,))}

def order_quantities(c,i):
    return {x['product_id']:x['quantity'] for x in rows(c,'SELECT product_id,SUM(quantity) AS quantity FROM lines WHERE document_id=? GROUP BY product_id',(i,))}

def list_reservations(co:int,r:Request):
    with db() as c:
        u=auth(c,r);permit(c,u,co,'ventas');permit(c,u,co,'almacen')
        items=rows(c,"""SELECT r.*,w.name AS warehouse FROM sale_reservations r JOIN warehouses w ON w.id=r.warehouse_id AND w.company_id=r.company_id WHERE r.company_id=? AND r.status='activa' ORDER BY r.id DESC""",(co,))
        for x in items:
            x['allocations']=rows(c,"""SELECT t.trace_id,t.quantity,u.code,u.kind,u.expires FROM sale_reservation_trace t JOIN trace_units u ON u.id=t.trace_id AND u.company_id=? WHERE t.reservation_id=? ORDER BY u.id""",(co,x['id']))
        return items

def reserve_order(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'ventas',True);permit(c,u,co,'almacen',True)
        doc=one(c,"SELECT * FROM documents WHERE company_id=? AND id=? AND kind='pedido'",(co,i))
        w=get_warehouse(c,co,d.get('warehouse_id'))
        if doc['center_id'] is not None and w['center_id']!=doc['center_id']:raise HTTPException(422,'El almacén debe pertenecer al centro del pedido')
        if c.execute("SELECT 1 FROM documents d JOIN stock_batches b ON b.source_id=d.id AND b.company_id=d.company_id AND b.kind='expedicion' WHERE d.company_id=? AND d.source_id=? AND d.kind='albaran'",(co,i)).fetchone():raise HTTPException(409,'Pedido ya expedido')
        mode=d.get('trace_mode','ordinary')
        if mode not in ('ordinary','fefo'):raise HTTPException(422,'Modo de reserva inválido')
        existing=c.execute("SELECT * FROM sale_reservations WHERE company_id=? AND order_id=? AND status='activa'",(co,i)).fetchone()
        if existing:
            if existing['warehouse_id']==w['id'] and bool(allocation(c,existing['id']))==(mode=='fefo'):return {'id':existing['id'],'replayed':True}
            raise HTTPException(409,'Pedido reservado en otro almacén')
        qs=order_quantities(c,i)
        if not qs:raise HTTPException(422,'Pedido sin líneas')
        alloc={}
        if mode=='fefo':
            from document_trace import make_plan
            plan=make_plan(c,co,doc,w,reserving=True)
            if not plan['ready'] or any(x['untraced'] for x in plan['lines']):raise HTTPException(409,'No hay suficientes lotes o series elegibles para reservar el pedido íntegro')
            if d.get('fingerprint')!=plan['fingerprint']:raise HTTPException(409,'La selección ha cambiado; revisa el plan')
            for line in plan['lines']:
                for t in line['allocations']:alloc[t['trace_id']]=alloc.get(t['trace_id'],0)+t['quantity']
        else:
            from trace_policy import require_complete
            for p,q in qs.items():
                require_complete(c,co,p,q,0)
                if balance(c,co,w['id'],p)-traced(c,co,w['id'],p)-reserved_sales(c,co,w['id'],p)<q:raise HTTPException(409,'Existencias libres insuficientes para reservar el pedido completo')
        j=c.execute("INSERT INTO sale_reservations(company_id,order_id,warehouse_id,status,created_by) VALUES(?,?,?,'activa',?)",(co,i,w['id'],u['id'])).lastrowid
        c.executemany('INSERT INTO sale_reservation_lines(reservation_id,product_id,quantity) VALUES(?,?,?)',[(j,p,q) for p,q in qs.items()])
        c.executemany('INSERT INTO sale_reservation_trace(reservation_id,trace_id,quantity) VALUES(?,?,?)',[(j,t,q) for t,q in alloc.items()])
        audit(c,u,co,'reservation.create',j);return {'id':j,'replayed':False}

def release_order(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'ventas',True);permit(c,u,co,'almacen',True)
        x=one(c,'SELECT * FROM sale_reservations WHERE company_id=? AND id=?',(co,i))
        if x['status']!='activa':raise HTTPException(409,'Reserva no activa')
        c.execute("UPDATE sale_reservations SET status='liberada',closed=CURRENT_TIMESTAMP,closed_by=? WHERE id=? AND company_id=?",(u['id'],i,co))
        audit(c,u,co,'reservation.release',i);return {'ok':True}

def consume(c,co,u,doc,w,mode='ordinary'):
    if doc['source_id'] is None:return
    x=c.execute("SELECT * FROM sale_reservations WHERE company_id=? AND order_id=? AND status='activa'",(co,doc['source_id'])).fetchone()
    if not x:return
    if x['warehouse_id']!=w:raise HTTPException(409,'Expide desde el almacén reservado o libera la reserva')
    if allocation(c,x['id']) and mode!='fefo':raise HTTPException(409,'La reserva identificada exige expedición FEFO')
    qs={l['product_id']:l['quantity'] for l in rows(c,'SELECT * FROM sale_reservation_lines WHERE reservation_id=?',(x['id'],))}
    if qs!=order_quantities(c,doc['id']):raise HTTPException(409,'El albarán no coincide con la reserva')
    c.execute("UPDATE sale_reservations SET status='expedida',closed=CURRENT_TIMESTAMP,closed_by=? WHERE id=? AND company_id=?",(u['id'],x['id'],co))
    audit(c,u,co,'reservation.consume',x['id'])
