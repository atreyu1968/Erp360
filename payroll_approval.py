"""Internal approval of immutable synthetic payroll revisions. No legal approval or posting."""
import hashlib,json
from fastapi import Request,HTTPException
from payroll import access
from payroll_concepts import draft
from payroll_accounting import ready,latest as proposal_latest,verified as proposal_verified,historical_items,build_detailed

STATES={'submit':'pending','approve':'approved','return':'returned','close':'closed'}
TRANSITIONS={'none':('submit',),'returned':('submit',),'pending':('approve','return'),'approved':('close','return'),'closed':()}
LOCKED=('pending','approved','closed')

def register_payroll_approval(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','permit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_approval_events(
          company_id INTEGER NOT NULL,draft_id INTEGER NOT NULL REFERENCES payroll_drafts(id),
          revision INTEGER NOT NULL CHECK(revision>0),state TEXT NOT NULL CHECK(state IN ('pending','approved','returned','closed')),
          calculation_revision INTEGER NOT NULL,proposal_revision INTEGER NOT NULL,submitter INTEGER NOT NULL REFERENCES users(id),
          snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),reason TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,draft_id,revision),
          FOREIGN KEY(company_id,draft_id,calculation_revision) REFERENCES payroll_calculations(company_id,draft_id,revision),
          FOREIGN KEY(company_id,draft_id,proposal_revision) REFERENCES payroll_accounting_proposals(company_id,draft_id,revision))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_approval_sequence BEFORE INSERT ON payroll_approval_events
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM payroll_approval_events WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id),1)
          OR NOT (
             (NEW.state='pending' AND NEW.actor=NEW.submitter AND COALESCE((SELECT state FROM payroll_approval_events WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id ORDER BY revision DESC LIMIT 1),'none') IN ('none','returned'))
             OR EXISTS(SELECT 1 FROM payroll_approval_events p WHERE p.company_id=NEW.company_id AND p.draft_id=NEW.draft_id AND p.revision=NEW.revision-1
              AND p.submitter=NEW.submitter AND NEW.actor<>NEW.submitter AND p.snapshot=NEW.snapshot AND p.digest=NEW.digest
              AND p.calculation_revision=NEW.calculation_revision AND p.proposal_revision=NEW.proposal_revision
              AND ((p.state='pending' AND NEW.state IN ('approved','returned')) OR (p.state='approved' AND NEW.state IN ('closed','returned')))))
          OR NOT EXISTS(SELECT 1 FROM payroll_drafts d WHERE d.id=NEW.draft_id AND d.company_id=NEW.company_id AND d.state='draft')
          BEGIN SELECT RAISE(ABORT,'Secuencia de aprobación incompatible'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS payroll_approval_no_{op.lower()} BEFORE {op} ON payroll_approval_events
              BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        condition="""EXISTS(SELECT 1 FROM payroll_approval_events e WHERE e.company_id=NEW.company_id AND e.draft_id=NEW.draft_id
          AND e.revision=(SELECT MAX(q.revision) FROM payroll_approval_events q WHERE q.company_id=e.company_id AND q.draft_id=e.draft_id)
          AND e.state IN ('pending','approved','closed'))"""
        for table in ('payroll_input_events','payroll_contribution_simulations','payroll_withholding_simulations','payroll_calculations',
                      'payroll_adjustment_estimates','payroll_incident_estimates','payroll_settlement_estimates','payroll_accounting_proposals'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS approval_lock_{table} BEFORE INSERT ON {table} WHEN {condition}
              BEGIN SELECT RAISE(ABORT,'PAYROLL_APPROVAL_LOCK'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS approval_lock_draft BEFORE UPDATE ON payroll_drafts
          WHEN EXISTS(SELECT 1 FROM payroll_approval_events e WHERE e.company_id=OLD.company_id AND e.draft_id=OLD.id
            AND e.revision=(SELECT MAX(q.revision) FROM payroll_approval_events q WHERE q.company_id=e.company_id AND q.draft_id=e.draft_id)
            AND e.state IN ('pending','approved','closed'))
          BEGIN SELECT RAISE(ABORT,'PAYROLL_APPROVAL_LOCK'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS approval_lock_period BEFORE INSERT ON hr_period_events WHEN NEW.state='reopened'
          AND EXISTS(SELECT 1 FROM payroll_approval_events e JOIN payroll_drafts d ON d.company_id=e.company_id AND d.id=e.draft_id
            WHERE e.company_id=NEW.company_id AND d.month=NEW.month
            AND e.revision=(SELECT MAX(q.revision) FROM payroll_approval_events q WHERE q.company_id=e.company_id AND q.draft_id=e.draft_id)
            AND e.state IN ('pending','approved','closed'))
          BEGIN SELECT RAISE(ABORT,'PAYROLL_APPROVAL_LOCK'); END""")
        c.execute('PRAGMA user_version=85')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/payroll/{i}/approval',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/payroll/{i}/approval',transition,methods=['POST'])

def latest(c,co,i):
    return c.execute('SELECT * FROM payroll_approval_events WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()

def verified(x):
    if not x:return None
    if hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise HTTPException(503,'Aprobación no verificable')
    return json.loads(x['snapshot'])

def readiness(c,co,i,h):
    calc,data,problems=ready(c,co,i,h)
    proposal=proposal_latest(c,co,i);p=proposal_verified(proposal)
    if not p or p['method']!='synthetic_accounting_v2' or not calc or p['calculation_revision']!=calc['revision'] or p['calculation_digest']!=calc['digest']:
        problems.append('Se requiere propuesta contable individual vigente')
    if not problems:
        accounts={}
        for v in p['lines']:
            a=c.execute('SELECT id,code,name,revision FROM accounting_accounts WHERE company_id=? AND id=? AND active=1',(co,v['account_id'])).fetchone()
            if not a or a['revision']!=v['account_revision'] or a['code']!=v['account_code'] or a['name']!=v['account_name']:
                problems.append('Cuenta contable modificada o inactiva');break
            accounts[v['role']]=dict(a)
        if not problems:
            expected=build_detailed(historical_items(c,co,i,calc,data),accounts)
            if any(expected[k]!=p[k] for k in expected):raise HTTPException(503,'Propuesta no conciliada')
    if problems:return None,problems
    return {'calculation_revision':calc['revision'],'calculation_digest':calc['digest'],'calculation_actor':calc['actor'],
            'proposal_revision':proposal['revision'],'proposal_digest':proposal['digest'],'proposal_actor':proposal['actor'],
            'draft_digest':h['input_digest'],'period_revision':h['period_revision'],'month':h['month'],
            'totals':data['totals'],'legal_validated':False,'posted':False},[]

def allowed(c,u,co,k,write=False):
    try:permit(c,u,co,k,write);return True
    except HTTPException as e:
        if e.status_code==403:return False
        raise

def actions(c,u,co,x,data,problems):
    state=x['state'] if x else 'none';out=[]
    for action in TRANSITIONS[state]:
        if action=='submit':
            if not problems and allowed(c,u,co,'nominas',True) and allowed(c,u,co,'contabilidad'):out.append(action)
        elif allowed(c,u,co,'nominas_aprobacion',True) and allowed(c,u,co,'contabilidad') and u['id']!=x['submitter']:
            frozen=verified(x)
            if action=='return' or (not problems and frozen==data and u['id'] not in (frozen['calculation_actor'],frozen['proposal_actor'])):out.append(action)
    return out

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);permit(c,u,co,'contabilidad');h=draft(c,co,i);x=latest(c,co,i)
        data,problems=readiness(c,co,i,h);frozen=verified(x)
        return {'state':x['state'] if x else 'none','revision':x['revision'] if x else 0,'snapshot':frozen,
                'current':data,'problems':problems,'outdated':bool(frozen and (problems or frozen!=data)),
                'actions':actions(c,u,co,x,data,problems),
                'history':rows(c,'SELECT revision,state,calculation_revision,proposal_revision,submitter,actor,reason,created,digest FROM payroll_approval_events WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 100',(co,i))}

def transition(co:int,i:int,r:Request,d:dict):
    fields={'revision','action','reason','calculation_revision','proposal_revision'}
    if set(d)!=fields or any(type(d[k]) is not int for k in ('revision','calculation_revision','proposal_revision')) or not isinstance(d['action'],str) or d['action'] not in STATES or not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:raise HTTPException(422,'Acción, revisiones o motivo inválidos')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co);permit(c,u,co,'contabilidad');h=draft(c,co,i);x=latest(c,co,i)
        act=d['action']
        permit(c,u,co,'nominas' if act=='submit' else 'nominas_aprobacion',True)
        if d['revision']!=(x['revision'] if x else 0) or act not in TRANSITIONS[x['state'] if x else 'none']:raise HTTPException(409,'Estado o revisión modificados')
        if act!='submit' and u['id']==x['submitter']:raise HTTPException(403,'El presentador no puede revisar su propia nómina')
        if act=='return':
            data=verified(x);problems=[]
        else:
            data,problems=readiness(c,co,i,h)
            if problems:raise HTTPException(409,'; '.join(problems))
            if act!='submit':
                if data!=verified(x):raise HTTPException(409,'Orígenes modificados; devolver a preparación')
                if u['id'] in (data['calculation_actor'],data['proposal_actor']):raise HTTPException(403,'El preparador no puede aprobar ni cerrar')
        if any(d[k]!=data[k] for k in ('calculation_revision','proposal_revision')):raise HTTPException(409,'Revisión de origen modificada')
        raw=json.dumps(data,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False);digest=hashlib.sha256(raw.encode()).hexdigest()
        rev=d['revision']+1;state=STATES[act];submitter=u['id'] if act=='submit' else x['submitter']
        c.execute('INSERT INTO payroll_approval_events(company_id,draft_id,revision,state,calculation_revision,proposal_revision,submitter,snapshot,digest,reason,actor) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
                  (co,i,rev,state,data['calculation_revision'],data['proposal_revision'],submitter,raw,digest,d['reason'].strip(),u['id']))
        audit(c,u,co,'payroll.approval.'+act,f'{i}/{rev}')
        return {'revision':rev,'state':state,'snapshot':data}
