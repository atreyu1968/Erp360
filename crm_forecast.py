"""Current commercial forecast, manual probability scenarios, not recognized sales."""
from datetime import date
import re
from fastapi import Request,HTTPException
from crm_opportunities import access,weighted,OPEN
from crm_acl import require_global
from crm_teams import bulk_assignments,team

MAX_ROWS=20000

def register_forecast(g):
    globals().update({k:g[k] for k in ('app','db','rows')})
    app.add_api_route('/api/c/{co}/crm/forecast',forecast,methods=['GET'])

def month_index(value):
    if not isinstance(value,str) or not re.fullmatch(r'20[0-9]{2}-(0[1-9]|1[0-2])',value):
        raise HTTPException(422,'Mes inválido')
    return int(value[:4])*12+int(value[5:])-1

def month_name(n):
    return f'{n//12:04d}-{n%12+1:02d}'

def blank():
    return dict(open_count=0,open_cents=0,pessimistic_cents=0,base_cents=0,optimistic_cents=0,
                won_count=0,won_cents=0,lost_count=0,lost_cents=0,target_count=0,target_cents=0,goal_count=0)

def add_open(bucket,v,down,up):
    a=v['amount_cents'];p=v['probability_bp']
    bucket['open_count']+=1;bucket['open_cents']+=a
    bucket['pessimistic_cents']+=weighted(a,max(0,p-down))
    bucket['base_cents']+=weighted(a,p)
    bucket['optimistic_cents']+=weighted(a,min(10000,p+up))

def finish(bucket):
    b=dict(bucket)
    for k in ('pessimistic','base','optimistic'):
        b[k+'_projection_cents']=b['won_cents']+b[k+'_cents']
    b['base_gap_cents']=b['base_projection_cents']-b['target_cents'] if b['goal_count'] else None
    b['won_gap_cents']=b['won_cents']-b['target_cents'] if b['goal_count'] else None
    return b

def build(c,co,start=None,months=12,down_bp=1500,up_bp=1500,team_id=None,owner_id=None,include_cohort=False):
    today=date.today().isoformat()
    start=start if start is not None else today[:7]
    n=month_index(start)
    if any(type(x) is not int for x in (months,down_bp,up_bp)) or not 1<=months<=24 or not 0<=down_bp<=10000 or not 0<=up_bp<=10000 or n+months>2100*12:
        raise HTTPException(422,'Horizonte o escenario inválido')
    if team_id is not None and (type(team_id) is not int or team_id<=0):raise HTTPException(422,'Equipo inválido')
    if owner_id is not None and (type(owner_id) is not int or owner_id<=0 or team_id is None):raise HTTPException(422,'Selecciona un equipo para la previsión individual')
    if team_id is not None:
        t=team(c,co,team_id)
        if owner_id is not None and owner_id not in t['eligible_members']:raise HTTPException(422,'Comercial no disponible en el equipo')
    periods={month_name(n+i):blank() for i in range(months)}
    first=start+'-01';end=month_name(n+months)+'-01'
    overdue=blank();outside=blank();unassigned=0;cohort=[]
    sql="""SELECT o.id,e.stage,e.amount_cents,e.probability_bp,e.expected_close,e.closed_date
      FROM crm_opportunities o JOIN crm_opportunity_events e ON e.company_id=o.company_id AND e.opportunity_id=o.id
      AND e.revision=(SELECT MAX(x.revision) FROM crm_opportunity_events x WHERE x.company_id=e.company_id AND x.opportunity_id=e.opportunity_id)
      WHERE o.company_id=? AND (e.stage IN ('deteccion','propuesta','negociacion') OR (e.closed_date>=? AND e.closed_date<?))
      ORDER BY o.id LIMIT ?"""
    items=rows(c,sql,(co,first,end,MAX_ROWS+1))
    if len(items)>MAX_ROWS:raise HTTPException(422,'Demasiadas oportunidades para el informe; reduce el horizonte o revisa cartera')
    team_directory=[team(c,co,v['id']) for v in rows(c,'SELECT id FROM crm_teams WHERE company_id=? ORDER BY code,id',(co,))]
    assignments=bulk_assignments(c,co,(v['id'] for v in items),{t['id']:t for t in team_directory})
    for v in items:
        a=assignments[v['id']]
        if team_id is not None and (not a['effective'] or a['team_id']!=team_id):continue
        if owner_id is not None and a['owner_id']!=owner_id:continue
        if not a['effective']:unassigned+=1
        if v['stage'] in OPEN:
            if v['expected_close']<today:add_open(overdue,v,down_bp,up_bp)
            elif v['expected_close'][:7] in periods:
                add_open(periods[v['expected_close'][:7]],v,down_bp,up_bp)
                cohort.append(v['id'])
            else:add_open(outside,v,down_bp,up_bp)
        else:
            b=periods[v['closed_date'][:7]]
            k='won' if v['stage']=='ganada' else 'lost'
            b[k+'_count']+=1;b[k+'_cents']+=v['amount_cents']
            if k=='won':cohort.append(v['id'])
    # Team-level targets for aggregate scopes; individual targets only for an individual.
    sql="""SELECT g.month,g.target_count,g.target_cents FROM crm_goal_events g WHERE g.company_id=? AND g.owner_key=?
      AND g.month>=? AND g.month<? AND g.revision=(SELECT MAX(x.revision) FROM crm_goal_events x
        WHERE x.company_id=g.company_id AND x.team_id=g.team_id AND x.owner_key=g.owner_key AND x.month=g.month)"""
    args=[co,owner_id or 0,start,month_name(n+months)]
    if team_id is not None:sql+=' AND g.team_id=?';args.append(team_id)
    for v in rows(c,sql,args):
        b=periods[v['month']];b['target_count']+=v['target_count'];b['target_cents']+=v['target_cents'];b['goal_count']+=1
    teams=[{'id':t['id'],'name':t['name'],'eligible_members':t['eligible_members']} for t in team_directory]
    users=rows(c,'SELECT u.id,u.email FROM users u JOIN memberships m ON m.user_id=u.id WHERE m.company_id=? ORDER BY u.email,u.id',(co,))
    quarters={};total=blank()
    for k,b in periods.items():
        key=k[:4]+'-T'+str((int(k[5:])-1)//3+1)
        q=quarters.setdefault(key,{'months':[],**blank()});q['months'].append(k)
        for f,v in b.items():q[f]+=v;total[f]+=v
    result={'as_at':today,'start':start,'months':months,'team_id':team_id,'owner_id':owner_id,'teams':teams,'users':users,'down_bp':down_bp,'up_bp':up_bp,
        'monthly':[{'month':k,**finish(b)} for k,b in periods.items()],
        'quarterly':[{'quarter':k,**finish(b)} for k,b in quarters.items()],
        'totals':finish(total),'overdue':finish(overdue),'outside':finish(outside),'unassigned_count':unassigned,
        'note':'Previsión actual de importes sin impuestos, no ventas facturadas. Escenarios: probabilidad manual +/- puntos porcentuales, acotada 0–100 %. Vencidas excluidas de proyección; se muestran por separado. Cierres según fecha real de CRM. Objetivos de equipo o individuales, nunca sumados entre sí; pueden faltar objetivos. Asignación efectiva actual, no histórica. Trimestres pueden ser parciales.'}
    if include_cohort:result['cohort']=cohort
    return result

def forecast(co:int,r:Request,start:str|None=None,months:int=12,down_bp:int=1500,up_bp:int=1500,team_id:int|None=None,owner_id:int|None=None):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        return build(c,co,start,months,down_bp,up_bp,team_id,owner_id)
