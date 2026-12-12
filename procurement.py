"""Reviewed replenishment proposals; atomic conversion to purchase orders."""
import json, hashlib
from collections import defaultdict
from decimal import Decimal
from fastapi import Request, HTTPException

def register_procurement(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','audit','value','roundint')})
    from logistics import net_price
    globals()['net_price']=net_price
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS procurement_runs(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          request_key TEXT NOT NULL,payload TEXT NOT NULL,result TEXT NOT NULL,
          user_id INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,request_key))""")
        c.execute('PRAGMA user_version=12')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/procurement',proposals,methods=['GET'])
    app.add_api_route('/api/c/{co}/procurement/approve',approve,methods=['POST'])

def strategy(s):
    if s not in ('coste','plazo'):raise HTTPException(422,'Criterio de selección inválido')
    return s

def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def build(c,co,mode):
    policies=rows(c,"""SELECT s.*,w.name AS warehouse,p.sku,p.name AS product,p.tax
      FROM stock_policies s JOIN warehouses w ON w.id=s.warehouse_id AND w.company_id=s.company_id
      JOIN products p ON p.id=s.product_id AND p.company_id=s.company_id
      WHERE s.company_id=? AND p.active=1 ORDER BY s.warehouse_id,s.product_id""",(co,))
    physical={(x['warehouse_id'],x['product_id']):x['quantity'] for x in rows(c,'SELECT warehouse_id,product_id,SUM(quantity) AS quantity FROM stock_movements WHERE company_id=? GROUP BY warehouse_id,product_id',(co,))}
    pending={(x['warehouse_id'],x['product_id']):x['quantity'] for x in rows(c,"""SELECT o.warehouse_id,l.product_id,SUM(l.quantity-l.received_qty) AS quantity
      FROM purchase_orders o JOIN purchase_lines l ON l.order_id=o.id
      WHERE o.company_id=? AND o.status='pendiente' GROUP BY o.warehouse_id,l.product_id""",(co,))}
    tariffs=defaultdict(list)
    for t in rows(c,"""SELECT t.*,s.name AS supplier FROM supplier_tariffs t
      JOIN contacts s ON s.id=t.supplier_id AND s.company_id=t.company_id AND s.active=1 AND s.kind='proveedor'
      WHERE t.company_id=? AND t.active=1 ORDER BY t.min_qty,t.id""",(co,)):
        tariffs[t['product_id']].append(t)
    from reservations import reserved_map
    commitments=reserved_map(c,co)
    from quality import blocked_map
    blocked=blocked_map(c,co)
    result=[]
    for p in policies:
        w,pid=p['warehouse_id'],p['product_id'];k=(w,pid)
        pos=physical.get(k,0)+pending.get(k,0)-commitments.get(k,0)-blocked.get(k,0)
        need=p['max_qty']-pos if pos<=p['reorder_qty'] else 0
        if need<=0:continue
        row={'warehouse_id':w,'warehouse':p['warehouse'],'product_id':pid,'sku':p['sku'],'product':p['product'],
             'physical':physical.get(k,0),'pending':pending.get(k,0),'reserved':commitments.get(k,0),'blocked':blocked.get(k,0),'need':need,'tax':p['tax'],'max_qty':p['max_qty']}
        suppliers=defaultdict(list)
        for t in tariffs[pid]:suppliers[t['supplier_id']].append(t)
        candidates=[]
        for sid,ts in suppliers.items():
            # Never buy additional stock simply to qualify for a cheaper higher tier.
            q=max(need,ts[0]['min_qty'])
            if q>100000000:continue
            t=max((t for t in ts if t['min_qty']<=q),key=lambda t:t['min_qty'])
            price=net_price(t);base=roundint(Decimal(q)*price/1000);tax=roundint(Decimal(base)*p['tax']/10000)
            candidates.append({'supplier_id':sid,'supplier':t['supplier'],'tariff_id':t['id'],'quantity':q,'price':price,
              'base':base,'tax_amount':tax,'total':base+tax,'min_qty':t['min_qty'],'supplier_ref':t['supplier_ref'],
              'list_price':t['list_price'],'discount':t['discount'],'lead_days':t['lead_days'],'extra_qty':q-need})
        candidates.sort(key=lambda t:(t['base'],t['lead_days'],t['supplier_id']) if mode=='coste' else (t['lead_days'],t['base'],t['supplier_id']))
        row['options']=candidates
        row['selected']=candidates[0] if candidates else None
        row['fingerprint']=digest(row)
        result.append(row)
    return result

def proposals(co:int,r:Request,criterion:str='coste'):
    with db() as c:
        c.execute('BEGIN');u=auth(c,r);permit(c,u,co,'almacen');permit(c,u,co,'compras')
        return {'criterion':strategy(criterion),'rows':build(c,co,criterion)}

def approve(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'almacen');permit(c,u,co,'compras',True)
        mode=strategy(d.get('criterion'));key=value(d,'request_key',100);ls=d.get('lines')
        if not isinstance(ls,list) or not 1<=len(ls)<=100:raise HTTPException(422,'Selecciona entre 1 y 100 propuestas')
        selected={}
        for x in ls:
            if not isinstance(x,dict) or any(type(x.get(k)) is not int or x[k]<=0 for k in ('warehouse_id','product_id','supplier_id')):raise HTTPException(422,'Propuesta inválida')
            k=(x['warehouse_id'],x['product_id'])
            if k in selected:raise HTTPException(422,'Propuesta duplicada')
            selected[k]=(x['supplier_id'],value(x,'fingerprint',64))
        payload=digest([mode,sorted((w,p,*v) for (w,p),v in selected.items())])
        old=c.execute('SELECT * FROM procurement_runs WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['payload']!=payload:raise HTTPException(409,'Clave de aprobación reutilizada con otros datos')
            return {**json.loads(old['result']),'replayed':True}
        current={(x['warehouse_id'],x['product_id']):x for x in build(c,co,mode)}
        groups=defaultdict(list)
        for k,(sid,fp) in selected.items():
            row=current.get(k)
            if not row or row['fingerprint']!=fp:raise HTTPException(409,'Las necesidades o tarifas han cambiado; revisa las propuestas de nuevo')
            option=next((x for x in row['options'] if x['supplier_id']==sid),None)
            if option is None:raise HTTPException(422,'Proveedor sin tarifa aplicable')
            groups[(k[0],sid)].append((row,option))
        orders=[]
        for (w,sid),items in sorted(groups.items()):
            i=c.execute('INSERT INTO purchase_orders(company_id,supplier_id,warehouse_id) VALUES(?,?,?)',(co,sid,w)).lastrowid
            for row,t in items:
                c.execute("""INSERT INTO purchase_lines(order_id,product_id,description,quantity,price,tax,base,tax_amount,tariff_id,supplier_ref,list_price,discount,lead_days)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",(i,row['product_id'],row['product'],t['quantity'],t['price'],row['tax'],t['base'],t['tax_amount'],t['tariff_id'],t['supplier_ref'],t['list_price'],t['discount'],t['lead_days']))
            orders.append({'id':i,'warehouse_id':w,'supplier_id':sid,'lines':len(items),'total':sum(t['total'] for row,t in items)})
            audit(c,u,co,'purchase.create',i)
        result={'orders':orders}
        run=c.execute('INSERT INTO procurement_runs(company_id,request_key,payload,result,user_id) VALUES(?,?,?,?,?)',(co,key,payload,json.dumps(result),u['id'])).lastrowid
        audit(c,u,co,'procurement.approve',run)
        return {**result,'replayed':False}
