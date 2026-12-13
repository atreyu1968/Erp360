"""Synthetic contribution simulations. Never a statutory calculation or filing."""
import hashlib,json
from fastapi import Request,HTTPException
from payroll import access
from payroll_agreements import code,label,effective
from payroll_concepts import draft,latest as input_latest,read_snapshot,stale
from hr_periods import bounds

MAX=100000000
def register_contributions(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_contribution_rules(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),profile TEXT NOT NULL,code TEXT NOT NULL,
          label TEXT NOT NULL,effective TEXT NOT NULL,base_code TEXT NOT NULL,min_cents INTEGER NOT NULL CHECK(min_cents BETWEEN 0 AND 100000000),
          max_cents INTEGER NOT NULL CHECK(max_cents BETWEEN min_cents AND 100000000),
          worker_ppm INTEGER NOT NULL CHECK(worker_ppm BETWEEN 0 AND 1000000),employer_ppm INTEGER NOT NULL CHECK(employer_ppm BETWEEN 0 AND 1000000),
          active INTEGER NOT NULL CHECK(active IN (0,1)),source TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(company_id,profile,code,effective))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_contribution_chronology BEFORE INSERT ON payroll_contribution_rules
          WHEN EXISTS(SELECT 1 FROM payroll_contribution_rules WHERE company_id=NEW.company_id AND profile=NEW.profile AND code=NEW.code AND effective>=NEW.effective)
          BEGIN SELECT RAISE(ABORT,'Vigencia no posterior'); END""")
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_contribution_simulations(
          company_id INTEGER NOT NULL,draft_id INTEGER NOT NULL REFERENCES payroll_drafts(id),revision INTEGER NOT NULL CHECK(revision>0),
          input_revision INTEGER NOT NULL,snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,draft_id,revision),
          FOREIGN KEY(company_id,draft_id,input_revision) REFERENCES payroll_input_events(company_id,draft_id,revision))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_contribution_simulation_scope BEFORE INSERT ON payroll_contribution_simulations
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM payroll_contribution_simulations WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id),1)
          OR NEW.input_revision<>(SELECT MAX(revision) FROM payroll_input_events WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id)
          OR NOT EXISTS(SELECT 1 FROM payroll_drafts d JOIN hr_closed_periods p ON p.company_id=d.company_id AND p.month=d.month
            JOIN hr_period_events e ON e.company_id=d.company_id AND e.month=d.month AND e.revision=d.period_revision AND e.state='closed'
            WHERE d.id=NEW.draft_id AND d.company_id=NEW.company_id AND d.state='draft'
            AND e.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=p.company_id AND q.month=p.month))
          BEGIN SELECT RAISE(ABORT,'Simulación incompatible'); END""")
        for t in ('payroll_contribution_rules','payroll_contribution_simulations'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t}
                  BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute('PRAGMA user_version=77')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','/contributions/catalog',catalog),('POST','/contributions/catalog',create_rule),
      ('GET','/{i}/contributions',detail),('POST','/{i}/contributions',simulate)]:
        app.add_api_route('/api/c/{co}/payroll'+suffix,fn,methods=[method])
def rule_rows(c,co,day,profile):
    data=rows(c,"""SELECT id,profile,code,label,effective,base_code,min_cents,max_cents,worker_ppm,employer_ppm,active,source
      FROM payroll_contribution_rules p WHERE company_id=? AND effective<=? AND (? IS NULL OR profile=?)
      AND effective=(SELECT MAX(q.effective) FROM payroll_contribution_rules q WHERE q.company_id=p.company_id
        AND q.profile=p.profile AND q.code=p.code AND q.effective<=?) ORDER BY profile,code LIMIT 1001""",(co,day,profile,profile,day))
    if len(data)>1000:raise HTTPException(422,'Catálogo demasiado extenso')
    return data
def catalog(co:int,r:Request,month:str,profile:str|None=None):
    a,_,_,_=bounds(month,'UTC')
    if profile is not None:code(profile)
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'items':rule_rows(c,co,a,profile),'as_of':a,'laboratory':True}
def create_rule(co:int,r:Request,d:dict):
    fields={'profile','code','label','effective','base_code','min_cents','max_cents','worker_ppm','employer_ppm','active','source'}
    if set(d)!=fields:raise HTTPException(422,'Campos inválidos')
    p,k,b=(code(d[x]) for x in ('profile','code','base_code'))
    day=effective(d['effective']);n=label(d['label']);src=label(d['source'],500)
    for name,hi in [('min_cents',MAX),('max_cents',MAX),('worker_ppm',1000000),('employer_ppm',1000000)]:
        if type(d[name]) is not int or not 0<=d[name]<=hi:raise HTTPException(422,'Valor numérico inválido')
    if d['min_cents']>d['max_cents'] or type(d['active']) is not bool:raise HTTPException(422,'Límites o estado inválidos')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        if c.execute('SELECT 1 FROM payroll_contribution_rules WHERE company_id=? AND profile=? AND code=? AND effective>=?',(co,p,k,day)).fetchone():raise HTTPException(409,'Vigencia no posterior')
        j=c.execute("""INSERT INTO payroll_contribution_rules(company_id,profile,code,label,effective,base_code,min_cents,max_cents,worker_ppm,employer_ppm,active,source,actor)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",(co,p,k,n,day,b,d['min_cents'],d['max_cents'],d['worker_ppm'],d['employer_ppm'],int(d['active']),src,u['id'])).lastrowid
        audit(c,u,co,'payroll.contribution.rule',j);return {'id':j}
def last(c,co,i):
    return c.execute('SELECT * FROM payroll_contribution_simulations WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
def verified(x):
    if not x:return None
    if hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise HTTPException(503,'Simulación no verificable')
    return json.loads(x['snapshot'])
def calculate(rules,bases):
    if not rules or len(rules)>100 or set(bases)!={x['base_code'] for x in rules}:raise HTTPException(422,'Introduce una base por cada código requerido')
    result=[]
    for rule in rules:
        base=bases[rule['base_code']]
        if type(base) is not int or not rule['min_cents']<=base<=rule['max_cents']:raise HTTPException(422,'Base fuera de límites para '+rule['code'])
        result.append({**rule,'base_cents':base,'worker_cents':(base*rule['worker_ppm']+500000)//1000000,
          'employer_cents':(base*rule['employer_ppm']+500000)//1000000})
    return result
def detail(co:int,i:int,r:Request,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=draft(c,co,i);x=last(c,co,i);current_revision=x['revision'] if x else 0
        if revision is not None:x=one(c,'SELECT * FROM payroll_contribution_simulations WHERE company_id=? AND draft_id=? AND revision=?',(co,i,revision))
        data=verified(x);inp=input_latest(c,co,i)
        catalog=rule_rows(c,co,d['month']+'-01',None)
        outdated=bool(data and (stale(c,d) or d['state']!='draft' or not inp or inp['revision']!=x['input_revision'] or
          [r['id'] for r in catalog if r['profile']==data['profile'] and r['active']]!=[r['id'] for r in data['lines']]))
        return {'month':d['month'],'revision':current_revision,'input_revision':inp['revision'] if inp else 0,'simulation':data,
          'outdated':outdated,'editable':revision is None and d['state']=='draft' and not stale(c,d) and bool(inp),
          'catalog':catalog,'history':rows(c,'SELECT revision,input_revision,digest,actor,created FROM payroll_contribution_simulations WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 100',(co,i))}
def simulate(co:int,i:int,r:Request,d:dict):
    if set(d)!={'revision','input_revision','profile','rule_ids','bases'} or any(type(d[k]) is not int for k in ('revision','input_revision')) or not isinstance(d['rule_ids'],list) or len(d['rule_ids'])>100 or any(type(v) is not int for v in d['rule_ids']) or not isinstance(d['bases'],dict) or len(d['bases'])>100:raise HTTPException(422,'Simulación inválida')
    profile=code(d['profile'])
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);h=draft(c,co,i);x=last(c,co,i);inp=input_latest(c,co,i)
        if h['state']!='draft' or stale(c,h):raise HTTPException(409,'Borrador no editable')
        if d['revision']!=(x['revision'] if x else 0) or not inp or d['input_revision']!=inp['revision']:raise HTTPException(409,'Entradas modificadas o inexistentes')
        if not read_snapshot(inp):raise HTTPException(409,'Guarda conceptos retributivos antes de simular')
        rules=[v for v in rule_rows(c,co,h['month']+'-01',profile) if v['active']]
        if d['rule_ids']!=[v['id'] for v in rules]:raise HTTPException(409,'Parámetros modificados')
        lines=calculate(rules,d['bases'])
        data={'profile':profile,'month':h['month'],'input_revision':inp['revision'],'input_digest':inp['digest'],
          'lines':lines,'worker_cents':sum(v['worker_cents'] for v in lines),'employer_cents':sum(v['employer_cents'] for v in lines),
          'method':'integer_half_up_per_component_v1','legal_validated':False}
        if data==verified(x):raise HTTPException(409,'Sin cambios')
        raw=json.dumps(data,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False);sha=hashlib.sha256(raw.encode()).hexdigest()
        rev=d['revision']+1
        c.execute('INSERT INTO payroll_contribution_simulations(company_id,draft_id,revision,input_revision,snapshot,digest,actor) VALUES(?,?,?,?,?,?,?)',(co,i,rev,inp['revision'],raw,sha,u['id']))
        audit(c,u,co,'payroll.contribution.simulate',f'{i}/{rev}')
        return {'revision':rev,'simulation':data}
