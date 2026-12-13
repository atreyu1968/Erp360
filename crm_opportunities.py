"""Commercial estimates, not orders, invoices, recognized income or automatic forecasts."""
from datetime import date
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from crm_prospects import access as crm_access
from crm_acl import require_global,require_opportunity,filter_sql

OPEN=('deteccion','propuesta','negociacion')
STAGES=(*OPEN,'ganada','perdida')
FIELDS={'title','amount_cents','probability_bp','expected_close','stage','reason'}
MAX_AMOUNT=10**12
MAX_OPPORTUNITIES=10000

def register_opportunities(g):
    globals().update({k:g[k] for k in ('app','db','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_opportunities(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          prospect_id INTEGER,contact_id INTEGER REFERENCES contacts(id),
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,id),FOREIGN KEY(company_id,prospect_id) REFERENCES crm_prospects(company_id,id),
          CHECK((prospect_id IS NULL)<>(contact_id IS NULL)))""")
        c.execute("""CREATE TABLE IF NOT EXISTS crm_opportunity_events(
          company_id INTEGER NOT NULL,opportunity_id INTEGER NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
          title TEXT NOT NULL,amount_cents INTEGER NOT NULL CHECK(amount_cents BETWEEN 0 AND 1000000000000),
          probability_bp INTEGER NOT NULL CHECK(probability_bp BETWEEN 0 AND 10000),
          expected_close TEXT NOT NULL,stage TEXT NOT NULL CHECK(stage IN ('deteccion','propuesta','negociacion','ganada','perdida')),
          closed_date TEXT,reason TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,opportunity_id,revision),
          FOREIGN KEY(company_id,opportunity_id) REFERENCES crm_opportunities(company_id,id),
          CHECK((stage IN ('ganada','perdida'))=(closed_date IS NOT NULL)),
          CHECK((stage='ganada' AND probability_bp=10000) OR (stage='perdida' AND probability_bp=0) OR (stage IN ('deteccion','propuesta','negociacion') AND probability_bp<10000)))""")
        for table in ('crm_opportunities','crm_opportunity_events'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table}
                BEGIN SELECT RAISE(ABORT,'Historial de oportunidades protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_opportunity_scope BEFORE INSERT ON crm_opportunities
          WHEN (NEW.contact_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM contacts t WHERE t.company_id=NEW.company_id AND t.id=NEW.contact_id AND t.kind='cliente' AND t.active=1))
          OR (NEW.prospect_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM crm_prospects p WHERE p.company_id=NEW.company_id AND p.id=NEW.prospect_id AND p.state IN ('nuevo','cualificado')))
          BEGIN SELECT RAISE(ABORT,'Origen de oportunidad incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_opportunity_sequence BEFORE INSERT ON crm_opportunity_events
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_opportunity_events e WHERE e.company_id=NEW.company_id AND e.opportunity_id=NEW.opportunity_id),1)
          OR (NEW.revision=1 AND NEW.stage<>'deteccion')
          OR EXISTS(SELECT 1 FROM crm_opportunity_events e WHERE e.company_id=NEW.company_id AND e.opportunity_id=NEW.opportunity_id AND e.stage IN ('ganada','perdida'))
          BEGIN SELECT RAISE(ABORT,'Secuencia de oportunidad incompatible'); END""")
        c.execute('CREATE INDEX IF NOT EXISTS crm_opportunities_company ON crm_opportunities(company_id,id)')
        c.execute("""CREATE INDEX IF NOT EXISTS crm_wins_month ON crm_opportunity_events(company_id,substr(closed_date,1,7),opportunity_id)
            WHERE stage='ganada'""")
        c.execute('PRAGMA user_version=96')
    g['migrate']=migrate
    root='/api/c/{co}/crm/opportunities'
    for method,suffix,fn in [('GET','/options',options),('GET','',listing),('POST','',create),('GET','/{i}',detail),('PUT','/{i}',edit)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def access(c,r,co,write=False):
    u=crm_access(c,r,co,write);permit(c,u,co,'clientes');return u

def normalize(d):
    if not isinstance(d,dict) or set(d)!=FIELDS:raise HTTPException(422,'Ficha incompatible')
    out=dict(d)
    for k,n in [('title',150),('reason',500)]:
        if not isinstance(d[k],str) or not 1<=len(d[k].strip())<=n:raise HTTPException(422,'Campo inválido: '+k)
        out[k]=d[k].strip()
    if type(d['amount_cents']) is not int or not 0<=d['amount_cents']<=MAX_AMOUNT or type(d['probability_bp']) is not int or not 0<=d['probability_bp']<=10000:raise HTTPException(422,'Importe o probabilidad inválidos')
    if not isinstance(d['expected_close'],str):raise HTTPException(422,'Fecha inválida')
    out['expected_close']=parse_date(d['expected_close']).isoformat()
    stage=d['stage'];bp=d['probability_bp']
    if stage not in STAGES or (stage=='ganada' and bp!=10000) or (stage=='perdida' and bp!=0) or (stage in OPEN and bp==10000):raise HTTPException(422,'Estado y probabilidad incompatibles')
    return out

def origin(c,co,prospect_id,contact_id,creation=False):
    if (prospect_id is None)==(contact_id is None):raise HTTPException(422,'Selecciona un único origen')
    if prospect_id is not None:
        p=one(c,'SELECT id,name,state,contact_id,do_not_contact FROM crm_prospects WHERE company_id=? AND id=?',(co,prospect_id))
        if creation and p['state'] not in ('nuevo','cualificado'):raise HTTPException(409,'Prospecto no disponible para nuevas oportunidades')
        contact_id=p['contact_id']
        contact=c.execute("SELECT id,name,active FROM contacts WHERE company_id=? AND id=? AND kind='cliente'",(co,contact_id)).fetchone() if contact_id is not None else None
        return {'kind':'prospecto','id':p['id'],'name':p['name'],'state':p['state'],'do_not_contact':bool(p['do_not_contact']),
            'resolved_contact_id':contact['id'] if contact else None,'contact_active':bool(contact and contact['active'])}
    t=one(c,"SELECT id,name,active FROM contacts WHERE company_id=? AND id=? AND kind='cliente'",(co,contact_id))
    if creation and not t['active']:raise HTTPException(409,'Cliente inactivo')
    return {'kind':'cliente','id':t['id'],'name':t['name'],'state':'activo' if t['active'] else 'inactivo','do_not_contact':None,
        'resolved_contact_id':t['id'],'contact_active':bool(t['active'])}

def latest(c,co,i):
    return one(c,'SELECT * FROM crm_opportunity_events WHERE company_id=? AND opportunity_id=? ORDER BY revision DESC LIMIT 1',(co,i))

def get(c,co,i):
    return one(c,'SELECT * FROM crm_opportunities WHERE company_id=? AND id=?',(co,i))

def event(c,u,co,i,rev,x):
    closed=date.today().isoformat() if x['stage'] not in OPEN else None
    c.execute("""INSERT INTO crm_opportunity_events(company_id,opportunity_id,revision,title,amount_cents,probability_bp,expected_close,stage,closed_date,reason,actor)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(co,i,rev,*[x[k] for k in ('title','amount_cents','probability_bp','expected_close','stage')],closed,x['reason'],u['id']))
    audit(c,u,co,'crm.opportunity.'+x['stage'],f'{i}/{rev}')
    return {'id':i,'revision':rev}

def weighted(amount,bp):return (amount*bp+5000)//10000

def options(co:int,r:Request,q:str=''):
    if len(q)>150:raise HTTPException(422,'Búsqueda demasiado larga')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        return {'prospects':rows(c,"""SELECT id,name,state FROM crm_prospects WHERE company_id=? AND state IN ('nuevo','cualificado')
          AND instr(lower(name),lower(?))>0 ORDER BY name,id LIMIT 100""",(co,q.strip())),
          'contacts':rows(c,"""SELECT id,name FROM contacts WHERE company_id=? AND kind='cliente' AND active=1
          AND instr(lower(name),lower(?))>0 ORDER BY name,id LIMIT 100""",(co,q.strip()))}

def listing(co:int,r:Request,stage:str|None=None,q:str='',offset:int=0):
    if (stage is not None and stage not in STAGES) or len(q)>150 or offset<0:raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co)
        sql=""" FROM crm_opportunities o JOIN crm_opportunity_events e ON e.company_id=o.company_id AND e.opportunity_id=o.id
          AND e.revision=(SELECT MAX(x.revision) FROM crm_opportunity_events x WHERE x.company_id=o.company_id AND x.opportunity_id=o.id)
          WHERE o.company_id=?"""
        args=[co];extra,params=filter_sql(c,u,co,'o.id');sql+=extra;args+=params
        counts={k:{'count':0,'amount_cents':0,'weighted_cents':0} for k in STAGES}
        for v in c.execute("SELECT e.stage,COUNT(*) n,SUM(e.amount_cents) amount,SUM((e.amount_cents*e.probability_bp+5000)/10000) weighted"+sql+" GROUP BY e.stage",args):
            counts[v['stage']]={'count':v['n'],'amount_cents':v['amount'],'weighted_cents':v['weighted']}
        if stage is not None:sql+=' AND e.stage=?';args.append(stage)
        if q.strip():sql+=' AND instr(lower(e.title),lower(?))>0';args.append(q.strip())
        n=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0]
        result=[]
        for v in rows(c,'SELECT o.id,o.prospect_id,o.contact_id,e.revision,e.title,e.amount_cents,e.probability_bp,e.expected_close,e.stage,e.closed_date'+sql+' ORDER BY o.id DESC LIMIT 100 OFFSET ?',args+[offset]):
            result.append({**v,'origin':origin(c,co,v['prospect_id'],v['contact_id']),'weighted_cents':weighted(v['amount_cents'],v['probability_bp']),
                'overdue':v['stage'] in OPEN and v['expected_close']<date.today().isoformat()})
        return {'items':result,'count':n,'offset':offset,'stages':counts,
            'open_amount_cents':sum(counts[k]['amount_cents'] for k in OPEN),'open_weighted_cents':sum(counts[k]['weighted_cents'] for k in OPEN),
            'note':'Importes estimados sin impuestos; probabilidades manuales. Los totales incluyen las oportunidades autorizadas y no equivalen a ventas.'}

def create(co:int,r:Request,d:dict):
    if set(d)!=FIELDS|{'prospect_id','contact_id'} or any(d[k] is not None and type(d[k]) is not int for k in ('prospect_id','contact_id')):raise HTTPException(422,'Origen inválido')
    x=normalize({k:d[k] for k in FIELDS})
    if x['stage']!='deteccion':raise HTTPException(422,'Una oportunidad comienza en detección')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);require_global(c,u,co)
        origin(c,co,d['prospect_id'],d['contact_id'],True)
        if c.execute('SELECT COUNT(*) FROM crm_opportunities WHERE company_id=?',(co,)).fetchone()[0]>=MAX_OPPORTUNITIES:raise HTTPException(409,'Límite de oportunidades alcanzado')
        i=c.execute('INSERT INTO crm_opportunities(company_id,prospect_id,contact_id,created_by) VALUES(?,?,?,?)',(co,d['prospect_id'],d['contact_id'],u['id'])).lastrowid
        return event(c,u,co,i,1,x)

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_opportunity(c,u,co,i);h=get(c,co,i);v=latest(c,co,i)
        return {'opportunity':{**dict(v),'id':i,'origin':origin(c,co,h['prospect_id'],h['contact_id']),
            'weighted_cents':weighted(v['amount_cents'],v['probability_bp'])},
            'history':rows(c,'SELECT revision,title,stage,amount_cents,probability_bp,expected_close,closed_date,reason,actor,created FROM crm_opportunity_events WHERE company_id=? AND opportunity_id=? ORDER BY revision DESC LIMIT 100',(co,i))}

def edit(co:int,i:int,r:Request,d:dict):
    if set(d)!=FIELDS|{'revision'} or type(d['revision']) is not int:raise HTTPException(422,'Revisión inválida')
    x=normalize({k:d[k] for k in FIELDS})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);require_opportunity(c,u,co,i);h=get(c,co,i);v=latest(c,co,i)
        if v['revision']!=d['revision'] or v['stage'] not in OPEN:raise HTTPException(409,'Revisión modificada o cerrada')
        p=origin(c,co,h['prospect_id'],h['contact_id'])
        if x['stage']!='perdida' and (p['state'] in ('descartado','inactivo') or (p['state']=='convertido' and not p['contact_active'])):raise HTTPException(409,'Origen no disponible: revisa el cliente o cierra como perdida')
        if x['stage']=='ganada' and not p['contact_active']:raise HTTPException(409,'Convierte el prospecto en cliente activo antes de cerrar como ganada')
        if all(v[k]==x[k] for k in FIELDS-{'reason'}):raise HTTPException(409,'Sin cambios')
        return event(c,u,co,i,v['revision']+1,x)
