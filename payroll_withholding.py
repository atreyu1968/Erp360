"""Synthetic manual withholding: no official AEAT algorithm or personal/family data."""
import hashlib,json
from fastapi import Request,HTTPException
from payroll import access
from payroll_concepts import draft,latest as input_latest,read_snapshot,stale
from payroll_agreements import label
from hr_contracts import iso
MAX_CENTS=1000000000

def register_withholding(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_withholding_simulations(
          company_id INTEGER NOT NULL,draft_id INTEGER NOT NULL REFERENCES payroll_drafts(id),
          revision INTEGER NOT NULL CHECK(revision>0),input_revision INTEGER NOT NULL,
          snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,draft_id,revision),
          FOREIGN KEY(company_id,draft_id,input_revision) REFERENCES payroll_input_events(company_id,draft_id,revision))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_withholding_sequence BEFORE INSERT ON payroll_withholding_simulations
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM payroll_withholding_simulations WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id),1)
          OR NEW.input_revision<>(SELECT MAX(revision) FROM payroll_input_events WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id)
          OR NOT EXISTS(SELECT 1 FROM payroll_drafts d JOIN hr_closed_periods p ON p.company_id=d.company_id AND p.month=d.month
            JOIN hr_period_events e ON e.company_id=d.company_id AND e.month=d.month AND e.revision=d.period_revision AND e.state='closed'
            WHERE d.id=NEW.draft_id AND d.company_id=NEW.company_id AND d.state='draft'
            AND e.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=p.company_id AND q.month=p.month))
          BEGIN SELECT RAISE(ABORT,'Retención incompatible'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS payroll_withholding_no_{op.lower()} BEFORE {op} ON payroll_withholding_simulations
              BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute('PRAGMA user_version=78')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/payroll/{i}/withholding',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/payroll/{i}/withholding',simulate,methods=['POST'])

def latest(c,co,i):
    return c.execute('SELECT * FROM payroll_withholding_simulations WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
def verified(x):
    if not x:return None
    if hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise HTTPException(503,'Retención no verificable')
    return json.loads(x['snapshot'])
def calculate(base_cents,rate_bp):
    if type(base_cents) is not int or not 0<=base_cents<=MAX_CENTS or type(rate_bp) is not int or not 0<=rate_bp<=10000:
        raise HTTPException(422,'Base o porcentaje inválido')
    return (base_cents*rate_bp+5000)//10000
def detail(co:int,i:int,r:Request,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);h=draft(c,co,i);x=latest(c,co,i);rev=x['revision'] if x else 0
        if revision is not None:x=one(c,'SELECT * FROM payroll_withholding_simulations WHERE company_id=? AND draft_id=? AND revision=?',(co,i,revision))
        inp=input_latest(c,co,i);data=verified(x)
        editable=h['state']=='draft' and not stale(c,h) and bool(inp)
        return {'month':h['month'],'revision':rev,'selected_revision':x['revision'] if x else 0,
          'input_revision':inp['revision'] if inp else 0,'simulation':data,
          'editable':revision is None and editable,'outdated':bool(data and (not editable or inp['revision']!=x['input_revision'])),
          'history':rows(c,'SELECT revision,input_revision,digest,actor,created FROM payroll_withholding_simulations WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 100',(co,i))}
def simulate(co:int,i:int,r:Request,d:dict):
    fields={'revision','input_revision','payment_date','base_cents','rate_bp','reference'}
    if set(d)!=fields or any(type(d[k]) is not int for k in ('revision','input_revision')):raise HTTPException(422,'Campos inválidos')
    payment=iso(d['payment_date']);reference=label(d['reference'],300)
    amount=calculate(d['base_cents'],d['rate_bp'])
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);h=draft(c,co,i);x=latest(c,co,i);inp=input_latest(c,co,i)
        if h['state']!='draft' or stale(c,h):raise HTTPException(409,'Borrador no editable')
        if not inp or d['revision']!=(x['revision'] if x else 0) or d['input_revision']!=inp['revision']:raise HTTPException(409,'Entradas modificadas o inexistentes')
        if not read_snapshot(inp):raise HTTPException(409,'Guarda conceptos retributivos antes de simular')
        if payment<h['month']+'-01':raise HTTPException(422,'Fecha anterior al mes del borrador')
        data={'month':h['month'],'payment_date':payment,'tax_year':int(payment[:4]),'reference':reference,
          'input_revision':inp['revision'],'input_digest':inp['digest'],'base_cents':d['base_cents'],'rate_bp':d['rate_bp'],
          'withheld_cents':amount,'method':'manual_synthetic_half_up_v1','legal_validated':False}
        if data==verified(x):raise HTTPException(409,'Sin cambios')
        raw=json.dumps(data,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False);sha=hashlib.sha256(raw.encode()).hexdigest()
        rev=d['revision']+1
        c.execute('INSERT INTO payroll_withholding_simulations(company_id,draft_id,revision,input_revision,snapshot,digest,actor) VALUES(?,?,?,?,?,?,?)',(co,i,rev,inp['revision'],raw,sha,u['id']))
        audit(c,u,co,'payroll.withholding.simulate',f'{i}/{rev}')
        return {'revision':rev,'simulation':data}
