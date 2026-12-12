"""Per-warehouse replenishment policies and operational stock alerts."""
from fastapi import Request, HTTPException

def register_planning(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','scaled')})
    from logistics import get_warehouse,get_product
    globals().update(get_warehouse=get_warehouse,get_product=get_product)
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS stock_policies(
            company_id INTEGER NOT NULL REFERENCES companies(id),
            warehouse_id INTEGER NOT NULL REFERENCES warehouses(id),
            product_id INTEGER NOT NULL REFERENCES products(id),
            safety_qty INTEGER NOT NULL CHECK(safety_qty>=0),
            min_qty INTEGER NOT NULL CHECK(min_qty>=safety_qty),
            reorder_qty INTEGER NOT NULL CHECK(reorder_qty>=min_qty),
            max_qty INTEGER NOT NULL CHECK(max_qty>=reorder_qty AND max_qty>0),
            lead_days INTEGER NOT NULL CHECK(lead_days>=0),
            PRIMARY KEY(company_id,warehouse_id,product_id))""")
        c.execute('PRAGMA user_version=11')
    g['migrate']=migrate
    for method,path,fn in [('GET','planning',planning),('PUT','stock-policy',save_policy),('DELETE','stock-policy/{w}/{p}',delete_policy)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def save_policy(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True);permit(c,u,co,'compras')
        w=get_warehouse(c,co,d.get('warehouse_id'))['id'];p=get_product(c,co,d.get('product_id'))['id']
        a,b,j,m=[scaled(d.get(k),1000,1000000000) for k in ('safety_qty','min_qty','reorder_qty','max_qty')]
        days=scaled(d.get('lead_days',0),1,3650)
        if not 0<=a<=b<=j<=m or m==0:raise HTTPException(422,'Debe cumplirse seguridad ≤ mínimo ≤ punto de pedido ≤ máximo y máximo positivo')
        c.execute("""INSERT INTO stock_policies(company_id,warehouse_id,product_id,safety_qty,min_qty,reorder_qty,max_qty,lead_days)
          VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(company_id,warehouse_id,product_id) DO UPDATE SET
          safety_qty=excluded.safety_qty,min_qty=excluded.min_qty,reorder_qty=excluded.reorder_qty,max_qty=excluded.max_qty,lead_days=excluded.lead_days""",(co,w,p,a,b,j,m,days))
        audit(c,u,co,'stock.policy',f'{w}:{p}');return {'ok':True}

def delete_policy(co:int,w:int,p:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen',True);permit(c,u,co,'compras')
        one(c,'SELECT 1 FROM stock_policies WHERE company_id=? AND warehouse_id=? AND product_id=?',(co,w,p))
        c.execute('DELETE FROM stock_policies WHERE company_id=? AND warehouse_id=? AND product_id=?',(co,w,p))
        audit(c,u,co,'stock.policy.remove',f'{w}:{p}');return {'ok':True}

def planning(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=auth(c,r);permit(c,u,co,'almacen');permit(c,u,co,'compras')
        policies=rows(c,"""SELECT s.*,w.name AS warehouse,p.sku,p.name AS product,p.active
          FROM stock_policies s JOIN warehouses w ON w.id=s.warehouse_id AND w.company_id=s.company_id
          JOIN products p ON p.id=s.product_id AND p.company_id=s.company_id
          WHERE s.company_id=? ORDER BY w.name,p.name""",(co,))
        stock={(x['warehouse_id'],x['product_id']):x['quantity'] for x in rows(c,'SELECT warehouse_id,product_id,SUM(quantity) AS quantity FROM stock_movements WHERE company_id=? GROUP BY warehouse_id,product_id',(co,))}
        incoming={(x['warehouse_id'],x['product_id']):x['quantity'] for x in rows(c,"""SELECT o.warehouse_id,l.product_id,SUM(l.quantity-l.received_qty) AS quantity FROM purchase_orders o JOIN purchase_lines l ON l.order_id=o.id
          WHERE o.company_id=? AND o.status='pendiente' GROUP BY o.warehouse_id,l.product_id""",(co,))}
        demand={(x['warehouse_id'],x['product_id']):x['quantity'] for x in rows(c,"""SELECT m.warehouse_id,m.product_id,SUM(-m.quantity) AS quantity
          FROM stock_movements m JOIN stock_batches b ON b.id=m.batch_id AND b.company_id=m.company_id
          WHERE m.company_id=? AND b.kind='expedicion' AND b.created>=datetime('now','-30 days')
          GROUP BY m.warehouse_id,m.product_id""",(co,))}
        traced={(x['warehouse_id'],x['product_id']):x['quantity'] for x in rows(c,"""SELECT e.warehouse_id,t.product_id,SUM(e.quantity) AS quantity FROM trace_events e JOIN trace_units t ON t.id=e.trace_id AND t.company_id=e.company_id WHERE e.company_id=? GROUP BY e.warehouse_id,t.product_id""",(co,))}
        from reservations import reserved_map,reserved_sales
        commitments=reserved_map(c,co)
        from quality import blocked_map
        blocked=blocked_map(c,co)
        for x in policies:
            k=(x['warehouse_id'],x['product_id']);physical=stock.get(k,0);pending=incoming.get(k,0);committed=commitments.get(k,0);excluded=blocked.get(k,0);usable=physical-excluded;projected=usable+pending-committed;usage=demand.get(k,0)
            alert='sin_stock' if usable==0 else 'seguridad' if usable<x['safety_qty'] else 'bajo_minimo' if usable<x['min_qty'] else 'reponer' if projected<=x['reorder_qty'] else 'exceso' if projected>x['max_qty'] else 'normal'
            if not x['active']:alert='archivado'
            suggested=max(0,x['max_qty']-projected) if x['active'] and projected<=x['reorder_qty'] else 0
            x.update(physical_qty=physical,blocked_qty=excluded,reserved_qty=committed,available_qty=physical-reserved_sales(c,co,*k)-traced.get(k,0),incoming_qty=pending,projected_qty=projected,traced_qty=traced.get(k,0),dispatch_30d=usage,
                     suggested_qty=suggested,alert=alert,coverage_days=round(usable*30/usage,2) if usage else None,
                     lead_demand_qty=(usage*x['lead_days']+29)//30)
        return {'rows':policies,'summary':{'policies':len(policies),'stockouts':sum(x['alert']=='sin_stock' for x in policies),'below_safety':sum(x['alert']=='seguridad' for x in policies),'replenish':sum(x['suggested_qty']>0 for x in policies),'excess':sum(x['alert']=='exceso' for x in policies)}}
