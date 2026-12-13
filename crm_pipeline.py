"""Read-only board using the current immutable opportunity revision."""
from datetime import date
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from crm_opportunities import access,origin,weighted,STAGES,OPEN

from crm_acl import filter_sql

PAGE=25

def register_pipeline(g):
    globals().update({k:g[k] for k in ('app','db','rows')})
    app.add_api_route('/api/c/{co}/crm/pipeline',board,methods=['GET'])

def board(co:int,r:Request,q:str='',start:str|None=None,end:str|None=None,overdue:bool=False,
          offset_deteccion:int=0,offset_propuesta:int=0,offset_negociacion:int=0,offset_ganada:int=0,offset_perdida:int=0):
    if len(q)>150:raise HTTPException(422,'Búsqueda demasiado larga')
    a=parse_date(start).isoformat() if start is not None else None
    b=parse_date(end).isoformat() if end is not None else None
    if a and b and a>b:raise HTTPException(422,'Intervalo inválido')
    offsets=dict(zip(STAGES,(offset_deteccion,offset_propuesta,offset_negociacion,offset_ganada,offset_perdida)))
    if any(v<0 or v>10000 or v%PAGE for v in offsets.values()):raise HTTPException(422,'Página inválida')
    today=date.today().isoformat()
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co)
        sql=""" FROM crm_opportunities o JOIN crm_opportunity_events e ON e.company_id=o.company_id AND e.opportunity_id=o.id
          AND e.revision=(SELECT MAX(x.revision) FROM crm_opportunity_events x WHERE x.company_id=o.company_id AND x.opportunity_id=o.id)
          WHERE o.company_id=?"""
        args=[co];extra,params=filter_sql(c,u,co,'o.id');sql+=extra;args+=params
        if q.strip():sql+=' AND instr(lower(e.title),lower(?))>0';args.append(q.strip())
        if a:sql+=' AND e.expected_close>=?';args.append(a)
        if b:sql+=' AND e.expected_close<=?';args.append(b)
        if overdue:sql+=" AND e.stage IN ('deteccion','propuesta','negociacion') AND e.expected_close<?";args.append(today)
        columns=[]
        for stage in STAGES:
            scope=sql+' AND e.stage=?';p=[*args,stage]
            t=c.execute("SELECT COUNT(*) n,COALESCE(SUM(e.amount_cents),0) amount,COALESCE(SUM((e.amount_cents*e.probability_bp+5000)/10000),0) weighted,COALESCE(SUM(CASE WHEN e.stage IN ('deteccion','propuesta','negociacion') AND e.expected_close<? THEN 1 ELSE 0 END),0) late"+scope,[today,*p]).fetchone()
            offset=min(offsets[stage],max(0,(t['n']-1)//PAGE*PAGE))
            items=[]
            for v in rows(c,'SELECT o.id,o.prospect_id,o.contact_id,e.revision,e.title,e.amount_cents,e.probability_bp,e.expected_close,e.stage,e.closed_date'+scope+' ORDER BY e.expected_close,o.id LIMIT ? OFFSET ?',p+[PAGE,offset]):
                items.append({**v,'origin':origin(c,co,v['prospect_id'],v['contact_id']),
                    'weighted_cents':weighted(v['amount_cents'],v['probability_bp']),'overdue':stage in OPEN and v['expected_close']<today})
            columns.append({'stage':stage,'count':t['n'],'amount_cents':t['amount'],'weighted_cents':t['weighted'],
                'overdue_count':t['late'],'offset':offset,'items':items})
        opened=[v for v in columns if v['stage'] in OPEN]
        return {'columns':columns,'page_size':PAGE,'today':today,
            'open_count':sum(v['count'] for v in opened),'open_amount_cents':sum(v['amount_cents'] for v in opened),
            'open_weighted_cents':sum(v['weighted_cents'] for v in opened),'overdue_count':sum(v['overdue_count'] for v in opened),
            'note':'Totales de la selección completa, no solo tarjetas visibles. Fecha prevista de cierre, incluso en operaciones cerradas. Estimaciones sin impuestos, no ventas ni ingresos.'}
