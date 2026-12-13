"""Payroll laboratory: immutable preparation inputs, not a salary calculator."""
import json,hashlib
from fastapi import Request,HTTPException
from hr_periods import bounds,verified,current
from hr_lifecycle import changes

def register_payroll(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_drafts(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,contract_id INTEGER NOT NULL,
          month TEXT NOT NULL,period_revision INTEGER NOT NULL,input_snapshot TEXT NOT NULL,input_digest TEXT NOT NULL CHECK(length(input_digest)=64),
          state TEXT NOT NULL DEFAULT 'draft' CHECK(state IN ('draft','cancelled')),revision INTEGER NOT NULL DEFAULT 0,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          cancelled_by INTEGER REFERENCES users(id),cancelled_at TEXT,
          FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id),
          FOREIGN KEY(company_id,contract_id) REFERENCES hr_contracts(company_id,id),
          FOREIGN KEY(company_id,month,period_revision) REFERENCES hr_period_events(company_id,month,revision))""")
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS payroll_one_draft ON payroll_drafts(company_id,worker_id,month) WHERE state='draft'""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_draft_scope BEFORE INSERT ON payroll_drafts
          WHEN NEW.state<>'draft' OR NEW.revision<>0 OR NEW.cancelled_by IS NOT NULL OR NEW.cancelled_at IS NOT NULL
          OR NOT EXISTS(SELECT 1 FROM hr_contracts h WHERE h.company_id=NEW.company_id AND h.id=NEW.contract_id AND h.worker_id=NEW.worker_id AND h.state='recorded')
          OR NOT EXISTS(SELECT 1 FROM hr_period_events p WHERE p.company_id=NEW.company_id AND p.month=NEW.month AND p.revision=NEW.period_revision AND p.state='closed'
            AND p.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=p.company_id AND q.month=p.month))
          BEGIN SELECT RAISE(ABORT,'Origen de borrador incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_draft_identity BEFORE UPDATE ON payroll_drafts
          WHEN NEW.id<>OLD.id OR NEW.company_id<>OLD.company_id OR NEW.worker_id<>OLD.worker_id OR NEW.contract_id<>OLD.contract_id
          OR NEW.month<>OLD.month OR NEW.period_revision<>OLD.period_revision OR NEW.input_snapshot<>OLD.input_snapshot OR NEW.input_digest<>OLD.input_digest
          OR NEW.created_by<>OLD.created_by OR NEW.created<>OLD.created OR OLD.state<>'draft' OR NEW.state<>'cancelled'
          OR NEW.revision<>OLD.revision+1 OR NEW.cancelled_by IS NULL OR NEW.cancelled_at IS NULL
          BEGIN SELECT RAISE(ABORT,'Borrador protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_draft_no_delete BEFORE DELETE ON payroll_drafts
          BEGIN SELECT RAISE(ABORT,'Borrador protegido'); END""")
        c.execute('PRAGMA user_version=74')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','',listing),('GET','/options',options),('POST','',create),('GET','/{i}',detail),('POST','/{i}/cancel',cancel)]:
        app.add_api_route('/api/c/{co}/payroll'+suffix,fn,methods=[method])
def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'nominas',write);return u
def source(c,co,month):
    bounds(month,'UTC')
    p=current(c,co,month)
    if not p or p['state']!='closed':raise HTTPException(409,'Se requiere cierre de jornada vigente')
    return p,verified(p)
def listing(co:int,r:Request,month:str,limit:int=50,offset:int=0):
    bounds(month,'UTC')
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'items':rows(c,"""SELECT d.id,d.worker_id,w.code worker_code,h.code contract_code,d.month,d.period_revision,d.state,d.revision,d.created,
          NOT EXISTS(SELECT 1 FROM hr_period_events p WHERE p.company_id=d.company_id AND p.month=d.month AND p.revision=d.period_revision AND p.state='closed'
            AND p.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=p.company_id AND q.month=p.month)) stale
          FROM payroll_drafts d JOIN hr_workers w ON w.company_id=d.company_id AND w.id=d.worker_id
          JOIN hr_contracts h ON h.company_id=d.company_id AND h.id=d.contract_id WHERE d.company_id=? AND d.month=? ORDER BY d.id DESC LIMIT ? OFFSET ?""",(co,month,limit,offset)),
          'total':c.execute('SELECT COUNT(*) FROM payroll_drafts WHERE company_id=? AND month=?',(co,month)).fetchone()[0],'laboratory':True}
def options(co:int,r:Request,month:str,worker_id:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);p,d=source(c,co,month)
        workers=[{'id':w['id'],'code':w['code'],'name':w['given_name']+' '+w['surnames']} for w in d['workers']]
        contracts=[]
        if worker_id is not None:
            if not any(w['id']==worker_id for w in workers):raise HTTPException(404,'Trabajador no incluido')
            contracts=rows(c,"SELECT id,code,start_date,end_date FROM hr_contracts WHERE company_id=? AND worker_id=? AND state='recorded' ORDER BY start_date DESC LIMIT 100",(co,worker_id))
        return {'period_revision':p['revision'],'workers':workers,'contracts':contracts}
def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        if set(d)!={'month','worker_id','contract_id','period_revision'} or any(type(d[k]) is not int for k in ('worker_id','contract_id','period_revision')) or not isinstance(d['month'],str):raise HTTPException(422,'Datos inválidos')
        month=d['month'];p,s=source(c,co,month)
        if p['revision']!=d['period_revision']:raise HTTPException(409,'Cierre modificado')
        w=next((x for x in s['workers'] if x['id']==d['worker_id']),None)
        if w is None:raise HTTPException(404,'Trabajador no incluido')
        h=one(c,"SELECT * FROM hr_contracts WHERE company_id=? AND id=? AND worker_id=? AND state='recorded'",(co,d['contract_id'],w['id']))
        # Contract selection is explicit. No legal coverage or automatic entitlement determination.
        if c.execute("SELECT 1 FROM payroll_drafts WHERE company_id=? AND worker_id=? AND month=? AND state='draft'",(co,w['id'],month)).fetchone():raise HTTPException(409,'Ya existe borrador para trabajador y mes')
        data={'month':month,'currency':'EUR','period_revision':p['revision'],'period_digest':p['digest'],'zone':p['zone'],
          'worker':{k:w[k] for k in ('id','code','given_name','surnames','planned_minutes','worked_seconds_closed','difference_seconds','vacation_days','permission_days','absence_days')},
          'contract':{k:h[k] for k in ('id','code','kind','start_date','end_date','weekly_minutes','revision')},
          'contract_changes':changes(c,co,h['id']),'calculation':None,'legal_validated':False}
        raw=json.dumps(data,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)
        sha=hashlib.sha256(raw.encode()).hexdigest()
        i=c.execute('INSERT INTO payroll_drafts(company_id,worker_id,contract_id,month,period_revision,input_snapshot,input_digest,created_by) VALUES(?,?,?,?,?,?,?,?)',
          (co,w['id'],h['id'],month,p['revision'],raw,sha,u['id'])).lastrowid
        audit(c,u,co,'payroll.draft.create',i)
        return {'id':i,'state':'draft','revision':0}
def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);x=one(c,'SELECT * FROM payroll_drafts WHERE company_id=? AND id=?',(co,i))
        if hashlib.sha256(x['input_snapshot'].encode()).hexdigest()!=x['input_digest']:raise HTTPException(503,'Entrada de nómina no verificable')
        p=current(c,co,x['month'])
        return {'id':i,'state':x['state'],'revision':x['revision'],'digest':x['input_digest'],'inputs':json.loads(x['input_snapshot']),
          'stale':not p or p['state']!='closed' or p['revision']!=x['period_revision'],'laboratory':True}
def cancel(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=one(c,'SELECT * FROM payroll_drafts WHERE company_id=? AND id=?',(co,i))
        if set(d)!={'revision'} or type(d['revision']) is not int:raise HTTPException(422,'Revisión inválida')
        if x['state']!='draft' or x['revision']!=d['revision']:raise HTTPException(409,'Borrador modificado')
        c.execute("UPDATE payroll_drafts SET state='cancelled',revision=revision+1,cancelled_by=?,cancelled_at=CURRENT_TIMESTAMP WHERE company_id=? AND id=?",(u['id'],co,i))
        audit(c,u,co,'payroll.draft.cancel',i);return {'state':'cancelled','revision':x['revision']+1}
