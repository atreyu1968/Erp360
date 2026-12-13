"""Operation-level margin estimates from actual warehouse movements and posted external invoices."""
from collections import defaultdict
from datetime import date
from fractions import Fraction
from fastapi import HTTPException
from valuation import calculate
from management_profitability import rnd,MAX_MOVEMENTS
from treasury_portfolio import verified
from accounting_documents import read_doc

def register_margin(g):
    globals().update({k:g[k] for k in ('rows',)})

def summarize_costs(movements,outgoing,returns):
    result={}
    for method,n in (('fifo',0),('pmp',1)):
        cost=Fraction(0);back=Fraction(0);unknown=0;unknown_back=0
        for m in movements:
            qty=-m['quantity'];ret=returns.get(m['id'],0);unit=outgoing[m['id']][n]
            if unit is None:unknown+=qty;unknown_back+=ret
            else:cost+=qty*unit;back+=ret*unit
        result[method]={'dispatch_cost_cents':None if unknown else rnd(cost),
            'return_cost_cents':None if unknown_back else rnd(back),
            'net_cost_cents':None if unknown else rnd(cost-back),
            'unknown_quantity':unknown,'unknown_return_quantity':unknown_back,
            'margin_cents':None,'margin_bp':None}
    return result

def valuation_context(c,co):
    ms=rows(c,"""SELECT m.*,b.kind,b.source_id,rt.original_movement_id FROM stock_movements m
        JOIN stock_batches b ON b.id=m.batch_id AND b.company_id=m.company_id
        LEFT JOIN stock_returns rt ON rt.batch_id=b.id AND rt.company_id=b.company_id AND b.kind='devolucion_cliente'
        WHERE m.company_id=? ORDER BY m.id LIMIT ?""",(co,MAX_MOVEMENTS+1))
    if len(ms)>MAX_MOVEMENTS:return {'state':'limite_historico'}
    try:_,outgoing=calculate(ms,include_outgoing=True)
    except (ValueError,KeyError,ZeroDivisionError):return {'state':'valoracion_incoherente'}
    batches=defaultdict(list);returns=defaultdict(list)
    for m in ms:
        batches[m['batch_id']].append(m)
        if m['kind']=='devolucion_cliente':returns[m['original_movement_id']].append(m)
    return {'batches':batches,'outgoing':outgoing,'returns':returns}

def margin(c,co,docs,finance,context=None):
    result={'state':'sin_expedicion','dispatch_base_cents':None,'posted_base_cents':None,
            'returned_quantity':0,'methods':None,
            'note':'Margen bruto orientativo por valoración logística, no beneficio contable ni ROI. No incluye costes indirectos, servicios, campañas ni impuestos sobre beneficios.'}
    delivery=next((x for x in docs if x['kind']=='albaran'),None)
    if not delivery:return result
    batch=c.execute("SELECT id FROM stock_batches WHERE company_id=? AND kind='expedicion' AND source_id=?",(co,delivery['id'])).fetchone()
    if not batch:return result
    ctx=valuation_context(c,co) if context is None else context
    if 'state' in ctx:return {**result,'state':ctx['state']}
    selected=ctx['batches'].get(batch['id'],[])
    if not selected or any(m['quantity']>=0 for m in selected):return {**result,'state':'expedicion_incoherente'}
    expected=defaultdict(int);actual=defaultdict(int);bases=defaultdict(int)
    for l in rows(c,'SELECT product_id,quantity,base FROM lines WHERE document_id=?',(delivery['id'],)):
        expected[l['product_id']]+=l['quantity'];bases[l['product_id']]+=l['base']
    for m in selected:actual[m['product_id']]+=-m['quantity']
    if dict(expected)!=dict(actual):return {**result,'state':'expedicion_incoherente'}
    outgoing=ctx['outgoing']
    selected_by_id={m['id']:m for m in selected}
    returns=defaultdict(int)
    for original_id in selected_by_id:
        for m in ctx['returns'].get(original_id,[]):
            original=selected_by_id[m['original_movement_id']]
            if m['quantity']<=0 or m['product_id']!=original['product_id'] or m['warehouse_id']!=original['warehouse_id']:
                return {**result,'state':'devolucion_incoherente'}
            returns[original['id']]+=m['quantity']
            if returns[original['id']]>-original['quantity']:return {**result,'state':'devolucion_incoherente'}
    result.update(state='sin_factura_contabilizada',dispatch_base_cents=sum(bases.values()),
                  returned_quantity=sum(returns.values()),methods=summarize_costs(selected,outgoing,returns))
    if not finance or finance['state']!='contabilizada' or not finance['external']:return result
    e=finance['external']
    if e['shared']:return {**result,'state':'factura_agrupada'}
    if e['entry_date']>date.today().isoformat():return {**result,'state':'asiento_fecha_posterior'}
    try:
        _,s=read_doc(c,co,e['id'])
        verified(c,co,e['id'])
    except HTTPException as exc:
        if exc.status_code not in (404,409,422):raise
        return {**result,'state':'asiento_por_revisar'}
    result['posted_base_cents']=s['base']
    invoice_bases=defaultdict(int)
    for l in s['lines']:invoice_bases[l['product_id']]+=l['base']
    if dict(invoice_bases)!=dict(bases):return {**result,'state':'factura_no_conciliada'}
    # Physical returns are not credit notes. Withhold margin rather than assume a fiscal adjustment.
    if returns:return {**result,'state':'devolucion_pendiente_conciliar'}
    result['state']='margen_disponible'
    for m in result['methods'].values():
        if m['dispatch_cost_cents'] is not None:
            m['margin_cents']=s['base']-m['dispatch_cost_cents']
            m['margin_bp']=rnd(Fraction(m['margin_cents']*10000,s['base'])) if s['base'] else None
    if all(m['margin_cents'] is None for m in result['methods'].values()):result['state']='coste_desconocido'
    return result
