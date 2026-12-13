"""Synthetic final settlement, separate from ordinary payroll and legal entitlement."""
import hashlib,json
from fastapi import Request,HTTPException
from payroll import access
from payroll_concepts import draft,stale
from payroll_adjustments import integer,rounded
from hr_periods import bounds
from hr_lifecycle import changes

MONEY=100000000
FIELDS=('salary_cents','extra_cents','other_cents','deductions_cents','indemnity_cents','vacation_days_x100','vacation_daily_cents')
def register_settlements(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_settlement_estimates(
          company_id INTEGER NOT NULL,draft_id INTEGER NOT NULL REFERENCES payroll_drafts(id),
          revision INTEGER NOT NULL CHECK(revision>0),contract_id INTEGER NOT NULL,termination_ordinal INTEGER NOT NULL,
          snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,draft_id,revision),
          FOREIGN KEY(company_id,contract_id,termination_ordinal) REFERENCES hr_contract_changes(company_id,contract_id,ordinal))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_settlement_scope BEFORE INSERT ON payroll_settlement_estimates
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM payroll_settlement_estimates WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id),1)
          OR NOT EXISTS(SELECT 1 FROM payroll_drafts d JOIN hr_closed_periods p ON p.company_id=d.company_id AND p.month=d.month
            JOIN hr_period_events e ON e.company_id=d.company_id AND e.month=d.month AND e.revision=d.period_revision AND e.state='closed'
            JOIN hr_contract_changes z ON z.company_id=d.company_id AND z.contract_id=d.contract_id AND z.ordinal=NEW.termination_ordinal
            WHERE d.id=NEW.draft_id AND d.company_id=NEW.company_id AND d.state='draft' AND d.contract_id=NEW.contract_id
            AND z.kind='termination' AND z.terminated=1 AND substr(z.effective,1,7)=d.month
            AND e.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=p.company_id AND q.month=p.month))
          BEGIN SELECT RAISE(ABORT,'Liquidación incompatible'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS payroll_settlement_no_{op.lower()} BEFORE {op} ON payroll_settlement_estimates
              BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute('PRAGMA user_version=82')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/payroll/{i}/settlement-estimates',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/payroll/{i}/settlement-estimates',save,methods=['POST'])

def termination(c,h):
    z=c.execute("""SELECT ordinal,effective FROM hr_contract_changes WHERE company_id=? AND contract_id=?
      AND kind='termination' AND terminated=1 ORDER BY ordinal DESC LIMIT 1""",(h['company_id'],h['contract_id'])).fetchone()
    return dict(z) if z and z['effective'][:7]==h['month'] else None

def build(values,month,digest,contract_id,z):
    if not isinstance(values,dict) or set(values)!=set(FIELDS):raise HTTPException(422,'Importes inválidos')
    for k in FIELDS:integer(values[k],0,36600 if k=='vacation_days_x100' else MONEY)
    vac=rounded(values['vacation_days_x100']*values['vacation_daily_cents'],100)
    gross=values['salary_cents']+values['extra_cents']+values['other_cents']+vac
    balance=gross-values['deductions_cents']
    return {'month':month,'draft_digest':digest,'contract_id':contract_id,'termination':z,'inputs':values,
      'vacation_cents':vac,'settlement_gross_cents':gross,'settlement_balance_cents':balance,
      'indemnity_cents':values['indemnity_cents'],'combined_estimate_cents':balance+values['indemnity_cents'],
      'negative_settlement':balance<0,'method':'manual_settlement_half_up_v1','legal_validated':False,'included_in_payroll':False,
      'confirm_no_double_count':True}
def latest(c,co,i):
    return c.execute('SELECT * FROM payroll_settlement_estimates WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
def verified(x):
    if not x:return None
    if hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise HTTPException(503,'Estimación no verificable')
    return json.loads(x['snapshot'])
def detail(co:int,i:int,r:Request,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);h=draft(c,co,i);x=latest(c,co,i);rev=x['revision'] if x else 0
        if revision is not None:x=one(c,'SELECT * FROM payroll_settlement_estimates WHERE company_id=? AND draft_id=? AND revision=?',(co,i,revision))
        z=termination(c,h);outdated=stale(c,h) or h['state']!='draft';data=verified(x)
        return {'month':h['month'],'revision':rev,'selected_revision':x['revision'] if x else 0,'estimate':data,'termination':z,
          'editable':revision is None and not outdated and z is not None,'outdated':outdated,
          'history':rows(c,'SELECT revision,digest,actor,created FROM payroll_settlement_estimates WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 100',(co,i))}
def save(co:int,i:int,r:Request,d:dict):
    if set(d)!={'revision','termination_ordinal','inputs','confirm_no_double_count'} or type(d['revision']) is not int or type(d['termination_ordinal']) is not int or d['confirm_no_double_count'] is not True:raise HTTPException(422,'Datos inválidos o falta confirmación de no duplicidad')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);h=draft(c,co,i);x=latest(c,co,i);z=termination(c,h)
        if h['state']!='draft' or stale(c,h):raise HTTPException(409,'Borrador no editable')
        if not z or z['ordinal']!=d['termination_ordinal']:raise HTTPException(409,'Se requiere extinción registrada en el mes')
        if d['revision']!=(x['revision'] if x else 0):raise HTTPException(409,'Revisión modificada')
        data=build(d['inputs'],h['month'],h['input_digest'],h['contract_id'],z)
        if data==verified(x):raise HTTPException(409,'Sin cambios')
        raw=json.dumps(data,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False);sha=hashlib.sha256(raw.encode()).hexdigest();rev=d['revision']+1
        c.execute('INSERT INTO payroll_settlement_estimates(company_id,draft_id,revision,contract_id,termination_ordinal,snapshot,digest,actor) VALUES(?,?,?,?,?,?,?,?)',(co,i,rev,h['contract_id'],z['ordinal'],raw,sha,u['id']))
        audit(c,u,co,'payroll.settlement.estimate',f'{i}/{rev}')
        return {'revision':rev,'estimate':data}
