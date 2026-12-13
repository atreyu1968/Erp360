"""CRM activity ledger. Manual scheduling only; never sends communications."""
from datetime import date
from fastapi import Request, HTTPException
from accounting_periods import parse_date
from crm_opportunities import access, get as opportunity, origin, latest as opportunity_latest, OPEN

from crm_acl import require_opportunity,ids
from crm_activity_planning import COLS,normalize_plan,check_overlap,activity_filter,require_activity,effective_owner,clock,overdue as is_overdue

KINDS=('tarea','llamada','correo','reunion','visita')
STATES=('pendiente','realizada','cancelada')
FIELDS={'kind','title','due_date','state','note'}
PAGE=100

def normalize(d):
    if not isinstance(d,dict) or set(d)!=FIELDS:
        raise HTTPException(422,'Ficha incompatible')
    if d['kind'] not in KINDS or d['state'] not in STATES:
        raise HTTPException(422,'Tipo o estado inválido')
    x=dict(d)
    for k,n in [('title',150),('note',1000)]:
        if not isinstance(d[k],str) or len(d[k].strip())>n or (k=='title' and not d[k].strip()):
            raise HTTPException(422,'Campo inválido: '+k)
        x[k]=d[k].strip()
    if not isinstance(d['due_date'],str):
        raise HTTPException(422,'Fecha inválida')
    x['due_date']=parse_date(d['due_date']).isoformat()
    if x['state']!='pendiente' and not x['note']:
        raise HTTPException(422,'Indica resultado o motivo')
    return x

def migrate_activities(c):
    c.execute("""CREATE TABLE IF NOT EXISTS crm_activities(
        id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
        opportunity_id INTEGER NOT NULL,created_by INTEGER NOT NULL REFERENCES users(id),
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(company_id,id),
        FOREIGN KEY(company_id,opportunity_id) REFERENCES crm_opportunities(company_id,id))""")
    c.execute("""CREATE TABLE IF NOT EXISTS crm_activity_events(
        company_id INTEGER NOT NULL,activity_id INTEGER NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
        kind TEXT NOT NULL CHECK(kind IN ('tarea','llamada','correo','reunion','visita')),
        title TEXT NOT NULL,due_date TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('pendiente','realizada','cancelada')),
        note TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),
        created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY(company_id,activity_id,revision),
        FOREIGN KEY(company_id,activity_id) REFERENCES crm_activities(company_id,id),
        CHECK(state='pendiente' OR length(trim(note))>0))""")
    c.execute("""CREATE INDEX IF NOT EXISTS crm_activities_opportunity
        ON crm_activities(company_id,opportunity_id,id)""")
    for table in ('crm_activities','crm_activity_events'):
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table}
                BEGIN SELECT RAISE(ABORT,'Historial de actividades protegido'); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS crm_activity_sequence BEFORE INSERT ON crm_activity_events
        WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_activity_events e
          WHERE e.company_id=NEW.company_id AND e.activity_id=NEW.activity_id),1)
        OR (NEW.revision=1 AND NEW.state<>'pendiente')
        OR EXISTS(SELECT 1 FROM crm_activity_events e WHERE e.company_id=NEW.company_id
          AND e.activity_id=NEW.activity_id AND e.state IN ('realizada','cancelada'))
        BEGIN SELECT RAISE(ABORT,'Secuencia de actividad incompatible'); END""")

def register_activities(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        migrate_activities(c)
        c.execute('PRAGMA user_version=97')
    g['migrate']=migrate
    root='/api/c/{co}/crm/activities'
    for method,suffix,fn in [('GET','',listing),('POST','',create),('GET','/{i}',detail),('PUT','/{i}',edit)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def get(c,co,i):
    return one(c,'SELECT * FROM crm_activities WHERE company_id=? AND id=?',(co,i))

def latest(c,co,i):
    return one(c,'SELECT * FROM crm_activity_events WHERE company_id=? AND activity_id=? ORDER BY revision DESC LIMIT 1',(co,i))

def validate_origin(c,co,opportunity_id,x):
    h=opportunity(c,co,opportunity_id)
    p=origin(c,co,h['prospect_id'],h['contact_id'])
    if x['state']!='cancelada' and x['kind']!='tarea' and p['do_not_contact']:
        raise HTTPException(409,'Origen marcado como no contactar')
    if x['state']=='pendiente':
        if opportunity_latest(c,co,opportunity_id)['stage'] not in OPEN:
            raise HTTPException(409,'Oportunidad cerrada')
        if p['state'] in ('descartado','inactivo') or (p['state']=='convertido' and not p['contact_active']):
            raise HTTPException(409,'Origen no disponible')
    return p

def event(c,u,co,i,rev,x,plan):
    c.execute('INSERT INTO crm_activity_events(company_id,activity_id,revision,kind,title,due_date,state,note,actor,'+','.join(COLS)+') VALUES('+','.join('?' for _ in range(9+len(COLS)))+')',(co,i,rev,*[x[k] for k in ('kind','title','due_date','state','note')],u['id'],*[plan[k] for k in COLS]))
    audit(c,u,co,'crm.activity.'+x['state'],f'{i}/{rev}')
    return {'id':i,'revision':rev}

def create(co:int,r:Request,d:dict):
    if set(d)-{'plan'}!=FIELDS|{'opportunity_id'} or type(d['opportunity_id']) is not int:
        raise HTTPException(422,'Oportunidad inválida')
    x=normalize({k:d[k] for k in FIELDS})
    if x['state']!='pendiente':
        raise HTTPException(422,'Una actividad comienza pendiente')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        require_opportunity(c,u,co,d['opportunity_id'])
        validate_origin(c,co,d['opportunity_id'],x)
        plan=normalize_plan(c,u,co,d['opportunity_id'],x['due_date'],d.get('plan'))
        check_overlap(c,co,d['opportunity_id'],None,plan)
        i=c.execute('INSERT INTO crm_activities(company_id,opportunity_id,created_by) VALUES(?,?,?)',
            (co,d['opportunity_id'],u['id'])).lastrowid
        return event(c,u,co,i,1,x,plan)

def edit(co:int,i:int,r:Request,d:dict):
    if set(d)-{'plan'}!=FIELDS|{'revision'} or type(d['revision']) is not int:
        raise HTTPException(422,'Revisión inválida')
    x=normalize({k:d[k] for k in FIELDS})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        h=get(c,co,i);require_activity(c,u,co,h);v=latest(c,co,i)
        if v['revision']!=d['revision'] or v['state']!='pendiente':
            raise HTTPException(409,'Revisión modificada o actividad cerrada')
        if x['state']!='pendiente' and any(x[k]!=v[k] for k in ('kind','title','due_date')):
            raise HTTPException(422,'Cierra la actividad sin modificar su planificación')
        validate_origin(c,co,h['opportunity_id'],x)
        plan=normalize_plan(c,u,co,h['opportunity_id'],x['due_date'],d.get('plan'),v,x['state']!='pendiente')
        if x['state']=='pendiente':check_overlap(c,co,h['opportunity_id'],i,plan)
        if all(x[k]==v[k] for k in FIELDS) and all(plan[k]==v[k] for k in COLS):
            raise HTTPException(409,'Sin cambios')
        return event(c,u,co,i,v['revision']+1,x,plan)

def listing(co:int,r:Request,state:str|None=None,start:str|None=None,end:str|None=None,
            opportunity_id:int|None=None,overdue:bool=False,offset:int=0):
    if (state is not None and state not in STATES) or not 0<=offset<=100000:
        raise HTTPException(422,'Filtro inválido')
    a=parse_date(start).isoformat() if start is not None else None
    b=parse_date(end).isoformat() if end is not None else None
    if a and b and a>b:raise HTTPException(422,'Intervalo inválido')
    today,now=clock()
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co)
        sql=""" FROM crm_activities t JOIN crm_activity_events e
          ON e.company_id=t.company_id AND e.activity_id=t.id
          AND e.revision=(SELECT MAX(x.revision) FROM crm_activity_events x
            WHERE x.company_id=t.company_id AND x.activity_id=t.id)
          WHERE t.company_id=?"""
        args=[co];extra,params=activity_filter(c,u,co);sql+=extra;args+=params
        for value,clause in [(state,'e.state=?'),(a,'e.due_date>=?'),(b,'e.due_date<=?'),
                             (opportunity_id,'t.opportunity_id=?')]:
            if value is not None:sql+=' AND '+clause;args.append(value)
        if overdue:sql+=" AND e.state='pendiente' AND ((e.end_utc IS NULL AND e.due_date<?) OR (e.end_utc IS NOT NULL AND e.end_utc<?))";args.extend((today,now))
        n=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0]
        items=rows(c,'SELECT t.id,t.opportunity_id,e.revision,e.kind,e.title,e.due_date,e.state,e.note,'+','.join('e.'+k for k in COLS)+sql+
            ' ORDER BY e.due_date,COALESCE(e.start_time,\'\'),t.id LIMIT ? OFFSET ?',args+[PAGE,offset])
        return {'items':[{**v,'overdue':v['state']=='pendiente' and is_overdue(v,today,now)} for v in items],
            'count':n,'offset':offset,'page_size':PAGE,'today':today}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co)
        h=get(c,co,i);require_activity(c,u,co,h);v=latest(c,co,i)
        p=ids(c,u,co);_,owner=effective_owner(c,co,h['opportunity_id'],v)
        return {'activity':{**dict(v),'id':i,'opportunity_id':h['opportunity_id'],'effective_owner_id':owner,'can_open_opportunity':p is None or h['opportunity_id'] in p},
            'history':rows(c,'SELECT * FROM crm_activity_events WHERE company_id=? AND activity_id=? ORDER BY revision DESC LIMIT 100',(co,i))}
