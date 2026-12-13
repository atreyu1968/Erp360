"""Immutable balanced accounting proposals for synthetic payroll; never writes journal_entries."""
import hashlib,json
from fastapi import Request,HTTPException
from payroll import access
from accounting_chart import access as accounting_access
from payroll_concepts import draft,read_snapshot
from payroll_calculation import latest as calculation_latest,verified as calculation_verified,sources,aggregate

ROLES=('salary','non_salary','employer_cost','social_security','withholding','manual_deduction','payable')
def register_payroll_accounting(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_accounting_proposals(
          company_id INTEGER NOT NULL,draft_id INTEGER NOT NULL REFERENCES payroll_drafts(id),
          revision INTEGER NOT NULL CHECK(revision>0),calculation_revision INTEGER NOT NULL,
          snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,draft_id,revision),
          FOREIGN KEY(company_id,draft_id,calculation_revision) REFERENCES payroll_calculations(company_id,draft_id,revision))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_accounting_scope BEFORE INSERT ON payroll_accounting_proposals
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM payroll_accounting_proposals WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id),1)
          OR NEW.calculation_revision<>(SELECT MAX(revision) FROM payroll_calculations WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id)
          OR NOT EXISTS(SELECT 1 FROM payroll_drafts d JOIN hr_closed_periods p ON p.company_id=d.company_id AND p.month=d.month
            JOIN hr_period_events e ON e.company_id=d.company_id AND e.month=d.month AND e.revision=d.period_revision AND e.state='closed'
            WHERE d.id=NEW.draft_id AND d.company_id=NEW.company_id AND d.state='draft'
            AND e.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=p.company_id AND q.month=p.month))
          BEGIN SELECT RAISE(ABORT,'Propuesta incompatible'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS payroll_accounting_no_{op.lower()} BEFORE {op} ON payroll_accounting_proposals
              BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute('PRAGMA user_version=84')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/payroll/{i}/accounting-proposals',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/payroll/{i}/accounting-proposals',save,methods=['POST'])
def authorize(c,r,co,write=False):
    u=access(c,r,co,write);accounting_access(c,r,co,write);return u
def amounts(t):
    if t['net_cents']<0:raise HTTPException(422,'Líquido negativo: requiere revisión')
    return {'salary':(t['salary_cents'],0),'non_salary':(t['non_salary_cents'],0),
      'employer_cost':(t['employer_contributions_cents'],0),
      'social_security':(0,t['worker_contributions_cents']+t['employer_contributions_cents']),
      'withholding':(0,t['withholding_cents']),'manual_deduction':(0,t['manual_deductions_cents']),
      'payable':(0,t['net_cents'])}
def build(t,accounts):
    a=amounts(t);required={k for k,v in a.items() if any(v)}
    if set(accounts)!=required:raise HTTPException(422,'Selecciona una cuenta para cada partida no nula')
    lines=[]
    for k in ROLES:
        if k not in required:continue
        debit,credit=a[k];acc=accounts[k]
        lines.append({'role':k,'account_id':acc['id'],'account_code':acc['code'],'account_name':acc['name'],'account_revision':acc['revision'],'debit_cents':debit,'credit_cents':credit})
    debit=sum(v['debit_cents'] for v in lines);credit=sum(v['credit_cents'] for v in lines)
    if debit!=credit or not debit:raise HTTPException(422,'Propuesta sin importe o descuadrada')
    return {'lines':lines,'debit_cents':debit,'credit_cents':credit}
def concept_items(t,lines):
    """Stable identifiers from the exact input revision; no automatic account selection."""
    a=amounts(t);items=[]
    seen=set()
    for v in lines:
        key='concept_'+str(v['id'])
        if key in seen or v['kind'] not in ('salary','non_salary','deduction') or type(v['amount_cents']) is not int or v['amount_cents']<=0:
            raise HTTPException(503,'Conceptos no verificables')
        seen.add(key)
        debit,credit=(0,v['amount_cents']) if v['kind']=='deduction' else (v['amount_cents'],0)
        items.append({'role':key,'concept_id':v['id'],'concept_code':v['code'],'concept_kind':v['kind'],
          'label':v['code']+' · '+v['label'],'debit_cents':debit,'credit_cents':credit})
    for k in ('employer_cost','social_security','withholding','payable'):
        debit,credit=a[k]
        if debit or credit:items.append({'role':k,'debit_cents':debit,'credit_cents':credit})
    for kind,total in (('salary',t['salary_cents']),('non_salary',t['non_salary_cents']),('deduction',t['manual_deductions_cents'])):
        if sum(v['amount_cents'] for v in lines if v['kind']==kind)!=total:raise HTTPException(503,'Conceptos no conciliados')
    return items

def historical_items(c,co,i,calc,data):
    inp=c.execute('SELECT * FROM payroll_input_events WHERE company_id=? AND draft_id=? AND revision=?',(co,i,calc['input_revision'])).fetchone()
    if not inp or inp['digest']!=data['input_digest']:raise HTTPException(503,'Origen no verificable')
    return concept_items(data['totals'],read_snapshot(inp))

def build_detailed(items,accounts):
    if set(accounts)!={v['role'] for v in items}:raise HTTPException(422,'Selecciona una cuenta para cada concepto y partida')
    lines=[]
    for v in items:
        acc=accounts[v['role']]
        lines.append({**v,'account_id':acc['id'],'account_code':acc['code'],'account_name':acc['name'],'account_revision':acc['revision']})
    debit=sum(v['debit_cents'] for v in lines);credit=sum(v['credit_cents'] for v in lines)
    if debit!=credit or not debit:raise HTTPException(422,'Propuesta sin importe o descuadrada')
    return {'lines':lines,'debit_cents':debit,'credit_cents':credit}

def latest(c,co,i):
    return c.execute('SELECT * FROM payroll_accounting_proposals WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
def verified(x):
    if not x:return None
    if hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise HTTPException(503,'Propuesta no verificable')
    return json.loads(x['snapshot'])
def ready(c,co,i,h):
    calc=calculation_latest(c,co,i);d=calculation_verified(calc)
    versions,problems,lines,cd,wd,*_=sources(c,co,i,h)
    if not d or d['sources']!=versions:problems.append('Falta cálculo integrado vigente')
    if d and not problems and d['totals']!=aggregate(lines,cd,wd):raise HTTPException(503,'Cálculo no verificable')
    if d and d['totals']['net_cents']<0:problems.append('Líquido negativo')
    return calc,d,problems
def detail(co:int,i:int,r:Request,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');authorize(c,r,co);h=draft(c,co,i);x=latest(c,co,i);rev=x['revision'] if x else 0
        if revision is not None:x=one(c,'SELECT * FROM payroll_accounting_proposals WHERE company_id=? AND draft_id=? AND revision=?',(co,i,revision))
        calc,d,problems=ready(c,co,i,h);data=verified(x)
        accounts=rows(c,'SELECT id,code,name,revision FROM accounting_accounts WHERE company_id=? AND active=1 ORDER BY code LIMIT 5001',(co,))
        if len(accounts)>5000:raise HTTPException(422,'Catálogo demasiado extenso')
        active={v['id']:v for v in accounts}
        changed=bool(data and any(v['account_id'] not in active or active[v['account_id']]['revision']!=v['account_revision'] for v in data['lines']))
        return {'month':h['month'],'revision':rev,'selected_revision':x['revision'] if x else 0,'calculation_revision':calc['revision'] if calc else 0,
          'proposal':data,'problems':problems,'outdated':bool(data and (problems or changed or data['calculation_revision']!=calc['revision'])),
          'editable':revision is None and not problems,'required_roles':[k for k,v in amounts(d['totals']).items() if any(v)] if not problems else [],
          'required_items':historical_items(c,co,i,calc,d) if not problems else [],
          'accounts':accounts,'history':rows(c,'SELECT revision,calculation_revision,digest,actor,created FROM payroll_accounting_proposals WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 100',(co,i))}
def save(co:int,i:int,r:Request,d:dict):
    detailed=d.get('method')=='synthetic_accounting_v2'
    fields={'revision','calculation_revision','accounts','confirm_mapping'}|({'method'} if detailed else set())
    if set(d)!=fields or type(d['revision']) is not int or type(d['calculation_revision']) is not int or d['confirm_mapping'] is not True or not isinstance(d['accounts'],dict) or len(d['accounts'])>104 or (not detailed and not set(d['accounts'])<=set(ROLES)) or any(not isinstance(v,dict) or set(v)!={'id','revision'} or any(type(n) is not int for n in v.values()) for v in d['accounts'].values()):raise HTTPException(422,'Datos inválidos o falta revisión de cuentas')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=authorize(c,r,co,True);h=draft(c,co,i);x=latest(c,co,i);calc,data,problems=ready(c,co,i,h)
        if problems:raise HTTPException(409,'; '.join(problems))
        if d['revision']!=(x['revision'] if x else 0) or d['calculation_revision']!=calc['revision']:raise HTTPException(409,'Revisión modificada')
        items=historical_items(c,co,i,calc,data) if detailed else None
        if detailed and set(d['accounts'])!={v['role'] for v in items}:raise HTTPException(422,'Conceptos o partidas incompletos')
        accounts={k:dict(one(c,'SELECT id,code,name,revision FROM accounting_accounts WHERE company_id=? AND id=? AND active=1',(co,v['id']))) for k,v in d['accounts'].items()}
        if any(accounts[k]['revision']!=v['revision'] for k,v in d['accounts'].items()):raise HTTPException(409,'Cuenta modificada; revisa la asignación')
        result=build_detailed(items,accounts) if detailed else build(data['totals'],accounts)
        result.update({'month':h['month'],'calculation_revision':calc['revision'],'calculation_digest':calc['digest'],'method':'synthetic_accounting_v2' if detailed else 'synthetic_accounting_v1','posted':False,'legal_validated':False,'confirm_mapping':True})
        if result==verified(x):raise HTTPException(409,'Sin cambios')
        raw=json.dumps(result,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False);sha=hashlib.sha256(raw.encode()).hexdigest();rev=d['revision']+1
        c.execute('INSERT INTO payroll_accounting_proposals(company_id,draft_id,revision,calculation_revision,snapshot,digest,actor) VALUES(?,?,?,?,?,?,?)',(co,i,rev,calc['revision'],raw,sha,u['id']))
        audit(c,u,co,'payroll.accounting.proposal',f'{i}/{rev}')
        return {'revision':rev,'proposal':result}
