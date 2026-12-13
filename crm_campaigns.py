"""Company-scoped marketing campaign registry. Planning only: no message delivery."""
import re
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from crm_opportunities import access
from crm_teams import admin,eligible
from crm_acl import require_global

STATES=('borrador','planificada','activa','pausada','finalizada','cancelada')
TRANSITIONS={'borrador':('borrador','planificada','cancelada'),'planificada':('planificada','borrador','activa','cancelada'),
             'activa':('activa','pausada','finalizada','cancelada'),'pausada':('pausada','activa','finalizada','cancelada')}
CHANNELS=('email','telefono','presencial','digital','mixta','otra')
FIELDS={'name','objective','channel','start_date','end_date','budget_cents','center_id','owner_id','state','reason'}
PAGE=100

def register_campaigns(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_campaigns(
            id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
            code TEXT NOT NULL COLLATE NOCASE,created_by INTEGER NOT NULL REFERENCES users(id),
            created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(company_id,id),UNIQUE(company_id,code))""")
        c.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_events(
            company_id INTEGER NOT NULL,campaign_id INTEGER NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
            name TEXT NOT NULL,objective TEXT NOT NULL,channel TEXT NOT NULL CHECK(channel IN ('email','telefono','presencial','digital','mixta','otra')),
            start_date TEXT NOT NULL,end_date TEXT NOT NULL CHECK(end_date>=start_date),
            budget_cents INTEGER NOT NULL CHECK(budget_cents BETWEEN 0 AND 1000000000000),
            center_id INTEGER REFERENCES centers(id),owner_id INTEGER REFERENCES users(id),
            state TEXT NOT NULL CHECK(state IN ('borrador','planificada','activa','pausada','finalizada','cancelada')),
            reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 500),
            actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(company_id,campaign_id,revision),
            FOREIGN KEY(company_id,campaign_id) REFERENCES crm_campaigns(company_id,id))""")
        for t in ('crm_campaigns','crm_campaign_events'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t}
                    BEGIN SELECT RAISE(ABORT,'Historial de campañas protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_campaign_sequence BEFORE INSERT ON crm_campaign_events
            WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_campaign_events e
              WHERE e.company_id=NEW.company_id AND e.campaign_id=NEW.campaign_id),1)
            OR (NEW.revision=1 AND NEW.state<>'borrador')
            OR EXISTS(SELECT 1 FROM crm_campaign_events e WHERE e.company_id=NEW.company_id AND e.campaign_id=NEW.campaign_id
              AND e.state IN ('finalizada','cancelada'))
            OR (NEW.center_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM centers WHERE id=NEW.center_id AND company_id=NEW.company_id))
            BEGIN SELECT RAISE(ABORT,'Campaña o revisión incompatible'); END""")
        c.execute('PRAGMA user_version=103')
    g['migrate']=migrate
    root='/api/c/{co}/crm/campaigns'
    for method,suffix,fn in [('GET','/options',options),('GET','',listing),('POST','',create),('GET','/{i}',detail),('PUT','/{i}',edit)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def normalize(d):
    if set(d)!=FIELDS:raise HTTPException(422,'Ficha incompatible')
    x=dict(d)
    for k,n in [('name',150),('objective',2000),('reason',500)]:
        if not isinstance(x[k],str) or not 1<=len(x[k].strip())<=n:raise HTTPException(422,'Campo inválido: '+k)
        x[k]=x[k].strip()
    if x['state'] not in STATES or x['channel'] not in CHANNELS:raise HTTPException(422,'Estado o canal inválido')
    for k in ('start_date','end_date'):
        if not isinstance(x[k],str):raise HTTPException(422,'Fecha inválida')
        x[k]=parse_date(x[k]).isoformat()
    if x['end_date']<x['start_date']:raise HTTPException(422,'Intervalo de campaña inválido')
    if type(x['budget_cents']) is not int or not 0<=x['budget_cents']<=10**12:
        raise HTTPException(422,'Presupuesto inválido')
    if any(x[k] is not None and (type(x[k]) is not int or x[k]<=0) for k in ('center_id','owner_id')):
        raise HTTPException(422,'Identificador inválido')
    return x

def verify(c,co,x):
    if x['center_id'] is not None:
        one(c,'SELECT id FROM centers WHERE company_id=? AND id=? AND active=1',(co,x['center_id']))
    if x['owner_id'] is not None and not eligible(c,co,x['owner_id']):
        raise HTTPException(409,'Responsable sin permisos comerciales vigentes')
    if x['state'] in ('planificada','activa','pausada') and x['owner_id'] is None:
        raise HTTPException(422,'La campaña requiere un responsable')

def get(c,co,i):
    h=one(c,'SELECT * FROM crm_campaigns WHERE company_id=? AND id=?',(co,i))
    e=one(c,'SELECT * FROM crm_campaign_events WHERE company_id=? AND campaign_id=? ORDER BY revision DESC LIMIT 1',(co,i))
    return {**dict(e),'id':h['id'],'code':h['code']}

def write(c,u,co,i,rev,x):
    keys=('name','objective','channel','start_date','end_date','budget_cents','center_id','owner_id','state','reason')
    c.execute('INSERT INTO crm_campaign_events(company_id,campaign_id,revision,'+','.join(keys)+',actor) VALUES('+','.join('?' for _ in range(14))+')',(co,i,rev,*[x[k] for k in keys],u['id']))
    audit(c,u,co,'crm.campaign.'+x['state'],f'{i}/{rev}')
    return {'id':i,'revision':rev}

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');admin(c,r,co)
        users=rows(c,'SELECT u.id,u.email FROM users u JOIN memberships m ON m.user_id=u.id WHERE m.company_id=? ORDER BY u.email,u.id',(co,))
        return {'users':[v for v in users if eligible(c,co,v['id'])],
                'centers':rows(c,'SELECT id,code,name FROM centers WHERE company_id=? AND active=1 ORDER BY name,id',(co,))}

def listing(co:int,r:Request,state:str|None=None,q:str='',offset:int=0):
    if (state is not None and state not in STATES) or len(q)>150 or not 0<=offset<=10000:
        raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        sql=""" FROM crm_campaigns h JOIN crm_campaign_events e ON e.company_id=h.company_id AND e.campaign_id=h.id
            AND e.revision=(SELECT MAX(x.revision) FROM crm_campaign_events x WHERE x.company_id=e.company_id AND x.campaign_id=e.campaign_id)
            WHERE h.company_id=?"""
        args=[co]
        counts={k:0 for k in STATES}
        for v in c.execute('SELECT e.state,COUNT(*) n'+sql+' GROUP BY e.state',args):counts[v['state']]=v['n']
        if state is not None:sql+=' AND e.state=?';args.append(state)
        if q.strip():sql+=' AND (instr(lower(e.name),lower(?))>0 OR instr(lower(h.code),lower(?))>0)';args.extend([q.strip(),q.strip()])
        n=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0]
        total=c.execute('SELECT COALESCE(SUM(e.budget_cents),0)'+sql,args).fetchone()[0]
        items=rows(c,'SELECT h.id,h.code,e.name,e.channel,e.start_date,e.end_date,e.budget_cents,e.center_id,e.owner_id,e.state,e.revision'+sql+' ORDER BY e.start_date DESC,h.id DESC LIMIT ? OFFSET ?',args+[PAGE,offset])
        return {'items':items,'counts':counts,'count':n,'budget_cents':total,'offset':offset,'page_size':PAGE,
            'note':'Presupuestos previstos, no gastos contabilizados. Activar una campaña no envía comunicaciones.'}

def create(co:int,r:Request,d:dict):
    if not isinstance(d.get('code'),str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,30}',d['code']):
        raise HTTPException(422,'Código inválido')
    x=normalize({k:v for k,v in d.items() if k!='code'})
    if x['state']!='borrador':raise HTTPException(422,'La campaña comienza en borrador')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);verify(c,co,x)
        if c.execute('SELECT 1 FROM crm_campaigns WHERE company_id=? AND code=?',(co,d['code'])).fetchone():
            raise HTTPException(409,'Código duplicado')
        if c.execute('SELECT COUNT(*) FROM crm_campaigns WHERE company_id=?',(co,)).fetchone()[0]>=10000:
            raise HTTPException(409,'Límite de campañas alcanzado')
        i=c.execute('INSERT INTO crm_campaigns(company_id,code,created_by) VALUES(?,?,?)',(co,d['code'].upper(),u['id'])).lastrowid
        return write(c,u,co,i,1,x)

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        return {'campaign':get(c,co,i),'history':rows(c,'SELECT * FROM crm_campaign_events WHERE company_id=? AND campaign_id=? ORDER BY revision DESC LIMIT 100',(co,i))}

def edit(co:int,i:int,r:Request,d:dict):
    if type(d.get('revision')) is not int:raise HTTPException(422,'Revisión inválida')
    x=normalize({k:v for k,v in d.items() if k!='revision'})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);old=get(c,co,i)
        if old['revision']!=d['revision']:raise HTTPException(409,'Revisión modificada')
        if x['state'] not in TRANSITIONS.get(old['state'],()):raise HTTPException(409,'Transición no permitida')
        if x['state'] in ('finalizada','cancelada'):
            if any(x[k]!=old[k] for k in FIELDS-{'state','reason'}):raise HTTPException(422,'Cierra sin modificar la planificación')
        else:verify(c,co,x)
        if all(x[k]==old[k] for k in FIELDS-{'reason'}):raise HTTPException(409,'Sin cambios')
        return write(c,u,co,i,old['revision']+1,x)
