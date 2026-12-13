"""Synthetic extra-pay and arrears estimates, deliberately separate from payable payroll."""
import calendar,hashlib,json
from datetime import date
from fastapi import Request,HTTPException
from payroll import access
from payroll_concepts import draft,stale
from payroll_agreements import label
from hr_periods import bounds

def register_adjustments(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_adjustment_estimates(
          company_id INTEGER NOT NULL,draft_id INTEGER NOT NULL REFERENCES payroll_drafts(id),
          revision INTEGER NOT NULL CHECK(revision>0),snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,draft_id,revision))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_adjustment_scope BEFORE INSERT ON payroll_adjustment_estimates
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM payroll_adjustment_estimates WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id),1)
          OR NOT EXISTS(SELECT 1 FROM payroll_drafts d JOIN hr_closed_periods p ON p.company_id=d.company_id AND p.month=d.month
            JOIN hr_period_events e ON e.company_id=d.company_id AND e.month=d.month AND e.revision=d.period_revision AND e.state='closed'
            WHERE d.id=NEW.draft_id AND d.company_id=NEW.company_id AND d.state='draft'
            AND e.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=p.company_id AND q.month=p.month))
          BEGIN SELECT RAISE(ABORT,'Estimación incompatible'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS payroll_adjustment_no_{op.lower()} BEFORE {op} ON payroll_adjustment_estimates
              BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute('PRAGMA user_version=80')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/payroll/{i}/adjustment-estimates',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/payroll/{i}/adjustment-estimates',save,methods=['POST'])
def integer(x,lo,hi):
    if type(x) is not int or not lo<=x<=hi:raise HTTPException(422,'Cantidad fuera de rango')
    return x
def day(x):
    try:
        if not isinstance(x,str) or len(x)!=10:raise ValueError()
        return date.fromisoformat(x)
    except ValueError:raise HTTPException(422,'Fecha inválida')
def rounded(n,d):
    return (1 if n>=0 else -1)*((2*abs(n)+d)//(2*d))
def estimate(v,month):
    if not isinstance(v,dict):raise HTTPException(422,'Estimación inválida')
    kind=v.get('kind')
    if kind=='extra':
        if set(v)!={'kind','start','end','eligible_days','full_cents','reference','mode'} or v['mode'] not in ('separate','prorated'):raise HTTPException(422,'Campos de paga inválidos')
        start,end=day(v['start']),day(v['end'])
        days=(end-start).days+1
        if not 1<=days<=366 or end.isoformat()>bounds(month,'UTC')[1]:raise HTTPException(422,'Período de devengo inválido')
        eligible=integer(v['eligible_days'],0,days);full=integer(v['full_cents'],0,100000000)
        return {**v,'reference':label(v['reference'],300),'period_days':days,'amount_cents':rounded(full*eligible,days)}
    if kind=='arrears':
        if set(v)!={'kind','origin_month','eligible_days','old_cents','new_cents','reference'}:raise HTTPException(422,'Campos de atrasos inválidos')
        origin=v['origin_month'];a,b,_,_=bounds(origin,'UTC')
        if origin>=month:raise HTTPException(422,'El origen de atrasos debe ser anterior')
        days=(day(b)-day(a)).days+1
        eligible=integer(v['eligible_days'],0,days);old=integer(v['old_cents'],0,100000000);new=integer(v['new_cents'],0,100000000)
        return {**v,'reference':label(v['reference'],300),'period_days':days,'amount_cents':rounded((new-old)*eligible,days)}
    raise HTTPException(422,'Clase de estimación inválida')
def latest(c,co,i):
    return c.execute('SELECT * FROM payroll_adjustment_estimates WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
def verified(x):
    if not x:return None
    if hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise HTTPException(503,'Estimación no verificable')
    return json.loads(x['snapshot'])
def detail(co:int,i:int,r:Request,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);h=draft(c,co,i);x=latest(c,co,i);rev=x['revision'] if x else 0
        if revision is not None:x=one(c,'SELECT * FROM payroll_adjustment_estimates WHERE company_id=? AND draft_id=? AND revision=?',(co,i,revision))
        outdated=stale(c,h) or h['state']!='draft'
        return {'month':h['month'],'revision':rev,'selected_revision':x['revision'] if x else 0,'estimate':verified(x),
          'editable':revision is None and not outdated,'outdated':outdated,
          'history':rows(c,'SELECT revision,digest,actor,created FROM payroll_adjustment_estimates WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 100',(co,i))}
def save(co:int,i:int,r:Request,d:dict):
    if set(d)!={'revision','items'} or type(d['revision']) is not int or not isinstance(d['items'],list) or len(d['items'])>60:raise HTTPException(422,'Datos inválidos')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);h=draft(c,co,i);x=latest(c,co,i)
        if h['state']!='draft' or stale(c,h):raise HTTPException(409,'Borrador no editable')
        if d['revision']!=(x['revision'] if x else 0):raise HTTPException(409,'Revisión modificada')
        items=[estimate(v,h['month']) for v in d['items']]
        # Conservative: one estimate per extra accrual interval/mode-independent or arrears month.
        seen=set()
        for v in items:
            k=(v['kind'],v['start'],v['end']) if v['kind']=='extra' else (v['kind'],v['origin_month'])
            if k in seen:raise HTTPException(422,'Período duplicado')
            seen.add(k)
        items.sort(key=lambda v:(v['kind'],v.get('start',v.get('origin_month')),v.get('end','')))
        data={'month':h['month'],'draft_digest':h['input_digest'],'items':items,
          'extra_cents':sum(v['amount_cents'] for v in items if v['kind']=='extra'),
          'arrears_cents':sum(v['amount_cents'] for v in items if v['kind']=='arrears'),
          'method':'manual_calendar_days_half_away_v1','legal_validated':False,'included_in_payroll':False}
        if data==verified(x):raise HTTPException(409,'Sin cambios')
        raw=json.dumps(data,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False);sha=hashlib.sha256(raw.encode()).hexdigest();rev=d['revision']+1
        c.execute('INSERT INTO payroll_adjustment_estimates(company_id,draft_id,revision,snapshot,digest,actor) VALUES(?,?,?,?,?,?)',(co,i,rev,raw,sha,u['id']))
        audit(c,u,co,'payroll.adjustment.estimate',f'{i}/{rev}')
        return {'revision':rev,'estimate':data}
