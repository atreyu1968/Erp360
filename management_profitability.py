"""Dispatch-based operational estimates, not recognized revenue or fiscal profit."""
from collections import defaultdict
from datetime import date
from fractions import Fraction
from fastapi import Request,HTTPException,Response
from accounting_periods import parse_date
from accounting_reports import sheet,xlsx,pdf
from management_budgets import canonical,hash_of
from valuation import calculate

MAX_MOVEMENTS=100000
MAX_GROUPS=10000

def register_profitability(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit')})
    app.add_api_route('/api/c/{co}/management/profitability/products',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/management/profitability/products/export',export,methods=['GET'])

def access(c,r,co):
    u=auth(c,r)
    for k in ('gestion','ventas','compras','almacen'):permit(c,u,co,k)
    return u

def rnd(v):
    return (1 if v>=0 else -1)*((2*abs(v.numerator)+v.denominator)//(2*v.denominator))

def empty():
    return {'dispatch_quantity':0,'dispatch_base_cents':0,'dispatch_tax_cents':0,'return_quantity':0,
        'fifo_known_cost':Fraction(0),'pmp_known_cost':Fraction(0),
        'fifo_unknown_quantity':0,'pmp_unknown_quantity':0,
        'fifo_known_return_cost':Fraction(0),'pmp_known_return_cost':Fraction(0),
        'fifo_unknown_return_quantity':0,'pmp_unknown_return_quantity':0}

def add_cost(g,costs,q,returned=False):
    for method,unit in zip(('fifo','pmp'),costs):
        if unit is None:g[method+('_unknown_return_quantity' if returned else '_unknown_quantity')]+=q
        else:g[method+('_known_return_cost' if returned else '_known_cost')]+=q*unit

def finish(g):
    d={k:rnd(v) if isinstance(v,Fraction) else v for k,v in g.items()}
    for m in ('fifo','pmp'):
        cost=d[m+'_known_cost'] if not d[m+'_unknown_quantity'] else None
        returned=d[m+'_known_return_cost'] if not d[m+'_unknown_return_quantity'] else None
        margin=None if cost is None else d['dispatch_base_cents']-cost
        d[m+'_cost_cents']=cost;d[m+'_returned_cost_cents']=returned;d[m+'_margin_cents']=margin
        d[m+'_margin_bp']=None if margin is None or d['dispatch_base_cents']<=0 else rnd(Fraction(margin*10000,d['dispatch_base_cents']))
    return d

def summarize(records):
    # Reconcile displayed totals exactly by adding rounded product values.
    g=empty()
    for r in records:
        for k in g:g[k]+=r[k]
    return finish(g)

def compute(c,co,start,end,batch_cut=None,warehouse_id=None,family_id=None,by_customer=False,contact_id=None):
    today=date.today().isoformat()
    start=parse_date(start if start is not None else today[:4]+'-01-01').isoformat()
    end=parse_date(end if end is not None else today).isoformat()
    if start>end:raise HTTPException(422,'Intervalo inválido')
    maximum=c.execute('SELECT COALESCE(MAX(id),0) FROM stock_batches WHERE company_id=?',(co,)).fetchone()[0]
    if batch_cut is None:batch_cut=maximum
    if type(batch_cut) is not int or not 0<=batch_cut<=maximum:raise HTTPException(422,'Corte de lotes inválido')
    warehouses=rows(c,'SELECT id,code,name FROM warehouses WHERE company_id=? ORDER BY code',(co,))
    families=rows(c,'SELECT id,code,name FROM product_families WHERE company_id=? ORDER BY code',(co,))
    if warehouse_id is not None and warehouse_id not in {v['id'] for v in warehouses}:raise HTTPException(404,'Almacén fuera de ámbito')
    if family_id is not None and family_id!=0 and family_id not in {v['id'] for v in families}:raise HTTPException(404,'Familia fuera de ámbito')
    products={p['id']:p for p in rows(c,"""SELECT p.id,p.sku,p.name,pc.family_id,f.name family_name FROM products p
      LEFT JOIN product_classifications pc ON pc.product_id=p.id AND pc.company_id=p.company_id
      LEFT JOIN product_families f ON f.id=pc.family_id AND f.company_id=p.company_id WHERE p.company_id=?""",(co,))}
    ms=rows(c,"""SELECT m.*,b.kind,b.source_id,b.created,rt.original_movement_id FROM stock_movements m
      JOIN stock_batches b ON b.id=m.batch_id AND b.company_id=m.company_id
      LEFT JOIN stock_returns rt ON rt.batch_id=b.id AND rt.company_id=b.company_id AND b.kind='devolucion_cliente'
      WHERE m.company_id=? AND b.id<=? ORDER BY m.id LIMIT ?""",(co,batch_cut,MAX_MOVEMENTS+1))
    if len(ms)>MAX_MOVEMENTS:raise HTTPException(422,'Histórico superior a 100000 movimientos; informe no disponible')
    warehouse_ids={w['id'] for w in warehouses}
    if any(m['product_id'] not in products or m['warehouse_id'] not in warehouse_ids for m in ms):raise HTTPException(503,'Movimiento fuera de ámbito')
    try:_,outgoing=calculate(ms,include_outgoing=True)
    except (ValueError,KeyError,ZeroDivisionError):raise HTTPException(409,'Histórico incompatible con la valoración')
    all_by_id={m['id']:m for m in ms}
    by_batch=defaultdict(list)
    for m in ms:by_batch[m['batch_id']].append(m)
    groups=defaultdict(empty);dispatches=defaultdict(list)
    customers={v['id']:v for v in rows(c,"SELECT id,name FROM contacts WHERE company_id=? AND kind='cliente' ORDER BY name,id",(co,))} if by_customer else {}
    if by_customer and contact_id is not None and contact_id not in customers:raise HTTPException(404,'Cliente fuera de ámbito')
    doc_cache={}
    def document(i):
        if i not in doc_cache:doc_cache[i]=one(c,"SELECT id,contact_id FROM documents WHERE company_id=? AND id=? AND kind='albaran'",(co,i))
        d=doc_cache[i]
        if by_customer and d['contact_id'] not in customers:raise HTTPException(503,'Cliente de expedición incompatible')
        return d
    def group_for(m,doc):return doc['contact_id'] if by_customer else m['product_id']
    def selected_customer(doc):return not by_customer or contact_id is None or doc['contact_id']==contact_id
    def included(m):
        p=products[m['product_id']]
        return start<=m['created'][:10]<=end and (warehouse_id is None or m['warehouse_id']==warehouse_id) and (family_id is None or (p['family_id'] or 0)==family_id)
    for m in ms:
        if not included(m):continue
        if m['kind']=='expedicion':
            if m['quantity']>=0:raise HTTPException(503,'Expedición incoherente')
            dispatches[m['batch_id']].append(m)
        elif m['kind']=='devolucion_cliente':
            origin=all_by_id.get(m['original_movement_id'])
            if m['quantity']<=0 or not origin or origin['kind']!='expedicion' or origin['product_id']!=m['product_id'] or origin['warehouse_id']!=m['warehouse_id']:raise HTTPException(503,'Devolución incoherente')
            doc=document(origin['source_id'])
            if not selected_customer(doc):continue
            g=groups[group_for(m,doc)];g['return_quantity']+=m['quantity']
            add_cost(g,outgoing[origin['id']],m['quantity'],True)
    # Match the entire dispatch, including repeated product lines, before filtering.
    for bid,selected in dispatches.items():
        doc=document(selected[0]['source_id'])
        if not selected_customer(doc):continue
        lines=rows(c,'SELECT product_id,quantity,base,tax_amount FROM lines WHERE document_id=?',(doc['id'],))
        by_product=defaultdict(lambda:[0,0,0]);physical=defaultdict(int)
        for l in lines:
            if l['product_id'] not in products or l['quantity']<=0:raise HTTPException(503,'Línea comercial incompatible')
            for n,k in enumerate(('quantity','base','tax_amount')):by_product[l['product_id']][n]+=l[k]
        if len({m['warehouse_id'] for m in by_batch[bid]})!=1:raise HTTPException(503,'Expedición con almacenes incompatibles')
        for m in by_batch[bid]:
            if m['quantity']>=0 or m['source_id']!=doc['id']:raise HTTPException(503,'Origen de expedición incompatible')
            physical[m['product_id']]+=-m['quantity']
        if dict(physical)!={k:v[0] for k,v in by_product.items()}:raise HTTPException(503,'Albarán y expedición no conciliados')
        seen=set()
        for m in selected:
            p=m['product_id'];g=groups[group_for(m,doc)];g['dispatch_quantity']+=-m['quantity']
            if p not in seen:
                g['dispatch_base_cents']+=by_product[p][1];g['dispatch_tax_cents']+=by_product[p][2];seen.add(p)
            add_cost(g,outgoing[m['id']],-m['quantity'])
    if len(groups)>MAX_GROUPS:raise HTTPException(422,'Demasiados productos')
    if by_customer:
        result=[{'contact_id':p,'name':customers[p]['name'],**finish(g)} for p,g in groups.items()]
        result.sort(key=lambda v:(v['name'],v['contact_id']))
        return {'start':start,'end':end,'batch_cut':batch_cut,'latest_batch':maximum,'rows':result,'totals':summarize(result),'customers':list(customers.values()),'contact_id':contact_id,'warehouse_id':warehouse_id,'warehouses':warehouses,'scope':'dispatch_created_utc','currency':'EUR'}
    result=[{'product_id':p,**products[p],**finish(g)} for p,g in groups.items()]
    result.sort(key=lambda v:(v['sku'],v['product_id']))
    by_family=defaultdict(list)
    for v in result:by_family[v['family_id']].append(v)
    family_rows=[{'family_id':k,'name':vs[0]['family_name'] or 'Sin familia',**summarize(vs)} for k,vs in by_family.items()]
    return {'start':start,'end':end,'batch_cut':batch_cut,'latest_batch':maximum,'warehouse_id':warehouse_id,'family_id':family_id,
        'warehouses':warehouses,'families':families,'rows':result,'family_totals':family_rows,'totals':summarize(result),
        'scope':'dispatch_created_utc','currency':'EUR','note':'Margen operativo de expediciones, no ingresos devengados ni beneficio contable. Devoluciones físicas separadas; clasificación actual. Costes desconocidos no se sustituyen por cero.'}

def detail(co:int,r:Request,start:str|None=None,end:str|None=None,batch_cut:int|None=None,warehouse_id:int|None=None,family_id:int|None=None,offset:int=0):
    if offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=compute(c,co,start,end,batch_cut,warehouse_id,family_id)
        d['row_count']=len(d['rows']);d['rows']=d['rows'][offset:offset+100];d['offset']=offset;return d

def export(co:int,r:Request,format:str,start:str|None=None,end:str|None=None,batch_cut:int|None=None,warehouse_id:int|None=None,family_id:int|None=None):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=compute(c,co,start,end,batch_cut,warehouse_id,family_id)
        company=one(c,'SELECT name FROM companies WHERE id=?',(co,))
        meta={'informe':'Margen operativo de expediciones','empresa':company['name'],'ejercicio':d['start']+' / '+d['end'],
              'corte_lotes':d['batch_cut'],'almacen':warehouse_id if warehouse_id is not None else 'Todos','familia':family_id if family_id is not None else 'Todas',
              'alcance':d['note'],'huella_datos':hash_of(canonical(d))}
    heads=['Cantidad expedida','Base (EUR)','Impuesto (EUR)','Coste FIFO (EUR)','Margen FIFO (EUR)','Cantidad FIFO desconocida','Coste PMP (EUR)','Margen PMP (EUR)','Cantidad PMP desconocida','Cantidad devuelta','Coste retornado FIFO (EUR)','Coste retornado PMP (EUR)']
    def vals(v):
        return [v['dispatch_quantity']/1000,v['dispatch_base_cents'],v['dispatch_tax_cents'],v['fifo_cost_cents'],v['fifo_margin_cents'],v['fifo_unknown_quantity']/1000,
                v['pmp_cost_cents'],v['pmp_margin_cents'],v['pmp_unknown_quantity']/1000,v['return_quantity']/1000,v['fifo_returned_cost_cents'],v['pmp_returned_cost_cents']]
    docs=[sheet('Resumen',heads,[vals(d['totals'])]),sheet('Productos',['Referencia','Artículo']+heads,[[v['sku'],v['name']]+vals(v) for v in d['rows']]),
          sheet('Familias',['Familia']+heads,[[v['name']]+vals(v) for v in d['family_totals']])]
    raw=xlsx(meta,docs) if format=='xlsx' else pdf(meta,docs,footer='ERP360 · Estimación logística, no resultado contable')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co);audit(c,u,co,'management.profitability.export',meta['huella_datos'])
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
        headers={'Content-Disposition':f'attachment; filename="ERP360-margen-productos.{format}"','Cache-Control':'no-store'})
