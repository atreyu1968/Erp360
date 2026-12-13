"""Activity scheduling and delegated ownership. Legacy date-only activities stay valid."""
import json,re
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from crm_acl import ids

COLS=('owner_id','owner_team_id','start_time','end_time','time_zone','start_utc','end_utc')
ZONES=('Atlantic/Canary','Europe/Madrid')
EMPTY={k:None for k in COLS}

def register_planning(g):
    previous=g['migrate']
    def migrate(c):
        previous(c)
        existing={v[1] for v in c.execute('PRAGMA table_info(crm_activity_events)')}
        for k in COLS:
            if k not in existing:
                c.execute('ALTER TABLE crm_activity_events ADD COLUMN '+k+(' INTEGER REFERENCES users(id)' if k=='owner_id' else ' INTEGER REFERENCES crm_teams(id)' if k=='owner_team_id' else ' TEXT'))
        c.execute('PRAGMA user_version=102')
    g['migrate']=migrate

def current_parent(c,co,opp):
    from crm_teams import current_assignment
    return current_assignment(c,co,opp)

def effective_owner(c,co,opp,event):
    """Explicit owner must still belong to the current opportunity's effective team."""
    from crm_teams import team
    a=current_parent(c,co,opp)
    if not a['effective']:return None,None
    if event['owner_id'] is None:return a['team_id'],a['owner_id']
    if event['owner_team_id']!=a['team_id']:return None,None
    t=team(c,co,a['team_id'])
    if event['owner_id'] not in t['eligible_members']:return None,None
    return a['team_id'],event['owner_id']

def parse_slot(day,start,end,zone):
    if start is None and end is None and zone is None:return (None,None)
    if zone not in ZONES or not all(isinstance(v,str) and re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',v) for v in (start,end)) or start>=end:
        raise HTTPException(422,'Indica horas válidas del mismo día y zona horaria')
    z=ZoneInfo(zone)
    def utc(t):
        local=datetime.fromisoformat(day+'T'+t)
        candidates={local.replace(tzinfo=z,fold=fold).astimezone(timezone.utc) for fold in (0,1)}
        candidates={v for v in candidates if v.astimezone(z).replace(tzinfo=None)==local}
        if len(candidates)!=1:raise HTTPException(422,'Hora local ambigua o inexistente por cambio horario')
        return next(iter(candidates)).isoformat()
    a,b=utc(start),utc(end)
    if a>=b:raise HTTPException(422,'Intervalo horario inválido')
    return a,b

def normalize_plan(c,u,co,opp,day,plan,old=None,terminal=False):
    from crm_teams import team,role
    prior={k:old[k] for k in COLS} if old is not None else dict(EMPTY)
    if terminal:
        if plan is not None:raise HTTPException(422,'Cierra la actividad sin cambiar su planificación')
        return prior
    if plan is None:
        x=dict(prior)
    else:
        if not isinstance(plan,dict) or set(plan)!={'owner_id','start_time','end_time','time_zone'}:
            raise HTTPException(422,'Planificación incompatible')
        x={**prior,**plan}
        if x['owner_id'] is not None and (type(x['owner_id']) is not int or x['owner_id']<=0):
            raise HTTPException(422,'Responsable inválido')
        if x['owner_id']!=prior['owner_id']:
            if role(c,u,co)!='admin':raise HTTPException(403,'Solo administración puede cambiar el responsable de actividad')
            x['owner_team_id']=None
            if x['owner_id'] is not None:
                a=current_parent(c,co,opp)
                if not a['effective'] or x['owner_id'] not in team(c,co,a['team_id'])['eligible_members']:
                    raise HTTPException(409,'Responsable ajeno al equipo vigente de la oportunidad')
                x['owner_team_id']=a['team_id']
    if x['owner_id'] is not None and effective_owner(c,co,opp,x)[1] is None:
        raise HTTPException(409,'Revisa el responsable de actividad antes de reprogramarla')
    x['start_utc'],x['end_utc']=parse_slot(day,x['start_time'],x['end_time'],x['time_zone'])
    return x

def delegated(c,co,uid):
    result=[]
    for e in c.execute("""SELECT t.id,t.opportunity_id,e.owner_id,e.owner_team_id FROM crm_activities t
        JOIN crm_activity_events e ON e.company_id=t.company_id AND e.activity_id=t.id
        AND e.revision=(SELECT MAX(x.revision) FROM crm_activity_events x WHERE x.company_id=e.company_id AND x.activity_id=e.activity_id)
        WHERE t.company_id=? AND e.owner_id=?""",(co,uid)):
        if effective_owner(c,co,e['opportunity_id'],e)[1]==uid:result.append(e['id'])
    return result

def activity_filter(c,u,co):
    p=ids(c,u,co)
    if p is None:return '',[]
    return ' AND (t.opportunity_id IN (SELECT value FROM json_each(?)) OR t.id IN (SELECT value FROM json_each(?)))',[json.dumps(p),json.dumps(delegated(c,co,u['id']))]

def require_activity(c,u,co,h):
    p=ids(c,u,co)
    if p is not None and h['opportunity_id'] not in p and h['id'] not in delegated(c,co,u['id']):
        raise HTTPException(404,'Actividad no encontrada')

def check_overlap(c,co,opp,i,x):
    if not x['start_utc']:return
    _,uid=effective_owner(c,co,opp,x)
    if uid is None:return
    for v in c.execute("""SELECT t.id,t.opportunity_id,e.owner_id,e.owner_team_id FROM crm_activities t
      JOIN crm_activity_events e ON e.company_id=t.company_id AND e.activity_id=t.id
      AND e.revision=(SELECT MAX(y.revision) FROM crm_activity_events y WHERE y.company_id=e.company_id AND y.activity_id=e.activity_id)
      WHERE t.company_id=? AND t.id<>? AND e.state='pendiente' AND e.start_utc<? AND e.end_utc>?""",
      (co,i or 0,x['end_utc'],x['start_utc'])):
        if effective_owner(c,co,v['opportunity_id'],v)[1]==uid:
            raise HTTPException(409,'El responsable ya tiene otra actividad en ese intervalo')


def clock():
    now=datetime.now(timezone.utc)
    return now.astimezone(ZoneInfo('Atlantic/Canary')).date().isoformat(),now.isoformat()

def overdue(event,today,now):
    return event['end_utc']<now if event['end_utc'] else event['due_date']<today

def check_reassignment(c,co,opp,old_owner_map):
    """Check newly effective owners of pending timed activities after a proposed assignment."""
    for e in c.execute("""SELECT t.id,t.opportunity_id,e.owner_id,e.owner_team_id,e.start_utc,e.end_utc
      FROM crm_activities t JOIN crm_activity_events e ON e.company_id=t.company_id AND e.activity_id=t.id
      AND e.revision=(SELECT MAX(x.revision) FROM crm_activity_events x WHERE x.company_id=e.company_id AND x.activity_id=e.activity_id)
      WHERE t.company_id=? AND t.opportunity_id=? AND e.state='pendiente' AND e.start_utc IS NOT NULL""",(co,opp)):
        _,uid=effective_owner(c,co,opp,e)
        if uid is not None and uid!=old_owner_map.get(e['id']):
            check_overlap(c,co,opp,e['id'],e)

def timed_owners(c,co,opp):
    return {e['id']:effective_owner(c,co,opp,e)[1] for e in c.execute("""SELECT t.id,e.owner_id,e.owner_team_id
      FROM crm_activities t JOIN crm_activity_events e ON e.company_id=t.company_id AND e.activity_id=t.id
      AND e.revision=(SELECT MAX(x.revision) FROM crm_activity_events x WHERE x.company_id=e.company_id AND x.activity_id=e.activity_id)
      WHERE t.company_id=? AND t.opportunity_id=? AND e.state='pendiente' AND e.start_utc IS NOT NULL""",(co,opp))}
