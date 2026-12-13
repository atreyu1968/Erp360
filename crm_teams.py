"""CRM team directory and opportunity responsibility; no row-level ACL changes."""
import json,re
from crm_acl import require_global,require_opportunity
from datetime import date
from fastapi import Request,HTTPException
from crm_opportunities import access, get as opportunity, latest as opportunity_latest, OPEN

def register_teams(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','role','permissions')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        migrate_teams(c)
        migrate_goals(c)
        c.execute('PRAGMA user_version=99')
    g['migrate']=migrate
    root='/api/c/{co}/crm'
    for method,suffix,fn in [('GET','/teams/options',options),('GET','/teams/workload',workload),('GET','/teams/goals',goals),('PUT','/teams/goals',save_goal),('GET','/teams/goals/history',goal_history),('GET','/teams',listing),
        ('POST','/teams',create),('GET','/teams/{i}',detail),('PUT','/teams/{i}',edit),
        ('GET','/opportunities/{i}/assignment',assignment),('PUT','/opportunities/{i}/assignment',assign)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def migrate_teams(c):
    c.execute("""CREATE TABLE IF NOT EXISTS crm_teams(
        id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
        code TEXT NOT NULL COLLATE NOCASE,created_by INTEGER NOT NULL REFERENCES users(id),
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(company_id,id),UNIQUE(company_id,code))""")
    c.execute("""CREATE TABLE IF NOT EXISTS crm_team_events(
        company_id INTEGER NOT NULL,team_id INTEGER NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
        name TEXT NOT NULL,center_id INTEGER REFERENCES centers(id),leader_id INTEGER NOT NULL REFERENCES users(id),
        members_json TEXT NOT NULL,active INTEGER NOT NULL CHECK(active IN (0,1)),reason TEXT NOT NULL,
        actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(company_id,team_id,revision),
        FOREIGN KEY(company_id,team_id) REFERENCES crm_teams(company_id,id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS crm_assignment_events(
        company_id INTEGER NOT NULL,opportunity_id INTEGER NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
        team_id INTEGER,owner_id INTEGER REFERENCES users(id),reason TEXT NOT NULL,
        actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(company_id,opportunity_id,revision),
        FOREIGN KEY(company_id,opportunity_id) REFERENCES crm_opportunities(company_id,id),
        FOREIGN KEY(company_id,team_id) REFERENCES crm_teams(company_id,id),
        CHECK((team_id IS NULL)=(owner_id IS NULL)))""")
    for t in ('crm_teams','crm_team_events','crm_assignment_events'):
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t}
              BEGIN SELECT RAISE(ABORT,'Historial comercial protegido'); END""")
    for t,k in [('crm_team_events','team_id'),('crm_assignment_events','opportunity_id')]:
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS {t}_sequence BEFORE INSERT ON {t}
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM {t} e
           WHERE e.company_id=NEW.company_id AND e.{k}=NEW.{k}),1)
          BEGIN SELECT RAISE(ABORT,'Secuencia comercial incompatible'); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS crm_team_center_scope BEFORE INSERT ON crm_team_events
        WHEN NEW.center_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM centers
        WHERE id=NEW.center_id AND company_id=NEW.company_id)
        BEGIN SELECT RAISE(ABORT,'Centro ajeno a la empresa'); END""")

def admin(c,r,co):
    u=access(c,r,co,True);role(c,u,co,{'admin'});return u

def eligible(c,co,uid):
    m=c.execute('SELECT * FROM memberships WHERE company_id=? AND user_id=?',(co,uid)).fetchone()
    if m is None:return False
    p=permissions(m)
    return p.get('crm')=='write' and p.get('clientes') in ('read','write')

def normalize(d):
    if set(d)!={'name','center_id','leader_id','members','active','reason'}:
        raise HTTPException(422,'Ficha incompatible')
    x=dict(d)
    for k,n in [('name',150),('reason',500)]:
        if not isinstance(x[k],str) or not 1<=len(x[k].strip())<=n:
            raise HTTPException(422,'Campo inválido: '+k)
        x[k]=x[k].strip()
    if type(x['active']) is not bool or type(x['leader_id']) is not int or (x['center_id'] is not None and type(x['center_id']) is not int):
        raise HTTPException(422,'Equipo incompatible')
    m=x['members']
    if not isinstance(m,list) or not 1<=len(m)<=100 or any(type(i) is not int or i<=0 for i in m):
        raise HTTPException(422,'Selecciona entre 1 y 100 usuarios')
    if len(set(m))!=len(m) or x['leader_id'] not in m:
        raise HTTPException(422,'Responsable incluido en el equipo, sin duplicados')
    x['members']=sorted(m)
    return x

def verify(c,co,x):
    if not x['active']:return
    if x['center_id'] is not None:
        one(c,'SELECT id FROM centers WHERE company_id=? AND id=? AND active=1',(co,x['center_id']))
    if any(not eligible(c,co,i) for i in x['members']):
        raise HTTPException(409,'Hay usuarios sin pertenencia o permisos comerciales vigentes')

def team(c,co,i):
    h=one(c,'SELECT * FROM crm_teams WHERE company_id=? AND id=?',(co,i))
    e=one(c,'SELECT * FROM crm_team_events WHERE company_id=? AND team_id=? ORDER BY revision DESC LIMIT 1',(co,i))
    x=dict(e);x['members']=json.loads(x.pop('members_json'))
    return {**x,'id':h['id'],'code':h['code'],
        'active':bool(x['active']),'eligible_members':[uid for uid in x['members'] if eligible(c,co,uid)]}

def write_team(c,u,co,i,revision,x):
    # Even historical inactive revisions cannot reference foreign centers or nonexistent users.
    if x['center_id'] is not None:one(c,'SELECT id FROM centers WHERE company_id=? AND id=?',(co,x['center_id']))
    c.execute("""INSERT INTO crm_team_events(company_id,team_id,revision,name,center_id,leader_id,members_json,active,reason,actor)
      VALUES(?,?,?,?,?,?,?,?,?,?)""",(co,i,revision,x['name'],x['center_id'],x['leader_id'],json.dumps(x['members']),int(x['active']),x['reason'],u['id']))
    audit(c,u,co,'crm.team.revision',f'{i}/{revision}')
    return {'id':i,'revision':revision}

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');admin(c,r,co)
        users=rows(c,'SELECT u.id,u.email FROM users u JOIN memberships m ON m.user_id=u.id WHERE m.company_id=? ORDER BY u.email,u.id',(co,))
        return {'users':[v for v in users if eligible(c,co,v['id'])],
            'centers':rows(c,'SELECT id,code,name FROM centers WHERE company_id=? AND active=1 ORDER BY name,id',(co,))}

def listing(co:int,r:Request,offset:int=0):
    if not 0<=offset<=10000:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        n=c.execute('SELECT COUNT(*) FROM crm_teams WHERE company_id=?',(co,)).fetchone()[0]
        ids=rows(c,'SELECT id FROM crm_teams WHERE company_id=? ORDER BY code,id LIMIT 100 OFFSET ?',(co,offset))
        return {'count':n,'offset':offset,'items':[team(c,co,x['id']) for x in ids]}

def create(co:int,r:Request,d:dict):
    if not isinstance(d.get('code'),str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,30}',d['code']):
        raise HTTPException(422,'Código inválido')
    x=normalize({k:v for k,v in d.items() if k!='code'})
    if not x['active']:raise HTTPException(422,'El equipo comienza activo')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);verify(c,co,x)
        if c.execute('SELECT 1 FROM crm_teams WHERE company_id=? AND code=?',(co,d['code'])).fetchone():
            raise HTTPException(409,'Código duplicado')
        if c.execute('SELECT COUNT(*) FROM crm_teams WHERE company_id=?',(co,)).fetchone()[0]>=1000:
            raise HTTPException(409,'Límite de equipos alcanzado')
        i=c.execute('INSERT INTO crm_teams(company_id,code,created_by) VALUES(?,?,?)',(co,d['code'].upper(),u['id'])).lastrowid
        return write_team(c,u,co,i,1,x)

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        history=rows(c,'SELECT * FROM crm_team_events WHERE company_id=? AND team_id=? ORDER BY revision DESC LIMIT 100',(co,i))
        for e in history:e['members']=json.loads(e.pop('members_json'))
        return {'team':team(c,co,i),'history':history}

def edit(co:int,i:int,r:Request,d:dict):
    if type(d.get('revision')) is not int:raise HTTPException(422,'Revisión inválida')
    x=normalize({k:v for k,v in d.items() if k!='revision'})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);old=team(c,co,i)
        if old['revision']!=d['revision']:raise HTTPException(409,'Revisión modificada')
        if not x['active'] and any(x[k]!=old[k] for k in ('name','center_id','leader_id','members')):
            raise HTTPException(422,'Desactiva sin cambiar la composición del equipo')
        verify(c,co,x)
        if all(x[k]==old[k] for k in ('name','center_id','leader_id','members','active')):
            raise HTTPException(409,'Sin cambios')
        return write_team(c,u,co,i,old['revision']+1,x)

def current_assignment(c,co,i):
    r=c.execute('SELECT * FROM crm_assignment_events WHERE company_id=? AND opportunity_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
    if r is None:return {'revision':0,'team_id':None,'owner_id':None,'effective':False}
    v=dict(r);v['effective']=False
    if v['team_id'] is not None:
        t=team(c,co,v['team_id'])
        center_ok=t['center_id'] is None or c.execute('SELECT 1 FROM centers WHERE company_id=? AND id=? AND active=1',(co,t['center_id'])).fetchone() is not None
        v['effective']=bool(t['active'] and center_ok and t['leader_id'] in t['eligible_members'] and v['owner_id'] in t['eligible_members'])
    return v

def bulk_assignments(c,co,opportunity_ids,teams=None):
    """Latest assignments within one read transaction; no cache across requests."""
    ids=list(dict.fromkeys(opportunity_ids))
    result={i:{'revision':0,'team_id':None,'owner_id':None,'effective':False} for i in ids}
    if not ids:return result
    events=c.execute("""SELECT a.* FROM crm_assignment_events a
        WHERE a.company_id=? AND a.opportunity_id IN (SELECT value FROM json_each(?))
        AND a.revision=(SELECT MAX(x.revision) FROM crm_assignment_events x
            WHERE x.company_id=a.company_id AND x.opportunity_id=a.opportunity_id)""",(co,json.dumps(ids))).fetchall()
    active_centers={v[0] for v in c.execute('SELECT id FROM centers WHERE company_id=? AND active=1',(co,))}
    cached={} if teams is None else dict(teams)
    for row in events:
        v=dict(row);v['effective']=False;tid=v['team_id']
        if tid is not None:
            if tid not in cached:cached[tid]=team(c,co,tid)
            t=cached[tid]
            v['effective']=bool(t['active'] and (t['center_id'] is None or t['center_id'] in active_centers)
                and t['leader_id'] in t['eligible_members'] and v['owner_id'] in t['eligible_members'])
        result[v['opportunity_id']]=v
    return result

def assignment(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_opportunity(c,u,co,i);opportunity(c,co,i)
        return {'assignment':current_assignment(c,co,i),'history':rows(c,'SELECT * FROM crm_assignment_events WHERE company_id=? AND opportunity_id=? ORDER BY revision DESC LIMIT 100',(co,i))}

def assign(co:int,i:int,r:Request,d:dict):
    if set(d)!={'team_id','owner_id','revision','reason'} or type(d['revision']) is not int or any(d[k] is not None and type(d[k]) is not int for k in ('team_id','owner_id')):
        raise HTTPException(422,'Asignación inválida')
    if (d['team_id'] is None)!=(d['owner_id'] is None) or not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:
        raise HTTPException(422,'Indica equipo, comercial y motivo, o desasigna ambos')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);opportunity(c,co,i)
        if opportunity_latest(c,co,i)['stage'] not in OPEN:raise HTTPException(409,'Oportunidad cerrada')
        old=current_assignment(c,co,i)
        if old['revision']!=d['revision']:raise HTTPException(409,'Revisión modificada')
        if (d['team_id'],d['owner_id'])==(old['team_id'],old['owner_id']):raise HTTPException(409,'Sin cambios')
        if d['team_id'] is not None:
            t=team(c,co,d['team_id'])
            if not t['active'] or t['leader_id'] not in t['eligible_members'] or d['owner_id'] not in t['eligible_members']:
                raise HTTPException(409,'Equipo o responsable no disponible')
            if t['center_id'] is not None:one(c,'SELECT id FROM centers WHERE company_id=? AND id=? AND active=1',(co,t['center_id']))
        from crm_activity_planning import timed_owners,check_reassignment
        prior_owners=timed_owners(c,co,i)
        rev=old['revision']+1
        c.execute('INSERT INTO crm_assignment_events(company_id,opportunity_id,revision,team_id,owner_id,reason,actor) VALUES(?,?,?,?,?,?,?)',
            (co,i,rev,d['team_id'],d['owner_id'],d['reason'].strip(),u['id']))
        check_reassignment(c,co,i,prior_owners)
        audit(c,u,co,'crm.opportunity.assignment',f'{i}/{rev}')
        return {'id':i,'revision':rev}


def workload(co:int,r:Request,team_id:int|None=None,owner_id:int|None=None,
             scope:str='effective',offset:int=0):
    """Current ownership of open opportunities, not historical sales attribution."""
    if scope not in ('effective','review','all') or not 0<=offset<=10000:
        raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        if team_id is not None:team(c,co,team_id)
        # Cache eligibility by team; latest assignment and opportunity revisions only.
        ts={}
        for h in rows(c,'SELECT id FROM crm_teams WHERE company_id=?',(co,)):
            t=team(c,co,h['id'])
            center_ok=t['center_id'] is None or c.execute('SELECT 1 FROM centers WHERE company_id=? AND id=? AND active=1',(co,t['center_id'])).fetchone() is not None
            ts[t['id']]={**t,'available':bool(t['active'] and center_ok and t['leader_id'] in t['eligible_members'])}
        users=rows(c,'SELECT u.id,u.email FROM users u JOIN memberships m ON m.user_id=u.id WHERE m.company_id=? ORDER BY u.email,u.id',(co,))
        names={v['id']:v['email'] for v in users}
        if owner_id is not None and owner_id not in names and not any(owner_id in t['members'] for t in ts.values()):
            raise HTTPException(404,'Comercial no encontrado')
        from crm_activity_planning import clock,overdue as is_overdue
        today,now=clock()
        items=rows(c,"""SELECT o.id,o.contact_id,o.prospect_id,e.title,e.stage,e.amount_cents,e.probability_bp,e.expected_close,a.team_id,a.owner_id
          FROM crm_opportunities o JOIN crm_opportunity_events e ON e.company_id=o.company_id AND e.opportunity_id=o.id
          AND e.revision=(SELECT MAX(x.revision) FROM crm_opportunity_events x WHERE x.company_id=o.company_id AND x.opportunity_id=o.id)
          LEFT JOIN crm_assignment_events a ON a.company_id=o.company_id AND a.opportunity_id=o.id
          AND a.revision=(SELECT MAX(y.revision) FROM crm_assignment_events y WHERE y.company_id=o.company_id AND y.opportunity_id=o.id)
          WHERE o.company_id=? AND e.stage IN ('deteccion','propuesta','negociacion')
          ORDER BY e.expected_close,o.id""",(co,))
        out=[]
        for x in items:
            t=ts.get(x['team_id'])
            effective=bool(t and t['available'] and x['owner_id'] in t['eligible_members'])
            if team_id is not None and x['team_id']!=team_id:continue
            if owner_id is not None and x['owner_id']!=owner_id:continue
            if (scope=='effective' and not effective) or (scope=='review' and effective):continue
            x.update(effective=effective,team_name=t['name'] if t else None,
                     owner_name=names.get(x['owner_id']),
                     weighted_cents=(x['amount_cents']*x['probability_bp']+5000)//10000)
            out.append(x)
        ids={x['id'] for x in out}
        activity_rows=rows(c,"""SELECT a.id,a.opportunity_id,e.title,e.kind,e.due_date,e.end_utc
            FROM crm_activities a JOIN crm_activity_events e ON e.company_id=a.company_id AND e.activity_id=a.id
            AND e.revision=(SELECT MAX(x.revision) FROM crm_activity_events x WHERE x.company_id=a.company_id AND x.activity_id=a.id)
            WHERE a.company_id=? AND e.state='pendiente' ORDER BY e.due_date,a.id""",(co,))
        pending=[a for a in activity_rows if a['opportunity_id'] in ids]
        for a in pending:a['overdue']=is_overdue(a,today,now)
        clients=len({('c',x['contact_id']) if x['contact_id'] is not None else ('p',x['prospect_id']) for x in out})
        return {'count':len(out),'offset':offset,'items':out[offset:offset+100],
                'pending_count':len(pending),'overdue_count':sum(a['overdue'] for a in pending),
                'activities':pending[:100],'origin_count':clients,
                'amount_cents':sum(x['amount_cents'] for x in out),
                'weighted_cents':sum(x['weighted_cents'] for x in out),
                'teams':[{'id':t['id'],'name':t['name'],'active':t['active']} for t in ts.values()],
                'owners':users,'today':today,
                'note':'Cartera derivada de oportunidades abiertas y asignación actual; importes estimados, no ventas realizadas. Actividades pendientes de esas oportunidades, no citas asignadas individualmente.'}


# Monthly targets use recorded closed-won estimates, never invoice revenue.
def migrate_goals(c):
    c.execute("""CREATE TABLE IF NOT EXISTS crm_goal_events(
      company_id INTEGER NOT NULL,team_id INTEGER NOT NULL,owner_key INTEGER NOT NULL CHECK(owner_key>=0),
      month TEXT NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
      target_count INTEGER NOT NULL CHECK(target_count BETWEEN 0 AND 10000),
      target_cents INTEGER NOT NULL CHECK(target_cents BETWEEN 0 AND 100000000000000),
      reason TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY(company_id,team_id,owner_key,month,revision),
      FOREIGN KEY(company_id,team_id) REFERENCES crm_teams(company_id,id),
      CHECK(target_count>0 OR target_cents>0))""")
    c.execute('CREATE INDEX IF NOT EXISTS crm_goals_month ON crm_goal_events(company_id,month,owner_key,team_id,revision)')
    for op in ('UPDATE','DELETE'):
        c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_goal_events_no_{op.lower()} BEFORE {op} ON crm_goal_events
        BEGIN SELECT RAISE(ABORT,'Historial de objetivos protegido'); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS crm_goal_sequence BEFORE INSERT ON crm_goal_events
      WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_goal_events e
      WHERE e.company_id=NEW.company_id AND e.team_id=NEW.team_id AND e.owner_key=NEW.owner_key AND e.month=NEW.month),1)
      BEGIN SELECT RAISE(ABORT,'Secuencia de objetivos incompatible'); END""")

def validate_month(s):
    if not isinstance(s,str) or not re.fullmatch(r'(19[0-9]{2}|20[0-9]{2})-(0[1-9]|1[0-2])',s):
        raise HTTPException(422,'Mes inválido')
    return s

def goals(co:int,r:Request,month:str,team_id:int|None=None,offset:int=0):
    validate_month(month)
    if not 0<=offset<=10000:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        if team_id is not None:team(c,co,team_id)
        where='g.company_id=? AND g.month=?'
        args=[co,month]
        if team_id is not None:where+=' AND g.team_id=?';args.append(team_id)
        latest_sql=""" FROM crm_goal_events g WHERE """+where+""" AND g.revision=(SELECT MAX(x.revision)
          FROM crm_goal_events x WHERE x.company_id=g.company_id AND x.team_id=g.team_id
          AND x.owner_key=g.owner_key AND x.month=g.month)"""
        n=c.execute('SELECT COUNT(*)'+latest_sql,args).fetchone()[0]
        items=rows(c,'SELECT g.*'+latest_sql+' ORDER BY g.team_id,g.owner_key LIMIT 100 OFFSET ?',args+[offset])
        wins=rows(c,"""SELECT a.team_id,a.owner_id,COUNT(*) n,SUM(e.amount_cents) cents
          FROM crm_opportunity_events e JOIN crm_assignment_events a
          ON a.company_id=e.company_id AND a.opportunity_id=e.opportunity_id
          AND a.revision=(SELECT MAX(x.revision) FROM crm_assignment_events x
            WHERE x.company_id=a.company_id AND x.opportunity_id=a.opportunity_id)
          WHERE e.company_id=? AND e.stage='ganada' AND substr(e.closed_date,1,7)=?
          AND a.team_id IS NOT NULL GROUP BY a.team_id,a.owner_id""",(co,month))
        actual={}
        for w in wins:
            for k in ((w['team_id'],0),(w['team_id'],w['owner_id'])):
                n0,c0=actual.get(k,(0,0));actual[k]=(n0+w['n'],c0+w['cents'])
        for g in items:
            count,cents=actual.get((g['team_id'],g['owner_key']),(0,0))
            g.update(actual_count=count,actual_cents=cents)
        names=rows(c,'SELECT u.id,u.email FROM users u JOIN memberships m ON m.user_id=u.id WHERE m.company_id=? ORDER BY u.email,u.id',(co,))
        teams=[team(c,co,x['id']) for x in rows(c,'SELECT id FROM crm_teams WHERE company_id=? ORDER BY code,id',(co,))]
        return {'month':month,'count':n,'offset':offset,'items':items,'users':names,
          'teams':[{'id':t['id'],'name':t['name'],'active':t['active'],'eligible_members':t['eligible_members'],'leader_id':t['leader_id']} for t in teams],
          'note':'Objetivos de oportunidades ganadas e importe comercial estimado al cierre, atribuidos a la última asignación registrada (no acredita elegibilidad al cierre). No son ventas facturadas ni ingresos contables. Los objetivos de equipo e individuales se solapan y no se suman.'}

def save_goal(co:int,r:Request,d:dict):
    fields={'month','team_id','owner_key','revision','target_count','target_cents','reason'}
    if set(d)!=fields:raise HTTPException(422,'Ficha incompatible')
    validate_month(d['month'])
    if any(type(d[k]) is not int for k in fields-{'month','reason'}):
        raise HTTPException(422,'Campos numéricos inválidos')
    if not (d['team_id']>0 and d['owner_key']>=0 and d['revision']>=0 and 0<=d['target_count']<=10000 and 0<=d['target_cents']<=10**14 and (d['target_count'] or d['target_cents'])):
        raise HTTPException(422,'Objetivo inválido')
    if not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:
        raise HTTPException(422,'Motivo obligatorio')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co)
        t=team(c,co,d['team_id'])
        if not t['active'] or t['leader_id'] not in t['eligible_members'] or (d['owner_key'] and d['owner_key'] not in t['eligible_members']):
            raise HTTPException(409,'Equipo o comercial no disponible')
        if t['center_id'] is not None:one(c,'SELECT id FROM centers WHERE company_id=? AND id=? AND active=1',(co,t['center_id']))
        key=(co,d['team_id'],d['owner_key'],d['month'])
        old=c.execute("""SELECT * FROM crm_goal_events WHERE company_id=? AND team_id=? AND owner_key=? AND month=?
          ORDER BY revision DESC LIMIT 1""",key).fetchone()
        rev=old['revision'] if old else 0
        if d['revision']!=rev:raise HTTPException(409,'Revisión modificada; consulta el objetivo vigente')
        if old and (old['target_count'],old['target_cents'])==(d['target_count'],d['target_cents']):
            raise HTTPException(409,'Sin cambios')
        c.execute("""INSERT INTO crm_goal_events(company_id,team_id,owner_key,month,revision,target_count,target_cents,reason,actor)
          VALUES(?,?,?,?,?,?,?,?,?)""",(*key,rev+1,d['target_count'],d['target_cents'],d['reason'].strip(),u['id']))
        audit(c,u,co,'crm.goal.revision',f"{d['team_id']}/{d['owner_key']}/{d['month']}/{rev+1}")
        return {'revision':rev+1}


def goal_history(co:int,r:Request,month:str,team_id:int,owner_key:int=0):
    validate_month(month)
    if owner_key<0:raise HTTPException(422,'Comercial inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co);team(c,co,team_id)
        return {'history':rows(c,"""SELECT revision,target_count,target_cents,reason,actor,created
          FROM crm_goal_events WHERE company_id=? AND team_id=? AND owner_key=? AND month=?
          ORDER BY revision DESC LIMIT 100""",(co,team_id,owner_key,month))}
