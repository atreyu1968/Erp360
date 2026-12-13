"""Read-only commercial executive dashboard: current pipeline and period closures."""
from datetime import date,timedelta
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from crm_opportunities import access,weighted,OPEN,STAGES
from crm_acl import require_global
from crm_teams import current_assignment,team

LIMIT=20000
DIMENSIONS=('team','owner','center')

def register_crm_dashboard(g):
    globals().update({k:g[k] for k in ('app','db','rows')})
    app.add_api_route('/api/c/{co}/crm/dashboard',report,methods=['GET'])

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

def report(co:int,r:Request,start:str|None=None,end:str|None=None,group_by:str='team'):
    today=date.today()
    a=parse_date(start) if start is not None else today.replace(day=1)
    z=parse_date(end) if end is not None else today
    if group_by not in DIMENSIONS or a>z or z>today or (z-a).days>365:
        raise HTTPException(422,'Intervalo de cierres (máximo 366 días, sin fechas futuras) o agrupación inválida')
    day=today.isoformat();first=a.isoformat();last=z.isoformat()
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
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
        for v in data:
            assignment=current_assignment(c,co,v['id'])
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
          'note':'Cartera abierta actual, independiente del intervalo de cierres. Ganadas y perdidas por fecha real de cierre CRM. Tasa de éxito por número de cierres, no por prospectos. Agrupación según asignación efectiva actual y centro del equipo, no histórico ni centro de facturación. Prioridades: vencidas y con cierre previsto en los próximos siete días, máximo 20. Importes estimados sin impuestos; no son ingresos contables.'}
