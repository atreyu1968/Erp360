"""Channel-specific communication evidence, not a legal determination or delivery service."""
from fastapi import Request,HTTPException
from crm_opportunities import access
from crm_acl import require_global
from crm_teams import admin

CHANNELS=('email','phone')
STATES=('unverified','documented','blocked')
FIELDS={'revision','state','evidence','reason'}

def register_communications(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_communication_events(
          company_id INTEGER NOT NULL REFERENCES companies(id),kind TEXT NOT NULL CHECK(kind IN ('cliente','prospecto')),
          recipient_id INTEGER NOT NULL,channel TEXT NOT NULL CHECK(channel IN ('email','phone')),
          revision INTEGER NOT NULL CHECK(revision>0),state TEXT NOT NULL CHECK(state IN ('unverified','documented','blocked')),
          destination TEXT NOT NULL,evidence TEXT NOT NULL,reason TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,kind,recipient_id,channel,revision),
          CHECK(length(trim(reason)) BETWEEN 1 AND 500),
          CHECK(state<>'documented' OR (length(trim(evidence)) BETWEEN 1 AND 1000 AND length(trim(destination))>0)))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_communication_no_{op.lower()} BEFORE {op} ON crm_communication_events
              BEGIN SELECT RAISE(ABORT,'Historial de comunicaciones protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_communication_scope BEFORE INSERT ON crm_communication_events
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_communication_events e
          WHERE e.company_id=NEW.company_id AND e.kind=NEW.kind AND e.recipient_id=NEW.recipient_id AND e.channel=NEW.channel),1)
          OR (NEW.kind='cliente' AND NOT EXISTS(SELECT 1 FROM contacts t WHERE t.company_id=NEW.company_id AND t.id=NEW.recipient_id AND t.kind='cliente'))
          OR (NEW.kind='prospecto' AND NOT EXISTS(SELECT 1 FROM crm_prospects p WHERE p.company_id=NEW.company_id AND p.id=NEW.recipient_id))
          BEGIN SELECT RAISE(ABORT,'Destinatario o revisión incompatible'); END""")
        c.execute('PRAGMA user_version=105')
    g['migrate']=migrate
    root='/api/c/{co}/crm/communications'
    app.add_api_route(root+'/{kind}/{i}',detail,methods=['GET'])
    app.add_api_route(root+'/{kind}/{i}/{channel}',edit,methods=['PUT'])

def recipient(c,co,kind,i):
    if kind=='cliente':
        v=dict(one(c,"SELECT id,name,email,phone,active FROM contacts WHERE company_id=? AND id=? AND kind='cliente'",(co,i)))
        v['blocked']=c.execute("SELECT 1 FROM crm_prospects WHERE company_id=? AND contact_id=? AND do_not_contact=1",(co,i)).fetchone() is not None
    elif kind=='prospecto':
        v=dict(one(c,"SELECT id,name,email,phone,state,do_not_contact FROM crm_prospects WHERE company_id=? AND id=?",(co,i)))
        v['active']=v['state'] in ('nuevo','cualificado')
        v['blocked']=bool(v['do_not_contact'])
    else:raise HTTPException(422,'Tipo de destinatario inválido')
    return v

def destination(v,channel):
    s=(v[channel] or '').strip()
    return s.casefold() if channel=='email' else s

def latest(c,co,kind,i,channel):
    e=c.execute("""SELECT * FROM crm_communication_events WHERE company_id=? AND kind=? AND recipient_id=? AND channel=?
      ORDER BY revision DESC LIMIT 1""",(co,kind,i,channel)).fetchone()
    return dict(e) if e else {'revision':0,'state':'unverified','destination':'','evidence':'','reason':''}

def status(c,co,kind,i,channel,v=None):
    v=recipient(c,co,kind,i) if v is None else v
    e=latest(c,co,kind,i,channel)
    dest=destination(v,channel)
    effective='unverified'
    if v['blocked'] or e['state']=='blocked':effective='blocked'
    elif not v['active']:effective='inactive'
    elif not dest:effective='missing'
    elif e['state']=='documented' and e['destination']==dest:effective='documented'
    # A recorded block on this exact destination wins, even across duplicate identities.
    if dest and c.execute("""SELECT 1 FROM crm_communication_events e WHERE e.company_id=? AND e.channel=?
      AND e.destination=? AND e.state='blocked' AND e.revision=(SELECT MAX(x.revision) FROM crm_communication_events x
      WHERE x.company_id=e.company_id AND x.kind=e.kind AND x.recipient_id=e.recipient_id AND x.channel=e.channel)""",(co,channel,dest)).fetchone():
        effective='blocked'
    return {**e,'effective_state':effective,'current_destination':dest}

def detail(co:int,kind:str,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        v=recipient(c,co,kind,i)
        return {'recipient':v,'channels':{k:status(c,co,kind,i,k,v) for k in CHANNELS},
                'history':rows(c,"""SELECT channel,revision,state,destination,evidence,reason,actor,created FROM crm_communication_events
                  WHERE company_id=? AND kind=? AND recipient_id=? ORDER BY created DESC,channel,revision DESC LIMIT 100""",(co,kind,i)),
                'note':'Evidencia registrada por el usuario, no verificación jurídica ni permiso automático de envío.'}

def edit(co:int,kind:str,i:int,channel:str,r:Request,d:dict):
    if channel not in CHANNELS or set(d)!=FIELDS or type(d['revision']) is not int or d['revision']<0 or d['state'] not in STATES:
        raise HTTPException(422,'Ficha incompatible')
    if not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500 or not isinstance(d['evidence'],str) or len(d['evidence'].strip())>1000:
        raise HTTPException(422,'Motivo o evidencia inválidos')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);v=recipient(c,co,kind,i)
        old=latest(c,co,kind,i,channel)
        if old['revision']!=d['revision']:raise HTTPException(409,'Revisión modificada')
        dest=destination(v,channel)
        if d['state']=='documented' and (not v['active'] or v['blocked'] or not dest or not d['evidence'].strip()):
            raise HTTPException(409,'Destinatario no disponible, bloqueado o sin evidencia')
        if old['state']=='blocked' and d['state']!='blocked' and not d['evidence'].strip():
            raise HTTPException(422,'Justifica documentalmente el levantamiento del bloqueo')
        if old['state']==d['state'] and old['destination']==dest and old['evidence']==d['evidence'].strip():
            raise HTTPException(409,'Sin cambios')
        rev=old['revision']+1
        c.execute("""INSERT INTO crm_communication_events(company_id,kind,recipient_id,channel,revision,state,destination,evidence,reason,actor)
          VALUES(?,?,?,?,?,?,?,?,?,?)""",(co,kind,i,channel,rev,d['state'],dest,d['evidence'].strip(),d['reason'].strip(),u['id']))
        audit(c,u,co,'crm.communication.revision',f'{kind}/{i}/{channel}/{rev}/{d["state"]}')
        return {'revision':rev,'effective_state':status(c,co,kind,i,channel,v)['effective_state']}
