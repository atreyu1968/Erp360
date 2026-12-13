"""Company-scoped management budgets. No journal writes or fiscal filing."""
import hashlib,json,re
from fastapi import Request,HTTPException
from accounting_periods import get_year
from management_budget_core import compute,direction,MAX_PLAN

def register_budgets(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS management_budgets(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,year_id INTEGER NOT NULL,
          code TEXT NOT NULL,name TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,year_id,code),UNIQUE(company_id,id),
          FOREIGN KEY(company_id,year_id) REFERENCES accounting_years(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS management_budget_revisions(
          company_id INTEGER NOT NULL,budget_id INTEGER NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
          state TEXT NOT NULL CHECK(state IN ('draft','approved')),snapshot TEXT NOT NULL,
          digest TEXT NOT NULL CHECK(length(digest)=64),reason TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,budget_id,revision),
          FOREIGN KEY(company_id,budget_id) REFERENCES management_budgets(company_id,id))""")
        for table in ('management_budgets','management_budget_revisions'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table}
                BEGIN SELECT RAISE(ABORT,'Historial presupuestario protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS management_budget_sequence BEFORE INSERT ON management_budget_revisions
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM management_budget_revisions WHERE company_id=NEW.company_id AND budget_id=NEW.budget_id),1)
          OR (NEW.state='approved' AND NOT EXISTS(SELECT 1 FROM management_budget_revisions p
            WHERE p.company_id=NEW.company_id AND p.budget_id=NEW.budget_id AND p.revision=NEW.revision-1
            AND p.state='draft' AND p.actor<>NEW.actor AND p.snapshot=NEW.snapshot AND p.digest=NEW.digest))
          BEGIN SELECT RAISE(ABORT,'Secuencia presupuestaria incompatible'); END""")
        c.execute('PRAGMA user_version=90')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','/options',options),('GET','',listing),('POST','',create),
        ('GET','/{i}',detail),('PUT','/{i}',revise),('POST','/{i}/approve',approve),('GET','/{i}/comparison',comparison)]:
        app.add_api_route('/api/c/{co}/management/budgets'+suffix,fn,methods=[method])

def access(c,r,co,write=False,approval=False):
    u=auth(c,r);permit(c,u,co,'contabilidad');permit(c,u,co,'gestion',write)
    if approval:permit(c,u,co,'gestion_aprobacion',True)
    return u

def canonical(x):
    return json.dumps(x,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)
def hash_of(raw):return hashlib.sha256(raw.encode()).hexdigest()

def label(v,n):
    if not isinstance(v,str) or not 1<=len(v.strip())<=n:raise HTTPException(422,'Texto obligatorio o demasiado largo')
    return v.strip()

def normalize(c,co,year,plan,active=True):
    get_year(c,co,year)
    if not isinstance(plan,list) or not 1<=len(plan)<=MAX_PLAN:raise HTTPException(422,'Entre 1 y 5000 partidas')
    periods={r[0] for r in c.execute('SELECT id FROM accounting_periods WHERE company_id=? AND year_id=?',(co,year))}
    accounts={r['id']:r['code'] for r in c.execute('SELECT id,code FROM accounting_accounts WHERE company_id=? AND (?=0 OR active=1)',(co,int(active)))}
    centers={r[0] for r in c.execute('SELECT id FROM centers WHERE company_id=? AND (?=0 OR active=1)',(co,int(active)))}
    out=[];seen=set()
    for v in plan:
        if not isinstance(v,dict) or set(v)!={'period_id','account_id','center_id','planned_cents'} or any(type(v[k]) is not int for k in ('period_id','account_id','planned_cents')) or (v['center_id'] is not None and type(v['center_id']) is not int) or not 0<=v['planned_cents']<=10**12:
            raise HTTPException(422,'Partida inválida')
        p,a,z=v['period_id'],v['account_id'],v['center_id']
        if p not in periods or a not in accounts or (z is not None and z not in centers):raise HTTPException(404,'Cuenta, centro o período incompatible')
        direction(accounts[a])
        if (p,a,z) in seen:raise HTTPException(422,'Partida duplicada')
        seen.add((p,a,z));out.append(dict(v))
    return sorted(out,key=lambda v:(v['period_id'],v['account_id'],-1 if v['center_id'] is None else v['center_id']))

def header(c,co,i):
    return one(c,'SELECT * FROM management_budgets WHERE company_id=? AND id=?',(co,i))

def latest(c,co,i,approved=False):
    return c.execute('SELECT * FROM management_budget_revisions WHERE company_id=? AND budget_id=?'+(" AND state='approved'" if approved else '')+' ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()

def verified(row):
    if not row or hash_of(row['snapshot'])!=row['digest']:raise HTTPException(503,'Presupuesto no verificable')
    try:d=json.loads(row['snapshot'])
    except ValueError:raise HTTPException(503,'Presupuesto no verificable')
    if not isinstance(d,dict) or set(d)!={'year_id','items','currency'} or d['currency']!='EUR' or type(d['year_id']) is not int or not isinstance(d['items'],list):raise HTTPException(503,'Presupuesto incompatible')
    return d

def save_revision(c,u,co,i,rev,state,snapshot,reason):
    raw=canonical(snapshot);sha=hash_of(raw)
    c.execute('INSERT INTO management_budget_revisions(company_id,budget_id,revision,state,snapshot,digest,reason,actor) VALUES(?,?,?,?,?,?,?,?)',
      (co,i,rev,state,raw,sha,reason,u['id']))
    audit(c,u,co,'management.budget.'+state,f'{i}/{rev}')
    return {'id':i,'revision':rev,'state':state,'digest':sha}

def options(co:int,r:Request,year_id:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        years=rows(c,'SELECT id,label,start_date,end_date,status FROM accounting_years WHERE company_id=? ORDER BY start_date DESC',(co,))
        if year_id is None:year_id=years[0]['id'] if years else None
        if year_id is not None:get_year(c,co,year_id)
        return {'year_id':year_id,'years':years,'periods':rows(c,'SELECT id,ordinal,start_date,end_date FROM accounting_periods WHERE company_id=? AND year_id=? ORDER BY ordinal',(co,year_id)),
            'accounts':rows(c,"SELECT id,code,name FROM accounting_accounts WHERE company_id=? AND active=1 AND substr(code,1,1) IN ('6','7') ORDER BY code",(co,)),
            'centers':rows(c,'SELECT id,code,name FROM centers WHERE company_id=? AND active=1 ORDER BY code',(co,))}

def listing(co:int,r:Request,year_id:int,offset:int=0):
    if offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);get_year(c,co,year_id)
        return {'items':rows(c,"""SELECT b.id,b.code,b.name,b.created,(SELECT MAX(revision) FROM management_budget_revisions v WHERE v.company_id=b.company_id AND v.budget_id=b.id) revision,
          (SELECT MAX(revision) FROM management_budget_revisions v WHERE v.company_id=b.company_id AND v.budget_id=b.id AND v.state='approved') approved_revision
          FROM management_budgets b WHERE b.company_id=? AND b.year_id=? ORDER BY b.code LIMIT 100 OFFSET ?""",(co,year_id,offset))}

def create(co:int,r:Request,d:dict):
    if set(d)!={'year_id','code','name','items','reason'} or type(d['year_id']) is not int or not isinstance(d['code'],str) or not re.fullmatch(r'[A-Z0-9_-]{1,35}',d['code']):raise HTTPException(422,'Escenario inválido')
    name=label(d['name'],150);reason=label(d['reason'],500)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);year=d['year_id']
        items=normalize(c,co,year,d['items'])
        if c.execute('SELECT 1 FROM management_budgets WHERE company_id=? AND year_id=? AND code=?',(co,year,d['code'])).fetchone():raise HTTPException(409,'Código duplicado')
        i=c.execute('INSERT INTO management_budgets(company_id,year_id,code,name,actor) VALUES(?,?,?,?,?)',(co,year,d['code'],name,u['id'])).lastrowid
        return save_revision(c,u,co,i,1,'draft',{'year_id':year,'items':items,'currency':'EUR'},reason)

def detail(co:int,i:int,r:Request,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);b=header(c,co,i);head=latest(c,co,i)
        v=head if revision is None else one(c,'SELECT * FROM management_budget_revisions WHERE company_id=? AND budget_id=? AND revision=?',(co,i,revision))
        d=verified(v)
        if d['year_id']!=b['year_id']:raise HTTPException(503,'Ejercicio incompatible')
        approved=latest(c,co,i,True)
        return {'budget':dict(b),'snapshot':d,'revision':v['revision'],'state':v['state'],'digest':v['digest'],'actor':v['actor'],
            'latest_revision':head['revision'],'approved_revision':approved['revision'] if approved else None,
            'own_revision':u['id']==v['actor'],'history':rows(c,'SELECT revision,state,actor,reason,digest,created FROM management_budget_revisions WHERE company_id=? AND budget_id=? ORDER BY revision DESC LIMIT 100',(co,i))}

def revise(co:int,i:int,r:Request,d:dict):
    if set(d)!={'revision','items','reason'} or type(d['revision']) is not int:raise HTTPException(422,'Revisión inválida')
    reason=label(d['reason'],500)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);b=header(c,co,i);v=latest(c,co,i)
        if d['revision']!=v['revision']:raise HTTPException(409,'Revisión modificada')
        old=verified(v);items=normalize(c,co,b['year_id'],d['items'])
        if items==old['items']:raise HTTPException(409,'No hay cambios')
        return save_revision(c,u,co,i,v['revision']+1,'draft',{'year_id':b['year_id'],'items':items,'currency':'EUR'},reason)

def approve(co:int,i:int,r:Request,d:dict):
    if set(d)!={'revision','digest','reason'} or type(d['revision']) is not int or not isinstance(d['digest'],str):raise HTTPException(422,'Revisión inválida')
    reason=label(d['reason'],500)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,approval=True);b=header(c,co,i);v=latest(c,co,i)
        if d['revision']!=v['revision'] or d['digest']!=v['digest'] or v['state']!='draft':raise HTTPException(409,'Revisión modificada o no aprobable')
        if u['id']==v['actor']:raise HTTPException(403,'Se requiere otro responsable')
        x=verified(v)
        if x['year_id']!=b['year_id'] or normalize(c,co,b['year_id'],x['items'])!=x['items']:raise HTTPException(503,'Presupuesto incompatible')
        return save_revision(c,u,co,i,v['revision']+1,'approved',x,reason)

def comparison(co:int,i:int,r:Request,revision:int|None=None,as_of:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);b=header(c,co,i)
        v=latest(c,co,i,True) if revision is None else one(c,'SELECT * FROM management_budget_revisions WHERE company_id=? AND budget_id=? AND revision=?',(co,i,revision))
        if v is None:raise HTTPException(409,'No existe presupuesto aprobado; selecciona una revisión para simular')
        x=verified(v)
        if x['year_id']!=b['year_id'] or normalize(c,co,b['year_id'],x['items'],False)!=x['items']:raise HTTPException(503,'Presupuesto histórico incompatible')
        return {'budget_id':i,'revision':v['revision'],'state':v['state'],'digest':v['digest'],
                **compute(c,co,b['year_id'],x['items'],as_of)}
