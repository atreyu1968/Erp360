"""Customer management report. Commercial period and portfolio reference are separate."""
from datetime import date
from collections import defaultdict
from fastapi import Request,HTTPException,Response
from accounting_periods import parse_date
from accounting_reports import sheet,xlsx,pdf
from management_budgets import canonical,hash_of
from management_profitability import compute as commercial,access as commercial_access,finish,empty
from management_variances import ratio
from treasury_portfolio import unmatched,record

BUCKETS=('sin_fecha','no_vencido','1_30','31_60','61_90','mas_90')

def register_customers(g):
    globals().update({k:g[k] for k in ('app','db','permit','rows','one','audit')})
    app.add_api_route('/api/c/{co}/management/profitability/customers',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/management/profitability/customers/export',export,methods=['GET'])

def access(c,r,co):
    u=commercial_access(c,r,co)
    for k in ('contabilidad','tesoreria','clientes'):permit(c,u,co,k)
    return u

def empty_credit():
    return {'documents':0,'documented_cents':0,'confirmed_paid_cents':0,'confirmed_pending_cents':0,
        'unconfirmed_amount_cents':0,'unconfirmed_documents':0,'reversed_amount_cents':0,
        'aging':{k:0 for k in BUCKETS},'unallocated_movements':0}

def credit_metrics(c,co,day,contact_id):
    args=[co,day]
    where="d.company_id=? AND d.direction='venta' AND j.status='contabilizado' AND j.entry_date<=?"
    if contact_id is not None:where+=' AND d.contact_id=?';args.append(contact_id)
    ids=rows(c,"""SELECT d.id FROM accounting_external_documents d JOIN accounting_document_postings p ON p.company_id=d.company_id AND p.document_id=d.id
      JOIN journal_entries j ON j.id=p.entry_id AND j.company_id=d.company_id WHERE """+where+' ORDER BY d.id LIMIT 2001',args)
    if len(ids)>2000:raise HTTPException(422,'Más de 2000 documentos de cartera; selecciona un cliente')
    unknown=unmatched(c,co,day);groups=defaultdict(empty_credit);seen=set()
    for x in ids:
        v=record(c,co,x['id'],day,unknown);g=groups[v['contact_id']]
        g['documents']+=1
        if v['state']=='revertido':g['reversed_amount_cents']+=v['amount'];continue
        g['documented_cents']+=v['amount']
        if v['state']!='confirmado':
            g['unconfirmed_amount_cents']+=v['amount'];g['unconfirmed_documents']+=1
        else:
            g['confirmed_paid_cents']+=v['paid'];g['confirmed_pending_cents']+=v['pending']
            for part in v['installments']:
                g['aging'][part['bucket']]+=part['pending']
        key=(v['contact_id'],v['account_id'])
        if key not in seen:
            seen.add(key);g['unallocated_movements']+=v['unallocated_movements']
    # Unmatched movements without a posted invoice also deserve attention.
    for link in c.execute("""SELECT m.contact_id,m.account_id FROM accounting_contact_links m
      JOIN contacts t ON t.id=m.contact_id AND t.company_id=m.company_id
      WHERE m.company_id=? AND t.kind='cliente'""",(co,)):
        if contact_id is not None and link['contact_id']!=contact_id:continue
        key=(link['contact_id'],link['account_id'])
        if key not in seen and link['account_id'] in unknown:
            seen.add(key);groups[link['contact_id']]['unallocated_movements']+=unknown[link['account_id']]['movement_count']
    return groups

def add_credit(rows):
    t=empty_credit()
    for v in rows:
        for k in t:
            if k=='aging':
                for b in BUCKETS:t[k][b]+=v[k][b]
            else:t[k]+=v[k]
    return complete_credit(t)

def complete_credit(g):
    g={**g}
    if sum(g['aging'].values())!=g['confirmed_pending_cents'] or g['confirmed_paid_cents']+g['confirmed_pending_cents']+g['unconfirmed_amount_cents']!=g['documented_cents']:
        raise HTTPException(503,'Cartera no conciliada')
    g['overdue_cents']=sum(g['aging'][b] for b in BUCKETS[2:])
    g['needs_review']=bool(g['unconfirmed_documents'] or g['unallocated_movements'])
    return g

def compute(c,co,start,end,batch_cut,as_at,contact_id):
    day=parse_date(as_at if as_at is not None else date.today().isoformat()).isoformat()
    d=commercial(c,co,start,end,batch_cut,by_customer=True,contact_id=contact_id)
    groups=credit_metrics(c,co,day,contact_id)
    names={v['id']:v['name'] for v in d['customers']}
    active={v['contact_id']:v for v in d['rows']}
    if any(i not in names for i in groups):raise HTTPException(503,'Cliente de cartera incompatible')
    result=[]
    for i in sorted(active.keys()|groups.keys(),key=lambda i:(names[i],i)):
        g=complete_credit(groups.get(i,empty_credit()))
        v=active.get(i,{'contact_id':i,'name':names[i],**finish(empty())})
        result.append({**v,'credit':g})
    if len(result)>10000:raise HTTPException(422,'Demasiados clientes; selecciona un cliente')
    credit=add_credit([v['credit'] for v in result])
    for v in result:
        v['commercial_share_bp']=ratio(v['dispatch_base_cents'],d['totals']['dispatch_base_cents'])
        v['pending_share_bp']=ratio(v['credit']['confirmed_pending_cents'],credit['confirmed_pending_cents'])
    result.sort(key=lambda v:(-v['dispatch_base_cents'],-v['credit']['confirmed_pending_cents'],v['contact_id']))
    return {'start':d['start'],'end':d['end'],'batch_cut':d['batch_cut'],'latest_batch':d['latest_batch'],
        'as_at':day,'contact_id':contact_id,'customers':d['customers'],'rows':result,'totals':d['totals'],'credit_totals':credit,
        'currency':'EUR','note':'Margen operativo de expediciones, no beneficio contable. Cartera de facturas externas contabilizadas hasta la fecha de referencia, con admisiones y vencimientos actuales. No es una reconstrucción histórica completa. Pendiente confirmado no incluye importes por revisar. Devoluciones físicas separadas; sin valoración crediticia automática.'}

def detail(co:int,r:Request,start:str|None=None,end:str|None=None,batch_cut:int|None=None,as_at:str|None=None,contact_id:int|None=None,offset:int=0):
    if offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=compute(c,co,start,end,batch_cut,as_at,contact_id)
        d['row_count']=len(d['rows']);d['rows']=d['rows'][offset:offset+100];d['offset']=offset;return d

def export(co:int,r:Request,format:str,start:str|None=None,end:str|None=None,batch_cut:int|None=None,as_at:str|None=None,contact_id:int|None=None):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=compute(c,co,start,end,batch_cut,as_at,contact_id)
        company=one(c,'SELECT name FROM companies WHERE id=?',(co,))
        meta={'informe':'Rentabilidad operativa y cartera de clientes','empresa':company['name'],'ejercicio':d['start']+' / '+d['end'],
            'fecha_cartera':d['as_at'],'corte_lotes':d['batch_cut'],'cliente_id':contact_id if contact_id is not None else 'Todos',
            'alcance':d['note'],'huella_datos':hash_of(canonical(d))}
    heads=['Base expedida (EUR)','Coste FIFO (EUR)','Margen FIFO (EUR)','Coste PMP (EUR)','Margen PMP (EUR)','Cantidad devuelta','Coste retornado FIFO (EUR)','Coste retornado PMP (EUR)']
    def commercial_vals(v):return [v[k] for k in ('dispatch_base_cents','fifo_cost_cents','fifo_margin_cents','pmp_cost_cents','pmp_margin_cents')]+[v['return_quantity']/1000,v['fifo_returned_cost_cents'],v['pmp_returned_cost_cents']]
    cheads=['Documentado (EUR)','Cobrado confirmado (EUR)','Pendiente confirmado (EUR)','Vencido confirmado (EUR)','Importe por revisar (EUR)','Revertido (EUR)','Movimientos sin asignar']
    def credit_vals(v):return [v[k] for k in ('documented_cents','confirmed_paid_cents','confirmed_pending_cents','overdue_cents','unconfirmed_amount_cents','reversed_amount_cents','unallocated_movements')]
    aging_headers=['Sin fecha (EUR)','No vencido (EUR)','1-30 días (EUR)','31-60 días (EUR)','61-90 días (EUR)','Más de 90 días (EUR)']
    docs=[sheet('Resumen comercial',heads,[commercial_vals(d['totals'])]),sheet('Márgenes',['Cliente']+heads,[[v['name']]+commercial_vals(v) for v in d['rows']]),
        sheet('Resumen cartera',cheads,[credit_vals(d['credit_totals'])]),sheet('Cartera',['Cliente']+cheads,[[v['name']]+credit_vals(v['credit']) for v in d['rows']]),
        sheet('Antigüedad',['Cliente']+aging_headers,[[v['name']]+[v['credit']['aging'][b] for b in BUCKETS] for v in d['rows']])]
    raw=xlsx(meta,docs) if format=='xlsx' else pdf(meta,docs,footer='ERP360 · Informe interno de gestión · EUR')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co);audit(c,u,co,'management.customers.export',meta['huella_datos'])
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
        headers={'Content-Disposition':f'attachment; filename="ERP360-clientes.{format}"','Cache-Control':'no-store'})
