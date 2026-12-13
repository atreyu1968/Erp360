"""Authenticated personal CRM workspace; assignment-based views, not a row-level ACL."""
from datetime import date
from fastapi import Request,HTTPException
from crm_opportunities import access
from crm_teams import team,validate_month
from crm_customer_portfolios import available
from crm_activity_planning import effective_owner,clock,overdue as is_overdue

PAGE=50

def register_workspace(g):
    globals().update({k:g[k] for k in ('app','db','rows')})
    app.add_api_route('/api/c/{co}/crm/my-workspace',workspace,methods=['GET'])

def workspace(co:int,r:Request,month:str|None=None,customer_offset:int=0,opportunity_offset:int=0,activity_offset:int=0,goal_offset:int=0,overdue:bool=False):
    month=validate_month(month if month is not None else date.today().isoformat()[:7])
    if any(not 0<=x<=100000 for x in (customer_offset,opportunity_offset,activity_offset,goal_offset)):
        raise HTTPException(422,'Página inválida')
    today,now=clock()
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);uid=u['id']
        teams={}
        for h in rows(c,'SELECT id FROM crm_teams WHERE company_id=?',(co,)):
            t=team(c,co,h['id'])
            if uid in t['eligible_members'] and available(c,co,t):
                teams[t['id']]=t['name']
        customers=rows(c,"""SELECT t.id,t.name,a.team_id FROM contacts t
            JOIN crm_customer_assignment_events a ON a.company_id=t.company_id AND a.contact_id=t.id
            AND a.revision=(SELECT MAX(x.revision) FROM crm_customer_assignment_events x WHERE x.company_id=t.company_id AND x.contact_id=t.id)
            WHERE t.company_id=? AND t.kind='cliente' AND t.active=1 AND a.owner_id=?
            ORDER BY t.name,t.id""",(co,uid))
        customers=[{**x,'team_name':teams[x['team_id']]} for x in customers if x['team_id'] in teams]
        opp=rows(c,"""SELECT o.id,e.title,e.stage,e.amount_cents,e.probability_bp,e.expected_close,a.team_id
            FROM crm_opportunities o JOIN crm_opportunity_events e ON e.company_id=o.company_id AND e.opportunity_id=o.id
            AND e.revision=(SELECT MAX(x.revision) FROM crm_opportunity_events x WHERE x.company_id=o.company_id AND x.opportunity_id=o.id)
            JOIN crm_assignment_events a ON a.company_id=o.company_id AND a.opportunity_id=o.id
            AND a.revision=(SELECT MAX(y.revision) FROM crm_assignment_events y WHERE y.company_id=o.company_id AND y.opportunity_id=o.id)
            WHERE o.company_id=? AND a.owner_id=? AND e.stage IN ('deteccion','propuesta','negociacion')
            ORDER BY e.expected_close,o.id""",(co,uid))
        opp=[{**x,'team_name':teams[x['team_id']],'weighted_cents':(x['amount_cents']*x['probability_bp']+5000)//10000} for x in opp if x['team_id'] in teams]
        # Include pending follow-up of closed opportunities when assignment remains effective.
        candidates=rows(c,"""SELECT t.id,t.opportunity_id,e.title,e.kind,e.due_date,e.owner_id,e.owner_team_id,e.start_time,e.end_time,e.time_zone,e.end_utc
            FROM crm_activities t JOIN crm_activity_events e ON e.company_id=t.company_id AND e.activity_id=t.id
            AND e.revision=(SELECT MAX(x.revision) FROM crm_activity_events x WHERE x.company_id=e.company_id AND x.activity_id=e.activity_id)
            WHERE t.company_id=? AND e.state='pendiente'
            ORDER BY e.due_date,COALESCE(e.start_time,''),t.id""",(co,))
        acts=[]
        for x in candidates:
            tid,owner=effective_owner(c,co,x['opportunity_id'],x)
            if owner==uid and tid in teams:
                acts.append({**x,'team_id':tid,'team_name':teams[tid],'overdue':is_overdue(x,today,now)})
        late=sum(x['overdue'] for x in acts)
        selected=[x for x in acts if not overdue or x['overdue']]
        targets=rows(c,"""SELECT g.team_id,g.target_count,g.target_cents,g.revision FROM crm_goal_events g
          WHERE g.company_id=? AND g.month=? AND g.owner_key=?
          AND g.revision=(SELECT MAX(x.revision) FROM crm_goal_events x WHERE x.company_id=g.company_id AND x.team_id=g.team_id
            AND x.owner_key=g.owner_key AND x.month=g.month)
          ORDER BY g.team_id""",(co,month,uid))
        wins=rows(c,"""SELECT a.team_id,COUNT(*) n,SUM(e.amount_cents) cents FROM crm_opportunity_events e
          JOIN crm_assignment_events a ON a.company_id=e.company_id AND a.opportunity_id=e.opportunity_id
          AND a.revision=(SELECT MAX(x.revision) FROM crm_assignment_events x WHERE x.company_id=a.company_id AND x.opportunity_id=a.opportunity_id)
          WHERE e.company_id=? AND a.owner_id=? AND e.stage='ganada' AND substr(e.closed_date,1,7)=?
          GROUP BY a.team_id""",(co,uid,month))
        actual={w['team_id']:w for w in wins}
        targets=[{**x,'team_name':teams[x['team_id']],'actual_count':actual.get(x['team_id'],{}).get('n',0),
                  'actual_cents':actual.get(x['team_id'],{}).get('cents',0)} for x in targets if x['team_id'] in teams]
        def page(items,offset):
            return {'items':items[offset:offset+PAGE],'count':len(items),'offset':offset,'page_size':PAGE}
        return {'today':today,'month':month,'overdue_only':overdue,'team_count':len(teams),
                'customers':page(customers,customer_offset),'opportunities':page(opp,opportunity_offset),
                'activities':page(selected,activity_offset),'goals':page(targets,goal_offset),
                'pending_count':len(acts),'overdue_count':late,
                'amount_cents':sum(x['amount_cents'] for x in opp),'weighted_cents':sum(x['weighted_cents'] for x in opp),
                'note':'Vista personal según usuario autenticado y asignaciones vigentes. Actividades propias, por delegación vigente o por herencia de oportunidad; horas locales cuando se han planificado. Objetivos de importes estimados ganados, no facturación. No modifica permisos generales del CRM.'}
