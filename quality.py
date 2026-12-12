"""Global per-identifier quality holds and document recall report."""
from fastapi import Request, HTTPException
from datetime import datetime, timezone, timedelta

def register_quality(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS trace_holds(
          company_id INTEGER NOT NULL REFERENCES companies(id),trace_id INTEGER PRIMARY KEY REFERENCES trace_units(id),
          reason TEXT NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        c.execute('PRAGMA user_version=18')
    g['migrate']=migrate
    for method,path,fn in [('GET','quality',quality),('POST','trace/{i}/hold',hold),('POST','trace/{i}/release-hold',release),('GET','trace/{i}/recall',recall)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def today():
    return datetime.now(timezone.utc).date().isoformat()

def unavailable(c,co,i):
    return c.execute("""SELECT 1 FROM trace_units t WHERE t.company_id=? AND t.id=? AND
      ((t.expires IS NOT NULL AND t.expires<?) OR EXISTS(SELECT 1 FROM trace_holds h WHERE h.company_id=t.company_id AND h.trace_id=t.id))""",(co,i,today())).fetchone() is not None

def blocked_map(c,co):
    return {(x['warehouse_id'],x['product_id']):x['quantity'] for x in c.execute("""SELECT e.warehouse_id,t.product_id,SUM(e.quantity) AS quantity
      FROM trace_events e JOIN trace_units t ON t.id=e.trace_id AND t.company_id=e.company_id
      WHERE e.company_id=? AND ((t.expires IS NOT NULL AND t.expires<?) OR EXISTS(SELECT 1 FROM trace_holds h WHERE h.company_id=t.company_id AND h.trace_id=t.id))
      GROUP BY e.warehouse_id,t.product_id HAVING SUM(e.quantity)>0""",(co,today()))}

def quality(co:int,r:Request,days:int=30):
    if not 0<=days<=365:raise HTTPException(422,'Horizonte entre 0 y 365 días')
    with db() as c:
        permit(c,auth(c,r),co,'almacen')
        deadline=(datetime.now(timezone.utc).date()+timedelta(days=days)).isoformat()
        items=rows(c,"""SELECT t.id,t.code,t.kind,t.expires,p.sku,p.name AS product,h.reason AS hold_reason,
          w.id AS warehouse_id,w.name AS warehouse,SUM(e.quantity) AS quantity
          FROM trace_units t JOIN products p ON p.id=t.product_id AND p.company_id=t.company_id
          JOIN trace_events e ON e.trace_id=t.id AND e.company_id=t.company_id
          JOIN warehouses w ON w.id=e.warehouse_id AND w.company_id=e.company_id
          LEFT JOIN trace_holds h ON h.trace_id=t.id AND h.company_id=t.company_id
          WHERE t.company_id=? AND (h.trace_id IS NOT NULL OR t.expires<=?)
          GROUP BY t.id,w.id HAVING SUM(e.quantity)>0 ORDER BY t.expires,t.id,w.id""",(co,deadline))
        for x in items:x['status']='cuarentena' if x['hold_reason'] is not None else 'caducado' if x['expires']<today() else 'proximo'
        return {'days':days,'rows':items}

def hold(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        one(c,'SELECT id FROM trace_units WHERE company_id=? AND id=?',(co,i))
        reason=value(d,'reason',300)
        if c.execute('SELECT 1 FROM trace_holds WHERE company_id=? AND trace_id=?',(co,i)).fetchone():raise HTTPException(409,'Identificador ya bloqueado')
        c.execute('INSERT INTO trace_holds(company_id,trace_id,reason,user_id) VALUES(?,?,?,?)',(co,i,reason,u['id']))
        audit(c,u,co,'quality.hold',f'{i}: {reason}');return {'ok':True}

def release(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        one(c,'SELECT trace_id FROM trace_holds WHERE company_id=? AND trace_id=?',(co,i))
        reason=value(d,'reason',300)
        c.execute('DELETE FROM trace_holds WHERE company_id=? AND trace_id=?',(co,i))
        audit(c,u,co,'quality.release',f'{i}: {reason}');return {'ok':True}

def recall(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=auth(c,r);permit(c,u,co,'almacen');permit(c,u,co,'ventas');permit(c,u,co,'compras')
        t=one(c,'SELECT * FROM trace_units WHERE company_id=? AND id=?',(co,i))
        sales=rows(c,"""SELECT d.id AS document_id,d.date,ct.id AS customer_id,ct.name AS customer,dt.movement_id,dt.quantity,
          COALESCE((SELECT SUM(rl.quantity) FROM traced_return_lines rl JOIN stock_returns sr ON sr.id=rl.return_id WHERE sr.company_id=dt.company_id AND sr.original_movement_id=dt.movement_id AND rl.trace_id=dt.trace_id),0) AS returned
          FROM dispatch_trace_lines dt JOIN lines l ON l.id=dt.document_line_id
          JOIN documents d ON d.id=l.document_id AND d.company_id=dt.company_id
          JOIN contacts ct ON ct.id=d.contact_id AND ct.company_id=d.company_id
          WHERE dt.company_id=? AND dt.trace_id=? ORDER BY d.id""",(co,i))
        receipts=rows(c,"""SELECT po.id AS order_id,pr.id AS receipt_id,pr.created,ct.name AS supplier,rt.quantity
          FROM receipt_trace_lines rt JOIN purchase_receipts pr ON pr.id=rt.receipt_id AND pr.company_id=rt.company_id
          JOIN purchase_orders po ON po.id=pr.order_id AND po.company_id=rt.company_id
          JOIN contacts ct ON ct.id=po.supplier_id AND ct.company_id=po.company_id
          WHERE rt.company_id=? AND rt.trace_id=? ORDER BY pr.id""",(co,i))
        return {'trace':dict(t),'sales':sales,'receipts':receipts}
