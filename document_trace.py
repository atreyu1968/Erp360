"""Document-linked FEFO dispatch, with reviewed allocation and atomic stock updates."""
from fastapi import Request, HTTPException
from datetime import datetime, timezone
import hashlib,json

def register_document_trace(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows')})
    from logistics import get_warehouse,balance
    from reservations import reserved_sales
    from traceability import reserved,log_event
    globals().update(get_warehouse=get_warehouse,balance=balance,reserved_sales=reserved_sales,reserved=reserved,log_event=log_event)
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS dispatch_trace_lines(
        company_id INTEGER NOT NULL REFERENCES companies(id),document_line_id INTEGER NOT NULL REFERENCES lines(id),
        movement_id INTEGER NOT NULL REFERENCES stock_movements(id),trace_id INTEGER NOT NULL REFERENCES trace_units(id),
        quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(movement_id,trace_id))""")
        c.execute('CREATE INDEX IF NOT EXISTS dispatch_trace_document ON dispatch_trace_lines(company_id,document_line_id)')
        c.execute('PRAGMA user_version=15')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/documents/{i}/dispatch-plan',preview,methods=['GET'])
    app.add_api_route('/api/c/{co}/documents/{i}/reserve-plan',reserve_preview,methods=['GET'])
    app.add_api_route('/api/c/{co}/documents/{i}/dispatch-trace',history,methods=['GET'])

def make_plan(c,co,doc,w,reserving=False):
    from reservations import reserved_trace,allocation
    from trace_policy import mode
    if doc['center_id'] is not None and w['center_id']!=doc['center_id']:raise HTTPException(422,'El almacén debe pertenecer al centro del albarán')
    if c.execute("SELECT 1 FROM stock_batches WHERE company_id=? AND kind='expedicion' AND source_id=?",(co,doc['id'])).fetchone():raise HTTPException(409,'Albarán ya expedido')
    own={};own_trace={}
    if not reserving and doc['source_id'] is not None:
        res=c.execute("SELECT * FROM sale_reservations WHERE company_id=? AND order_id=? AND status='activa'",(co,doc['source_id'])).fetchone()
        if res:
            if res['warehouse_id']!=w['id']:raise HTTPException(409,'Expide desde el almacén reservado o libera la reserva')
            own_trace=allocation(c,res['id'])
            if not own_trace:own={x['product_id']:x['quantity'] for x in rows(c,'SELECT product_id,quantity FROM sale_reservation_lines WHERE reservation_id=?',(res['id'],))}
    today=datetime.now(timezone.utc).date().isoformat()
    # Earliest expiration first; undated identifiers follow. Expired stock is excluded.
    units=rows(c,"""SELECT t.id,t.product_id,t.kind,t.code,t.expires,SUM(e.quantity) AS quantity
       FROM trace_units t JOIN trace_events e ON e.trace_id=t.id AND e.company_id=t.company_id
       WHERE t.company_id=? AND e.warehouse_id=? AND (t.expires IS NULL OR t.expires>=?) AND NOT EXISTS(SELECT 1 FROM trace_holds h WHERE h.company_id=t.company_id AND h.trace_id=t.id)
       GROUP BY t.id HAVING SUM(e.quantity)>0
       ORDER BY t.expires IS NULL,t.expires,t.id""",(co,w['id'],today))
    left={x['id']:max(0,min(own_trace.get(x['id'],0),x['quantity']-reserved_trace(c,co,w['id'],x['id'])+own_trace.get(x['id'],0))) if own_trace else max(0,x['quantity']-reserved_trace(c,co,w['id'],x['id'])) for x in units}
    free={};result=[]
    for l in rows(c,'SELECT * FROM lines WHERE document_id=? ORDER BY id',(doc['id'],)):
        p=l['product_id'];q=l['quantity'];policy=mode(c,co,p)
        if p not in free:free[p]=balance(c,co,w['id'],p)-reserved(c,co,w['id'],p)-reserved_sales(c,co,w['id'],p)+own.get(p,0)
        allocations=[];remaining=q
        for t in units:
            if t['product_id']!=p or not left[t['id']] or (policy!='voluntaria' and t['kind']!=policy):continue
            n=min(remaining,left[t['id']])
            if t['kind']=='serie' and n!=1000:continue
            if n:
                allocations.append({'trace_id':t['id'],'kind':t['kind'],'code':t['code'],'expires':t['expires'],'quantity':n})
                left[t['id']]-=n;remaining-=n
            if not remaining:break
        untraced=0 if own_trace or reserving or policy!='voluntaria' else min(remaining,max(0,free[p]));free[p]-=untraced;remaining-=untraced
        result.append({'line_id':l['id'],'product_id':p,'description':l['description'],'quantity':q,'allocations':allocations,'untraced':untraced,'shortage':remaining})
    plan={'document_id':doc['id'],'warehouse_id':w['id'],'lines':result,'ready':bool(result) and not any(x['shortage'] for x in result)}
    plan['fingerprint']=hashlib.sha256(json.dumps(plan,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    return plan

def reserve_preview(co:int,i:int,r:Request,warehouse_id:int):
    with db() as c:
        c.execute('BEGIN');u=auth(c,r);permit(c,u,co,'ventas',True);permit(c,u,co,'almacen',True)
        doc=one(c,"SELECT * FROM documents WHERE company_id=? AND id=? AND kind='pedido'",(co,i))
        return make_plan(c,co,doc,get_warehouse(c,co,warehouse_id),reserving=True)

def preview(co:int,i:int,r:Request,warehouse_id:int):
    with db() as c:
        c.execute('BEGIN');u=auth(c,r);permit(c,u,co,'ventas',True);permit(c,u,co,'almacen',True)
        doc=one(c,"SELECT * FROM documents WHERE company_id=? AND id=? AND kind='albaran'",(co,i))
        return make_plan(c,co,doc,get_warehouse(c,co,warehouse_id))

def apply_plan(c,co,u,b,w,line,entry):
    for t in line['allocations']:
        log_event(c,co,u,t['trace_id'],w,-t['quantity'],'expedicion','Expedición con albarán',b)
    mid=entry(c,co,b,w,line['product_id'],-line['quantity'],identified=not line['untraced'])
    for t in line['allocations']:
        c.execute('INSERT INTO dispatch_trace_lines(company_id,document_line_id,movement_id,trace_id,quantity) VALUES(?,?,?,?,?)',(co,line['line_id'],mid,t['trace_id'],t['quantity']))

def history(co:int,i:int,r:Request):
    with db() as c:
        u=auth(c,r);permit(c,u,co,'ventas');permit(c,u,co,'almacen')
        one(c,"SELECT id FROM documents WHERE company_id=? AND id=? AND kind='albaran'",(co,i))
        return rows(c,"""SELECT dt.*,t.code,t.kind,t.expires,l.description FROM dispatch_trace_lines dt
          JOIN lines l ON l.id=dt.document_line_id JOIN trace_units t ON t.id=dt.trace_id AND t.company_id=dt.company_id
          WHERE dt.company_id=? AND l.document_id=? ORDER BY l.id,t.id""",(co,i))
