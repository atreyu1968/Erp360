"""Opt-in CRM operational scope; not an ACL for the ERP-wide customer directory."""
import json
from fastapi import Request,HTTPException

def register_acl(g):
    globals().update({k:g[k] for k in ('app','db','role','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_scope_events(
          company_id INTEGER NOT NULL REFERENCES companies(id),revision INTEGER NOT NULL CHECK(revision>0),
          mode TEXT NOT NULL CHECK(mode IN ('company','assigned')),reason TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,revision))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_scope_no_{op.lower()} BEFORE {op} ON crm_scope_events
            BEGIN SELECT RAISE(ABORT,'Historial de permisos protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_scope_sequence BEFORE INSERT ON crm_scope_events
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_scope_events WHERE company_id=NEW.company_id),1)
          BEGIN SELECT RAISE(ABORT,'Revisión incompatible'); END""")
        c.execute('PRAGMA user_version=101')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/crm/scope-policy',policy,methods=['GET'])
    app.add_api_route('/api/c/{co}/crm/scope-policy',change_policy,methods=['PUT'])

def current(c,co):
    v=c.execute('SELECT mode,revision FROM crm_scope_events WHERE company_id=? ORDER BY revision DESC LIMIT 1',(co,)).fetchone()
    return dict(v) if v else {'mode':'company','revision':0}

def restricted(c,u,co):
    return current(c,co)['mode']=='assigned' and role(c,u,co)!='admin'

def require_global(c,u,co):
    if restricted(c,u,co):raise HTTPException(403,'Operación global reservada a administración comercial')

def ids(c,u,co):
    if not restricted(c,u,co):return None
    from crm_teams import team
    from crm_customer_portfolios import available
    allowed={}
    for h in c.execute('SELECT id FROM crm_teams WHERE company_id=?',(co,)):
        t=team(c,co,h['id'])
        if available(c,co,t) and u['id'] in t['eligible_members']:
            allowed[t['id']]=set(t['eligible_members']) if t['leader_id']==u['id'] else {u['id']}
    return [v['opportunity_id'] for v in c.execute("""SELECT a.opportunity_id,a.team_id,a.owner_id FROM crm_assignment_events a
      WHERE a.company_id=? AND a.revision=(SELECT MAX(x.revision) FROM crm_assignment_events x
      WHERE x.company_id=a.company_id AND x.opportunity_id=a.opportunity_id)""",(co,))
      if v['owner_id'] in allowed.get(v['team_id'],set())]

def filter_sql(c,u,co,column):
    values=ids(c,u,co)
    if values is None:return '',[]
    # The column is supplied only by trusted server call sites.
    return ' AND '+column+' IN (SELECT value FROM json_each(?))',[json.dumps(values)]

def require_opportunity(c,u,co,i):
    values=ids(c,u,co)
    if values is not None and i not in values:raise HTTPException(404,'Oportunidad no encontrada')

def policy(co:int,r:Request):
    from crm_opportunities import access
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co)
        return {**current(c,co),'restricted':restricted(c,u,co),'can_manage':role(c,u,co)=='admin'}

def change_policy(co:int,r:Request,d:dict):
    from crm_teams import admin
    if set(d)!={'mode','revision','reason'} or d['mode'] not in ('company','assigned') or type(d['revision']) is not int:
        raise HTTPException(422,'Política incompatible')
    if not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:raise HTTPException(422,'Motivo obligatorio')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);old=current(c,co)
        if old['revision']!=d['revision'] or old['mode']==d['mode']:raise HTTPException(409,'Revisión modificada o sin cambios')
        rev=old['revision']+1
        c.execute('INSERT INTO crm_scope_events(company_id,revision,mode,reason,actor) VALUES(?,?,?,?,?)',(co,rev,d['mode'],d['reason'].strip(),u['id']))
        audit(c,u,co,'crm.scope.policy',f"{d['mode']}/{rev}")
        return {'mode':d['mode'],'revision':rev}
