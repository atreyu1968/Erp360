"""Synthetic calendar-band estimates for payroll incidents; no medical records or statutory rules."""
import hashlib,json
from datetime import timedelta
from fastapi import Request,HTTPException
from payroll import access
from payroll_concepts import draft,stale
from payroll_adjustments import day,integer,rounded
from hr_periods import bounds

def register_incidents(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_incident_estimates(
          company_id INTEGER NOT NULL,draft_id INTEGER NOT NULL REFERENCES payroll_drafts(id),
          revision INTEGER NOT NULL CHECK(revision>0),snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,draft_id,revision))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_incident_scope BEFORE INSERT ON payroll_incident_estimates
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM payroll_incident_estimates WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id),1)
          OR NOT EXISTS(SELECT 1 FROM payroll_drafts d JOIN hr_closed_periods p ON p.company_id=d.company_id AND p.month=d.month
            JOIN hr_period_events e ON e.company_id=d.company_id AND e.month=d.month AND e.revision=d.period_revision AND e.state='closed'
            WHERE d.id=NEW.draft_id AND d.company_id=NEW.company_id AND d.state='draft'
            AND e.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=p.company_id AND q.month=p.month))
          BEGIN SELECT RAISE(ABORT,'Estimación incompatible'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS payroll_incident_no_{op.lower()} BEFORE {op} ON payroll_incident_estimates
              BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute('PRAGMA user_version=81')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/payroll/{i}/incident-estimates',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/payroll/{i}/incident-estimates',save,methods=['POST'])

def estimate(v,month):
    if not isinstance(v,dict) or set(v)!={'kind','start','end','daily_base_cents','bands'} or v['kind'] not in ('temporary_incapacity','other'):raise HTTPException(422,'Incidencia inválida')
    start,end=day(v['start']),day(v['end'])
    duration=(end-start).days+1
    a,b,_,_=bounds(month,'UTC');lo,hi=day(a),day(b)
    if not 1<=duration<=730 or end<lo or start>hi:raise HTTPException(422,'Intervalo sin días del mes o fuera de rango')
    base=integer(v['daily_base_cents'],0,10000000)
    if not isinstance(v['bands'],list) or not 1<=len(v['bands'])<=20:raise HTTPException(422,'Tramos inválidos')
    result=[];expected=1
    for band in v['bands']:
        if not isinstance(band,dict) or set(band)!={'first','last','benefit_bp','supplement_bp'}:raise HTTPException(422,'Tramo inválido')
        first=integer(band['first'],1,duration);last=integer(band['last'],first,duration)
        benefit=integer(band['benefit_bp'],0,10000);supplement=integer(band['supplement_bp'],0,10000)
        if first!=expected:raise HTTPException(422,'Tramos consecutivos y sin solapamiento')
        if benefit+supplement>10000:raise HTTPException(422,'Límite técnico conjunto de 100 %')
        left=max(start+timedelta(days=first-1),lo);right=min(start+timedelta(days=last-1),hi)
        days=max(0,(right-left).days+1)
        result.append({**band,'month_days':days,'benefit_cents':rounded(base*days*benefit,10000),'supplement_cents':rounded(base*days*supplement,10000)})
        expected=last+1
    if expected!=duration+1:raise HTTPException(422,'Los tramos deben cubrir todo el intervalo')
    return {**v,'bands':result,'period_days':duration,'month_days':sum(x['month_days'] for x in result),
      'benefit_cents':sum(x['benefit_cents'] for x in result),'supplement_cents':sum(x['supplement_cents'] for x in result)}

def build(items,month,digest):
    if not isinstance(items,list) or len(items)>20:raise HTTPException(422,'Máximo 20 incidencias')
    data=sorted((estimate(v,month) for v in items),key=lambda v:v['start'])
    for prev,nxt in zip(data,data[1:]):
        if nxt['start']<=prev['end']:raise HTTPException(422,'Incidencias solapadas')
    return {'month':month,'draft_digest':digest,'items':data,
      'benefit_cents':sum(v['benefit_cents'] for v in data),'supplement_cents':sum(v['supplement_cents'] for v in data),
      'method':'manual_calendar_bands_half_up_v1','legal_validated':False,'included_in_payroll':False}

def latest(c,co,i):
    return c.execute('SELECT * FROM payroll_incident_estimates WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
def verified(x):
    if not x:return None
    if hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise HTTPException(503,'Estimación no verificable')
    return json.loads(x['snapshot'])
def detail(co:int,i:int,r:Request,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);h=draft(c,co,i);x=latest(c,co,i);rev=x['revision'] if x else 0
        if revision is not None:x=one(c,'SELECT * FROM payroll_incident_estimates WHERE company_id=? AND draft_id=? AND revision=?',(co,i,revision))
        outdated=stale(c,h) or h['state']!='draft'
        return {'month':h['month'],'revision':rev,'selected_revision':x['revision'] if x else 0,'estimate':verified(x),
          'editable':revision is None and not outdated,'outdated':outdated,
          'history':rows(c,'SELECT revision,digest,actor,created FROM payroll_incident_estimates WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 100',(co,i))}
def save(co:int,i:int,r:Request,d:dict):
    if set(d)!={'revision','items'} or type(d['revision']) is not int:raise HTTPException(422,'Datos inválidos')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);h=draft(c,co,i);x=latest(c,co,i)
        if h['state']!='draft' or stale(c,h):raise HTTPException(409,'Borrador no editable')
        if d['revision']!=(x['revision'] if x else 0):raise HTTPException(409,'Revisión modificada')
        data=build(d['items'],h['month'],h['input_digest'])
        if data==verified(x):raise HTTPException(409,'Sin cambios')
        raw=json.dumps(data,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False);sha=hashlib.sha256(raw.encode()).hexdigest();rev=d['revision']+1
        c.execute('INSERT INTO payroll_incident_estimates(company_id,draft_id,revision,snapshot,digest,actor) VALUES(?,?,?,?,?,?)',(co,i,rev,raw,sha,u['id']))
        audit(c,u,co,'payroll.incident.estimate',f'{i}/{rev}')
        return {'revision':rev,'estimate':data}
