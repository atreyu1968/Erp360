"""Document-linked receipt allocations and physical traced returns."""
import json
from fastapi import Request, HTTPException

def register_trace_returns(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value','scaled')})
    from logistics import entry,batch,qty,RETURN_QUERY,RETURN_KINDS
    from traceability import trace_qty,log_event
    globals().update(entry=entry,batch=batch,qty=qty,RETURN_QUERY=RETURN_QUERY,RETURN_KINDS=RETURN_KINDS,trace_qty=trace_qty,log_event=log_event)
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS receipt_trace_lines(company_id INTEGER NOT NULL REFERENCES companies(id),receipt_id INTEGER NOT NULL REFERENCES purchase_receipts(id),purchase_line_id INTEGER NOT NULL REFERENCES purchase_lines(id),movement_id INTEGER NOT NULL REFERENCES stock_movements(id),trace_id INTEGER NOT NULL REFERENCES trace_units(id),quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(movement_id,trace_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS traced_return_requests(return_id INTEGER PRIMARY KEY REFERENCES stock_returns(id),payload TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS traced_return_lines(return_id INTEGER NOT NULL REFERENCES stock_returns(id),trace_id INTEGER NOT NULL REFERENCES trace_units(id),quantity INTEGER NOT NULL CHECK(quantity>0),PRIMARY KEY(return_id,trace_id))""")
        c.execute('PRAGMA user_version=16')
    g['migrate']=migrate
    for method,path,fn in [('GET','purchases/{i}/receipt-trace',receipt_history),('GET','returns/{i}/trace-options',return_options),('POST','returns/traced',traced_return)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def parse_allocations(ls):
    if not isinstance(ls,list) or len(ls)>100:raise HTTPException(422,'Identificadores inválidos o más de 100 por línea')
    result={}
    for x in ls:
        if not isinstance(x,dict) or type(x.get('trace_id')) is not int or x['trace_id']<=0 or x['trace_id'] in result:raise HTTPException(422,'Identificador inválido o repetido')
        result[x['trace_id']]=qty(x.get('quantity'))
    return result

def validate_unit(c,co,p,tid,q):
    t=one(c,'SELECT * FROM trace_units WHERE company_id=? AND product_id=? AND id=?',(co,p,tid))
    from trace_policy import require_kind
    require_kind(c,co,p,t['kind'])
    if t['kind']=='serie' and q!=1000:raise HTTPException(422,'Una serie debe representar una unidad')
    return t

def serial_present(c,co,tid):
    return c.execute('SELECT COALESCE(SUM(quantity),0) FROM trace_events WHERE company_id=? AND trace_id=?',(co,tid)).fetchone()[0]!=0

def receipt_allocations(c,co,u,w,p,receipt,line,mid,b,amounts):
    for tid,q in amounts.items():
        t=validate_unit(c,co,p,tid,q)
        if t['kind']=='serie' and serial_present(c,co,tid):raise HTTPException(409,'Serie ya presente')
        log_event(c,co,u,tid,w,q,'recepcion','Recepción de compra',b)
        c.execute('INSERT INTO receipt_trace_lines(company_id,receipt_id,purchase_line_id,movement_id,trace_id,quantity) VALUES(?,?,?,?,?,?)',(co,receipt,line,mid,tid,q))

def receipt_history(co:int,i:int,r:Request):
    with db() as c:
        u=auth(c,r);permit(c,u,co,'compras');permit(c,u,co,'almacen')
        one(c,'SELECT id FROM purchase_orders WHERE company_id=? AND id=?',(co,i))
        return rows(c,"""SELECT x.*,t.code,t.kind,t.expires,l.description FROM receipt_trace_lines x JOIN purchase_receipts r ON r.id=x.receipt_id AND r.company_id=x.company_id JOIN trace_units t ON t.id=x.trace_id AND t.company_id=x.company_id JOIN purchase_lines l ON l.id=x.purchase_line_id WHERE x.company_id=? AND r.order_id=? ORDER BY x.receipt_id,x.purchase_line_id,t.id""",(co,i))

def origin_allocations(c,co,mid):
    return rows(c,"""SELECT x.trace_id,x.quantity,t.code,t.kind,t.expires FROM (
      SELECT trace_id,quantity FROM dispatch_trace_lines WHERE company_id=? AND movement_id=?
      UNION ALL SELECT trace_id,quantity FROM receipt_trace_lines WHERE company_id=? AND movement_id=?
      ) x JOIN trace_units t ON t.id=x.trace_id AND t.company_id=? ORDER BY t.id""",(co,mid,co,mid,co))

def options(c,co,origin):
    mid=origin['id'];ls=origin_allocations(c,co,mid)
    for x in ls:
        used=c.execute("""SELECT COALESCE(SUM(l.quantity),0) FROM traced_return_lines l JOIN stock_returns r ON r.id=l.return_id WHERE r.company_id=? AND r.original_movement_id=? AND l.trace_id=?""",(co,mid,x['trace_id'])).fetchone()[0]
        x['remaining']=x['quantity']-used
        from reservations import reserved_trace
        x['available']=trace_qty(c,co,origin['warehouse_id'],x['trace_id'])-reserved_trace(c,co,origin['warehouse_id'],x['trace_id'])
    return ls

def return_options(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=auth(c,r);permit(c,u,co,'almacen');origin=one(c,RETURN_QUERY+' AND m.id=?',(co,i));permit(c,u,co,RETURN_KINDS[origin['kind']])
        ls=options(c,co,origin)
        untraced=abs(origin['quantity'])-sum(x['quantity'] for x in ls)-(origin['returned_qty']-sum(x['quantity']-x['remaining'] for x in ls))
        return {'allocations':ls,'remaining':abs(origin['quantity'])-origin['returned_qty'],'untraced_remaining':untraced}

def traced_return(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True)
        mid=d.get('movement_id')
        if type(mid) is not int or mid<=0:raise HTTPException(422,'Movimiento inválido')
        origin=one(c,RETURN_QUERY+' AND m.id=?',(co,mid));permit(c,u,co,RETURN_KINDS[origin['kind']],True)
        amounts=parse_allocations(d.get('allocations',[]));untraced=scaled(d.get('untraced_quantity',0),1000,100000000);q=sum(amounts.values())+untraced
        if not q:raise HTTPException(422,'Indica cantidades a devolver')
        reason=value(d,'reason',300);key=value(d,'request_key',100)
        payload=json.dumps([mid,reason,sorted(amounts.items()),untraced],ensure_ascii=False)
        old=c.execute('SELECT r.*,t.payload FROM stock_returns r LEFT JOIN traced_return_requests t ON t.return_id=r.id WHERE r.company_id=? AND r.request_key=?',(co,key)).fetchone()
        if old:
            if old['payload']!=payload:raise HTTPException(409,'Clave reutilizada con datos distintos')
            return {'id':old['id'],'batch_id':old['batch_id'],'replayed':True}
        if q>abs(origin['quantity'])-origin['returned_qty']:raise HTTPException(409,'Cantidad superior a la pendiente de devolución')
        allowed={x['trace_id']:x for x in options(c,co,origin)};w=origin['warehouse_id'];p=origin['product_id'];supplier=origin['quantity']>0
        if not allowed:raise HTTPException(422,'Utiliza la devolución ordinaria para un movimiento no identificado')
        free_remaining=abs(origin['quantity'])-sum(x['quantity'] for x in allowed.values())-(origin['returned_qty']-sum(x['quantity']-x['remaining'] for x in allowed.values()))
        if untraced>free_remaining:raise HTTPException(409,'Cantidad sin identificar superior a la original pendiente')
        for tid,n in amounts.items():
            t=validate_unit(c,co,p,tid,n)
            if tid not in allowed or n>allowed[tid]['remaining']:raise HTTPException(409,'Identificador no expedido/recibido o cantidad excedida')
            if supplier and n>allowed[tid]['available']:raise HTTPException(409,'Cantidad identificada insuficiente en el almacén original')
            if not supplier and t['kind']=='serie' and serial_present(c,co,tid):raise HTTPException(409,'Serie ya presente en existencias')
        i=c.execute('INSERT INTO stock_returns(company_id,original_movement_id,request_key,quantity,reason) VALUES(?,?,?,?,?)',(co,mid,key,q,reason)).lastrowid
        b=batch(c,co,u,'devolucion_proveedor' if supplier else 'devolucion_cliente',i,reason)
        if not supplier:entry(c,co,b,w,p,q,identified=not untraced)
        for tid,n in amounts.items():
            log_event(c,co,u,tid,w,-n if supplier else n,'devolucion_proveedor' if supplier else 'devolucion_cliente',reason,b)
            c.execute('INSERT INTO traced_return_lines(return_id,trace_id,quantity) VALUES(?,?,?)',(i,tid,n))
        if supplier:entry(c,co,b,w,p,-q,identified=not untraced)
        c.execute('UPDATE stock_returns SET batch_id=? WHERE id=?',(b,i))
        c.execute('INSERT INTO traced_return_requests(return_id,payload) VALUES(?,?)',(i,payload))
        audit(c,u,co,'stock.return.traced',f'{mid}:{i}')
        return {'id':i,'batch_id':b,'replayed':False}
