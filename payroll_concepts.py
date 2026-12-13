"""Versioned payroll concepts and manual inputs; no statutory calculation."""
import re,json,hashlib
from fastapi import Request,HTTPException
from hr_contracts import iso
from hr_periods import bounds,current
from payroll import access

KINDS=('salary','non_salary','deduction')
MAX_CENTS=100000000
def register_concepts(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_concepts(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,
          effective TEXT NOT NULL,label TEXT NOT NULL,kind TEXT NOT NULL CHECK(kind IN ('salary','non_salary','deduction')),
          active INTEGER NOT NULL CHECK(active IN (0,1)),actor INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(company_id,code,effective))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_concept_chronology BEFORE INSERT ON payroll_concepts
          WHEN EXISTS(SELECT 1 FROM payroll_concepts WHERE company_id=NEW.company_id AND code=NEW.code AND effective>=NEW.effective)
          BEGIN SELECT RAISE(ABORT,'Vigencia no posterior'); END""")
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_input_events(
          company_id INTEGER NOT NULL,draft_id INTEGER NOT NULL REFERENCES payroll_drafts(id),revision INTEGER NOT NULL CHECK(revision>0),
          snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),actor INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(company_id,draft_id,revision))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_input_sequence BEFORE INSERT ON payroll_input_events
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM payroll_input_events WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id),1)
          OR NOT EXISTS(SELECT 1 FROM payroll_drafts d JOIN hr_closed_periods p ON p.company_id=d.company_id AND p.month=d.month
            JOIN hr_period_events e ON e.company_id=d.company_id AND e.month=d.month AND e.revision=d.period_revision AND e.state='closed'
            WHERE d.id=NEW.draft_id AND d.company_id=NEW.company_id AND d.state='draft'
            AND e.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=d.company_id AND q.month=d.month))
          BEGIN SELECT RAISE(ABORT,'Borrador no editable'); END""")
        for table in ('payroll_concepts','payroll_input_events'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table}
                BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute('PRAGMA user_version=75')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','/concepts/catalog',catalog),('POST','/concepts/catalog',create_concept),
      ('GET','/{i}/inputs',inputs),('PUT','/{i}/inputs',save_inputs)]:
        app.add_api_route('/api/c/{co}/payroll'+suffix,fn,methods=[method])
def catalog_rows(c,co,day):
    return rows(c,"""SELECT id,code,label,kind,effective,active FROM payroll_concepts p WHERE company_id=? AND effective<=?
      AND effective=(SELECT MAX(q.effective) FROM payroll_concepts q WHERE q.company_id=p.company_id AND q.code=p.code AND q.effective<=?)
      ORDER BY code LIMIT 1001""",(co,day,day))
def catalog(co:int,r:Request,month:str):
    a,_,_,_=bounds(month,'UTC')
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        items=catalog_rows(c,co,a)
        if len(items)>1000:raise HTTPException(422,'Catálogo demasiado extenso')
        return {'items':items,'as_of':a}
def create_concept(co:int,r:Request,d:dict):
    if set(d)!={'code','label','kind','effective','active'}:raise HTTPException(422,'Campos inválidos')
    code=d['code'];label=d['label'];kind=d['kind'];day=iso(d['effective'])
    if not isinstance(code,str) or not re.fullmatch(r'[A-Z0-9_-]{1,32}',code) or not isinstance(label,str) or not 1<=len(label.strip())<=100 or any(ord(x)<32 for x in label) or kind not in KINDS or type(d['active']) is not bool or not day.endswith('-01'):raise HTTPException(422,'Código, categoría o vigencia inválidos; usar primer día del mes')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        if c.execute('SELECT 1 FROM payroll_concepts WHERE company_id=? AND code=? AND effective>=?',(co,code,day)).fetchone():raise HTTPException(409,'La vigencia debe ser posterior a las versiones existentes')
        if not c.execute('SELECT 1 FROM payroll_concepts WHERE company_id=? AND code=?',(co,code)).fetchone() and c.execute('SELECT COUNT(DISTINCT code) FROM payroll_concepts WHERE company_id=?',(co,)).fetchone()[0]>=1000:raise HTTPException(409,'Máximo 1000 conceptos')
        i=c.execute('INSERT INTO payroll_concepts(company_id,code,label,kind,effective,active,actor) VALUES(?,?,?,?,?,?,?)',(co,code,label.strip(),kind,day,int(d['active']),u['id'])).lastrowid
        audit(c,u,co,'payroll.concept.version',i)
        return {'id':i}
def draft(c,co,i):
    return one(c,'SELECT * FROM payroll_drafts WHERE company_id=? AND id=?',(co,i))
def latest(c,co,i):
    return c.execute('SELECT * FROM payroll_input_events WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
def read_snapshot(x):
    if not x:return []
    if hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise HTTPException(503,'Entradas salariales no verificables')
    return json.loads(x['snapshot'])
def stale(c,d):
    p=current(c,d['company_id'],d['month'])
    return not p or p['state']!='closed' or p['revision']!=d['period_revision']
def totals(lines):
    return {k:sum(x['amount_cents'] for x in lines if x['kind']==k) for k in KINDS}
def inputs(co:int,i:int,r:Request,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=draft(c,co,i);x=latest(c,co,i)
        if revision is not None:x=one(c,'SELECT * FROM payroll_input_events WHERE company_id=? AND draft_id=? AND revision=?',(co,i,revision))
        lines=read_snapshot(x)
        return {'month':d['month'],'revision':x['revision'] if x else 0,'items':lines,'totals_cents':totals(lines),
          'editable':revision is None and d['state']=='draft' and not stale(c,d),'catalog':catalog_rows(c,co,d['month']+'-01'),
          'history':rows(c,'SELECT revision,digest,created,actor FROM payroll_input_events WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 100',(co,i))}
def save_inputs(co:int,i:int,r:Request,d:dict):
    if set(d)!={'revision','items'} or type(d['revision']) is not int or not isinstance(d['items'],list) or len(d['items'])>100:raise HTTPException(422,'Entradas inválidas')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);h=draft(c,co,i);x=latest(c,co,i)
        if h['state']!='draft' or stale(c,h):raise HTTPException(409,'Borrador cancelado o desactualizado')
        rev=x['revision'] if x else 0
        if d['revision']!=rev:raise HTTPException(409,'Entradas modificadas')
        old=read_snapshot(x);available={v['id']:v for v in catalog_rows(c,co,h['month']+'-01') if v['active']}
        lines=[];seen=set()
        for v in d['items']:
            if not isinstance(v,dict) or set(v)!={'concept_id','amount_cents'} or type(v['concept_id']) is not int or type(v['amount_cents']) is not int or not 1<=v['amount_cents']<=MAX_CENTS:raise HTTPException(422,'Concepto o importe inválido')
            concept=available.get(v['concept_id'])
            if not concept:raise HTTPException(409,'Concepto no vigente o inactivo')
            if concept['code'] in seen:raise HTTPException(422,'Concepto duplicado')
            seen.add(concept['code'])
            lines.append({**{k:concept[k] for k in ('id','code','label','kind','effective')},'amount_cents':v['amount_cents']})
        lines.sort(key=lambda v:v['code'])
        if lines==old:raise HTTPException(409,'Sin cambios')
        raw=json.dumps(lines,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)
        sha=hashlib.sha256(raw.encode()).hexdigest()
        c.execute('INSERT INTO payroll_input_events(company_id,draft_id,revision,snapshot,digest,actor) VALUES(?,?,?,?,?,?)',(co,i,rev+1,raw,sha,u['id']))
        audit(c,u,co,'payroll.inputs.save',f'{i}/{rev+1}')
        return {'revision':rev+1,'totals_cents':totals(lines)}
