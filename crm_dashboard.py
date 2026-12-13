"""Read-only commercial executive dashboard: current pipeline and period closures."""
from datetime import date,timedelta
from fastapi import Request,HTTPException,Response
from accounting_reports import sheet,xlsx,pdf
from crm_forecast_snapshots import canonical,digest
from accounting_periods import parse_date
from crm_opportunities import access,weighted,OPEN,STAGES
from crm_acl import require_global
from crm_teams import bulk_assignments,team

LIMIT=20000
DIMENSIONS=('team','owner','center')

def register_crm_dashboard(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    app.add_api_route('/api/c/{co}/crm/dashboard',report,methods=['GET'])
    app.add_api_route('/api/c/{co}/crm/dashboard/export',export,methods=['GET'])
    app.add_api_route('/api/c/{co}/crm/dashboard/integrated',integrated,methods=['GET'])
    app.add_api_route('/api/c/{co}/crm/dashboard/integrated/export',integrated_export,methods=['GET'])

def bucket():
    return dict(open_count=0,open_cents=0,weighted_cents=0,overdue_count=0,overdue_cents=0,
                won_count=0,won_cents=0,lost_count=0,lost_cents=0)

def add(b,v,today):
    stage=v['stage'];amount=v['amount_cents']
    if stage in OPEN:
        b['open_count']+=1;b['open_cents']+=amount;b['weighted_cents']+=weighted(amount,v['probability_bp'])
        if v['expected_close']<today:
            b['overdue_count']+=1;b['overdue_cents']+=amount
    else:
        k='won' if stage=='ganada' else 'lost'
        b[k+'_count']+=1;b[k+'_cents']+=amount

def finish(b):
    n=b['won_count']+b['lost_count']
    return {**b,'closed_count':n,'win_rate_bp':(b['won_count']*10000+n//2)//n if n else None}

def completion(actual,target):
    return (actual*10000+target//2)//target if target else None

def goal_progress(c,co,month,scope,teams,users):
    owner_filter='g.owner_key=0' if scope=='team' else 'g.owner_key>0'
    plans=rows(c,"""SELECT g.team_id,g.owner_key,g.target_count,g.target_cents,g.revision
      FROM crm_goal_events g WHERE g.company_id=? AND g.month=? AND """+owner_filter+"""
      AND g.revision=(SELECT MAX(x.revision) FROM crm_goal_events x WHERE x.company_id=g.company_id
      AND x.team_id=g.team_id AND x.owner_key=g.owner_key AND x.month=g.month)
      ORDER BY g.team_id,g.owner_key LIMIT ?""",(co,month,LIMIT+1))
    if len(plans)>LIMIT:raise HTTPException(422,'Demasiados objetivos para el informe')
    wins=rows(c,"""SELECT a.team_id,a.owner_id,COUNT(*) n,SUM(e.amount_cents) cents
      FROM crm_opportunity_events e JOIN crm_assignment_events a ON a.company_id=e.company_id AND a.opportunity_id=e.opportunity_id
      AND a.revision=(SELECT MAX(x.revision) FROM crm_assignment_events x WHERE x.company_id=a.company_id AND x.opportunity_id=a.opportunity_id)
      WHERE e.company_id=? AND e.stage='ganada' AND substr(e.closed_date,1,7)=? AND a.team_id IS NOT NULL
      GROUP BY a.team_id,a.owner_id""",(co,month))
    actual={}
    for w in wins:
        key=(w['team_id'],0 if scope=='team' else w['owner_id'])
        n,v=actual.get(key,(0,0));actual[key]=(n+w['n'],v+w['cents'])
    records=[];total=dict(target_count=0,target_cents=0,actual_count=0,actual_cents=0)
    for p in plans:
        key=(p['team_id'],p['owner_key'])
        n,v=actual.get(key,(0,0))
        item={**p,'team_name':teams[p['team_id']]['name'],'owner_name':users.get(p['owner_key'],'Usuario no vigente') if p['owner_key'] else None,
              'actual_count':n,'actual_cents':v,'count_bp':completion(n,p['target_count']),'amount_bp':completion(v,p['target_cents'])}
        total['target_count']+=p['target_count'];total['target_cents']+=p['target_cents']
        if p['target_count']>0:total['actual_count']+=n
        if p['target_cents']>0:total['actual_cents']+=v
        records.append(item)
    return {'month':month,'scope':scope,'items':records,'totals':{**total,
        'count_bp':completion(total['actual_count'],total['target_count']),
        'amount_bp':completion(total['actual_cents'],total['target_cents'])},
        'note':'Objetivos declarados del mes completo; cierres CRM por última asignación registrada (no necesariamente vigente), solo grupos con objetivo positivo para cada indicador agregado (operaciones o importe). En el detalle se muestran todos los cierres de cada grupo. No se combinan objetivos de equipo e individuales; no representa ventas facturadas ni ingresos contables.'}

def build(c,co,start=None,end=None,group_by='team',goal_month=None,goal_scope='team'):
    today=date.today()
    a=parse_date(start) if start is not None else today.replace(day=1)
    z=parse_date(end) if end is not None else today
    if group_by not in DIMENSIONS or a>z or z>today or (z-a).days>365:
        raise HTTPException(422,'Intervalo de cierres (máximo 366 días, sin fechas futuras) o agrupación inválida')
    from crm_teams import validate_month
    month=validate_month(goal_month if goal_month is not None else today.isoformat()[:7])
    if month>today.isoformat()[:7] or goal_scope not in ('team','owner'):
        raise HTTPException(422,'Mes de objetivos o ámbito inválido')
    day=today.isoformat();first=a.isoformat();last=z.isoformat()
    data=rows(c,"""SELECT o.id,e.stage,e.title,e.amount_cents,e.probability_bp,e.expected_close,e.closed_date
        FROM crm_opportunities o JOIN crm_opportunity_events e ON e.company_id=o.company_id AND e.opportunity_id=o.id
        AND e.revision=(SELECT MAX(x.revision) FROM crm_opportunity_events x WHERE x.company_id=e.company_id AND x.opportunity_id=e.opportunity_id)
        WHERE o.company_id=? AND (e.stage IN ('deteccion','propuesta','negociacion') OR e.closed_date BETWEEN ? AND ?)
        ORDER BY o.id LIMIT ?""",(co,first,last,LIMIT+1))
    if len(data)>LIMIT:raise HTTPException(422,'Demasiadas oportunidades para el cuadro de mando')
    teams={v['id']:team(c,co,v['id']) for v in rows(c,'SELECT id FROM crm_teams WHERE company_id=?',(co,))}
    labels={'team':{i:v['name'] for i,v in teams.items()},
            'owner':{v['id']:v['email'] for v in rows(c,'SELECT u.id,u.email FROM users u JOIN memberships m ON m.user_id=u.id WHERE m.company_id=?',(co,))},
            'center':{v['id']:v['name'] for v in rows(c,'SELECT id,name FROM centers WHERE company_id=?',(co,))}}
    groups={};total=bucket();monthly={};priorities=[];stages={k:0 for k in STAGES}
    cursor=a.replace(day=1)
    while cursor<=z:
        monthly[cursor.isoformat()[:7]]=bucket()
        cursor=(cursor.replace(day=28)+timedelta(days=4)).replace(day=1)
    assignments=bulk_assignments(c,co,(v['id'] for v in data),teams)
    for v in data:
        assignment=assignments[v['id']]
        tid=assignment['team_id'] if assignment['effective'] else None
        owner=assignment['owner_id'] if assignment['effective'] else None
        center=teams[tid]['center_id'] if tid is not None else None
        key={'team':tid,'owner':owner,'center':center}[group_by]
        g=groups.setdefault(key,bucket())
        add(g,v,day);add(total,v,day);stages[v['stage']]+=1
        if v['stage'] in OPEN:
            if v['expected_close']<=(today+timedelta(days=7)).isoformat():
                priorities.append({'id':v['id'],'title':v['title'],'expected_close':v['expected_close'],
                  'amount_cents':v['amount_cents'],'weighted_cents':weighted(v['amount_cents'],v['probability_bp']),
                  'overdue':v['expected_close']<day,'group':labels[group_by].get(key,'Sin asignación efectiva / general')})
        else:add(monthly[v['closed_date'][:7]],v,day)
    priorities.sort(key=lambda v:(not v['overdue'],v['expected_close'],-v['weighted_cents'],v['id']))
    return {'start':first,'end':last,'today':day,'group_by':group_by,'totals':finish(total),'stages':stages,
      'groups':[{'id':k,'label':labels[group_by].get(k,'Sin asignación efectiva / general'),**finish(v)}
         for k,v in sorted(groups.items(),key=lambda kv:(-kv[1]['open_cents'],kv[0] or 0))],
      'monthly':[{'month':k,**finish(v)} for k,v in monthly.items()],
      'priority_count':len(priorities),'priorities':priorities[:20],
      'goals':goal_progress(c,co,month,goal_scope,teams,labels['owner']),
      'note':'Cartera abierta actual, independiente del intervalo de cierres. Ganadas y perdidas por fecha real de cierre CRM. Tasa de éxito por número de cierres, no por prospectos. Agrupación según asignación efectiva actual y centro del equipo, no histórico ni centro de facturación. Prioridades: vencidas y con cierre previsto en los próximos siete días, máximo 20. Importes estimados sin impuestos; no son ingresos contables.'}

def authorize(c,r,co):
    u=access(c,r,co);require_global(c,u,co);return u

def report(co:int,r:Request,start:str|None=None,end:str|None=None,group_by:str='team',goal_month:str|None=None,goal_scope:str='team'):
    with db() as c:
        c.execute('BEGIN');authorize(c,r,co)
        return build(c,co,start,end,group_by,goal_month,goal_scope)

def percent(bp):
    return None if bp is None else bp/100

def sheets(d):
    t=d['totals'];g=d['goals'];gt=g['totals']
    heads=['Abiertas','Cartera (EUR)','Ponderada (EUR)','Vencidas','Vencidas (EUR)','Ganadas','Ganadas (EUR)','Perdidas','Perdidas (EUR)','Tasa éxito (%)']
    def vals(v):
        return [v['open_count'],v['open_cents'],v['weighted_cents'],v['overdue_count'],v['overdue_cents'],v['won_count'],v['won_cents'],v['lost_count'],v['lost_cents'],percent(v['win_rate_bp'])]
    def goalvals(v):
        return [v['target_count'],v['actual_count'],percent(v['count_bp']),v['target_cents'],v['actual_cents'],percent(v['amount_bp'])]
    gh=['Objetivo operaciones','Ganadas','Cumplimiento operaciones (%)','Objetivo (EUR)','Ganadas (EUR)','Cumplimiento importe (%)']
    return [sheet('Resumen',heads,[vals(t)]),
        sheet('Comparativa',['Grupo']+heads,[[v['label'],*vals(v)] for v in d['groups']]),
        sheet('Cierres mensuales',['Mes','Ganadas','Ganadas (EUR)','Perdidas','Perdidas (EUR)','Tasa éxito (%)'],
            [[v['month'],v['won_count'],v['won_cents'],v['lost_count'],v['lost_cents'],percent(v['win_rate_bp'])] for v in d['monthly']]),
        sheet('Resumen objetivos',gh,[goalvals(gt)] if g['items'] else []),
        sheet('Objetivos',['Equipo','Comercial','Revisión']+gh,
            [[v['team_name'],v['owner_name'] or 'Equipo',v['revision'],*goalvals(v)] for v in g['items']]),
        sheet('Prioridades',['ID','Oportunidad','Fecha prevista','Grupo','Importe (EUR)','Ponderada (EUR)','Estado'],
            [[v['id'],v['title'],v['expected_close'],v['group'],v['amount_cents'],v['weighted_cents'],'Vencida' if v['overdue'] else 'Próxima'] for v in d['priorities']])]

def export(co:int,r:Request,format:str,start:str|None=None,end:str|None=None,group_by:str='team',goal_month:str|None=None,goal_scope:str='team'):
    if format not in ('pdf','xlsx'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');authorize(c,r,co)
        d=build(c,co,start,end,group_by,goal_month,goal_scope)
        meta={'informe':'Cuadro de mando comercial','empresa':one(c,'SELECT name FROM companies WHERE id=?',(co,))['name'],
            'ejercicio':d['start']+' / '+d['end'],'fecha_consulta':d['today'],'agrupación':d['group_by'],
            'mes_objetivos':d['goals']['month'],'ámbito_objetivos':d['goals']['scope'],'alcance':d['note'],
            'alcance_objetivos':d['goals']['note'],'prioridades_totales':d['priority_count'],
            'huella_informe':digest(canonical(d))}
        docs=sheets(d)
    raw=xlsx(meta,docs) if format=='xlsx' else pdf(meta,docs,footer='ERP360 · Dirección comercial · No equivale a facturación')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=authorize(c,r,co);audit(c,u,co,'crm.dashboard.export',meta['huella_informe'])
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
        headers={'Content-Disposition':f'attachment; filename="ERP360-direccion-comercial.{format}"','Cache-Control':'no-store'})

def integrated_authorize(c,r,co):
    from crm_profitability import authorize as profit_authorize
    return profit_authorize(c,r,co)

def integrated_build(c,co,start,end,group_by,goal_month,goal_scope,budget_id,revision,threshold_bp):
    from crm_profitability import build as profit_build
    from crm_forecast_reports import build_budget_compare
    if budget_id is not None and budget_id<=0 or revision is not None and (budget_id is None or revision<=0):
        raise HTTPException(422,'Selección de presupuesto inválida')
    if not 0<=threshold_bp<=10000:raise HTTPException(422,'Umbral entre 0 y 100 %')
    d=build(c,co,start,end,group_by,goal_month,goal_scope)
    # Profitability dimensions are intentionally independent of the dashboard's team dimension.
    p=profit_build(c,co,{'owner':'comercial','center':'centro','team':'cliente'}[group_by])
    for k in ('items','offset','page_size'):p.pop(k)  # Executive aggregate only.
    b=build_budget_compare(c,co,budget_id,d['goals']['month'],1,revision=revision,threshold_bp=threshold_bp) if budget_id is not None else None
    return {'dashboard':d,'profitability':p,'budget':b,'threshold_bp':threshold_bp,
      'note':'Consulta conjunta en una transacción de lectura. Cartera actual y cierres CRM del intervalo; objetivos del mes elegido; márgenes de cadenas vinculadas actuales sin filtro temporal, por centro de venta si se agrupa por centro, por cliente si se agrupa por equipo; presupuesto global del mes de objetivos si se selecciona una revisión aprobada. Magnitudes y alcances no equivalentes: no sumar ni calcular beneficio contable con estos bloques. Cobertura de margen solo sobre cadenas vinculadas, no sobre todas las ventas.'}

def integrated(co:int,r:Request,start:str|None=None,end:str|None=None,group_by:str='team',goal_month:str|None=None,goal_scope:str='team',
               budget_id:int|None=None,revision:int|None=None,threshold_bp:int=1000):
    with db() as c:
        c.execute('BEGIN');integrated_authorize(c,r,co)
        return integrated_build(c,co,start,end,group_by,goal_month,goal_scope,budget_id,revision,threshold_bp)

def profitability_sheets(p):
    def records(v):
        return [[v.get('label','Total cadenas vinculadas'),method.upper(),v['chains'],x['covered'],percent(x['coverage_bp']),
             x['base_cents'],x['cost_cents'],x['margin_cents'],percent(x['margin_bp']),'Completa' if x['complete'] else 'Parcial / no disponible']
             for method,x in v['methods'].items()]
    heads=['Grupo','Método','Cadenas','Conciliadas','Cobertura (%)','Base cubierta (EUR)','Coste (EUR)','Margen bruto (EUR)','Margen (%)','Cobertura']
    return [sheet('Rentabilidad resumen',heads,records(p['totals'])),
            sheet('Rentabilidad grupos',heads,[row for g in p['groups'] for row in records(g)]),
            sheet('Cobertura estados',['Estado','Cadenas'],[[k,v] for k,v in sorted(p['totals']['states'].items())])]

def integrated_export(co:int,r:Request,format:str,start:str|None=None,end:str|None=None,group_by:str='team',goal_month:str|None=None,goal_scope:str='team',
                      budget_id:int|None=None,revision:int|None=None,threshold_bp:int=1000):
    if format not in ('pdf','xlsx'):raise HTTPException(422,'Formato inválido')
    from crm_forecast_reports import budget_sheets
    with db() as c:
        c.execute('BEGIN');integrated_authorize(c,r,co)
        x=integrated_build(c,co,start,end,group_by,goal_month,goal_scope,budget_id,revision,threshold_bp)
        d=x['dashboard'];p=x['profitability'];b=x['budget']
        meta={'informe':'Dirección económico-comercial','empresa':one(c,'SELECT name FROM companies WHERE id=?',(co,))['name'],
            'ejercicio':d['start']+' / '+d['end'],'fecha_consulta':d['today'],'agrupación_CRM':d['group_by'],
            'mes_objetivos':d['goals']['month'],'ámbito_objetivos':d['goals']['scope'],'alcance':x['note'],
            'alcance_CRM':d['note'],'alcance_objetivos':d['goals']['note'],'alcance_margen':p['note'],
            'agrupación_margen':p['group_by'],'prioridades_totales':d['priority_count'],
            'presupuesto':b['code'] if b else 'No seleccionado','huella_informe':digest(canonical(x))}
        docs=sheets(d)+profitability_sheets(p)
        if b:
            meta.update(revisión_presupuesto=b['revision'],huella_presupuesto=b['digest'],corte_contable=b['as_of'],
              umbral_alerta_pct=b['threshold_bp']/100,alcance_presupuesto=b['note'])
            docs+=budget_sheets(b)
    raw=xlsx(meta,docs) if format=='xlsx' else pdf(meta,docs,footer='ERP360 · Dirección económico-comercial · Alcances independientes')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=integrated_authorize(c,r,co);audit(c,u,co,'crm.dashboard.integrated.export',meta['huella_informe'])
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
        headers={'Content-Disposition':f'attachment; filename="ERP360-direccion-economico-comercial.{format}"','Cache-Control':'no-store'})
