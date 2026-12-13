"""Internal draft employment records. No legal filing or private identifiers."""
from datetime import date
import re
from fastapi import Request, HTTPException

def register_contracts(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_contracts(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,
          code TEXT NOT NULL,kind TEXT NOT NULL,start_date TEXT NOT NULL,end_date TEXT,
          weekly_minutes INTEGER NOT NULL CHECK(weekly_minutes BETWEEN 1 AND 10080),
          state TEXT NOT NULL DEFAULT 'draft' CHECK(state IN ('draft','recorded','cancelled')),
          revision INTEGER NOT NULL DEFAULT 0,created_by INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,code),UNIQUE(company_id,id),
          CHECK(end_date IS NULL OR end_date>=start_date),
          FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_contract_events(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,contract_id INTEGER NOT NULL,
          revision INTEGER NOT NULL,state TEXT NOT NULL,reason TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,contract_id,revision),
          FOREIGN KEY(company_id,contract_id) REFERENCES hr_contracts(company_id,id))""")
        c.execute('CREATE INDEX IF NOT EXISTS hr_contract_worker ON hr_contracts(company_id,worker_id,start_date)')
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_contract_identity BEFORE UPDATE ON hr_contracts
          WHEN NEW.id<>OLD.id OR NEW.company_id<>OLD.company_id OR NEW.worker_id<>OLD.worker_id
          OR NEW.code<>OLD.code OR NEW.revision<>OLD.revision+1 OR OLD.state<>'draft'
          OR NEW.kind<>OLD.kind OR NEW.start_date<>OLD.start_date
          OR NEW.end_date IS NOT OLD.end_date OR NEW.weekly_minutes<>OLD.weekly_minutes
          OR NEW.created_by<>OLD.created_by OR NEW.created<>OLD.created
          OR NEW.state NOT IN ('recorded','cancelled')
          BEGIN SELECT RAISE(ABORT,'Transición contractual inválida'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_contract_event_scope BEFORE INSERT ON hr_contract_events
          WHEN NOT EXISTS(SELECT 1 FROM hr_contracts h WHERE h.company_id=NEW.company_id AND h.id=NEW.contract_id
            AND h.state=NEW.state AND h.revision=NEW.revision)
          OR NEW.revision<>(SELECT COALESCE(MAX(revision),-1)+1 FROM hr_contract_events WHERE contract_id=NEW.contract_id)
          BEGIN SELECT RAISE(ABORT,'Historial contractual incoherente'); END""")
        for table,ops in [('hr_contracts',('DELETE',)),('hr_contract_events',('UPDATE','DELETE'))]:
            for op in ops:
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table}
                  BEGIN SELECT RAISE(ABORT,'Registro contractual protegido'); END""")
        c.execute('PRAGMA user_version=60')
    g['migrate']=migrate
    for method,path,fn in [('GET','hr/contracts',listing),('POST','hr/contracts',create),
        ('GET','hr/contracts/{i}',detail),('POST','hr/contracts/{i}/transition',transition)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);return u

def iso(raw,optional=False):
    if optional and raw in (None,''):return None
    if not isinstance(raw,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',raw):
        raise HTTPException(422,'Fecha inválida')
    try:return date.fromisoformat(raw).isoformat()
    except ValueError:raise HTTPException(422,'Fecha inválida')

def event(c,u,co,i,rev,state,reason):
    c.execute('INSERT INTO hr_contract_events(company_id,contract_id,revision,state,reason,created_by) VALUES(?,?,?,?,?,?)',
      (co,i,rev,state,reason,u['id']))

def listing(co:int,r:Request,worker_id:int|None=None,limit:int=50,offset:int=0):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        if worker_id is not None:one(c,'SELECT id FROM hr_workers WHERE company_id=? AND id=?',(co,worker_id))
        where='company_id=? AND (? IS NULL OR worker_id=?)'
        args=(co,worker_id,worker_id)
        return {'items':rows(c,'SELECT id,worker_id,code,kind,start_date,end_date,weekly_minutes,state,revision FROM hr_contracts WHERE '+where+' ORDER BY start_date DESC,id DESC LIMIT ? OFFSET ?',args+(limit,offset)),
          'total':c.execute('SELECT COUNT(*) FROM hr_contracts WHERE '+where,args).fetchone()[0],
          'limit':limit,'offset':offset}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        x=one(c,'SELECT * FROM hr_contracts WHERE company_id=? AND id=?',(co,i))
        h=rows(c,'SELECT revision,state,reason,created FROM hr_contract_events WHERE company_id=? AND contract_id=? ORDER BY revision',(co,i))
        return {'contract':dict(x),'history':h}

def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        worker=d.get('worker_id')
        if type(worker) is not int:raise HTTPException(422,'Trabajador inválido')
        w=one(c,'SELECT id,active FROM hr_workers WHERE company_id=? AND id=?',(co,worker))
        if not w['active']:raise HTTPException(409,'Trabajador inactivo')
        code=value(d,'code',40).upper()
        if not re.fullmatch(r'[A-Z0-9_-]+',code):raise HTTPException(422,'Código inválido')
        kind=value(d,'kind',80)
        start=iso(d.get('start_date'));end=iso(d.get('end_date'),True)
        if end and end<start:raise HTTPException(422,'Fin anterior al inicio')
        minutes=d.get('weekly_minutes')
        if type(minutes) is not int or not 1<=minutes<=10080:raise HTTPException(422,'Jornada inválida')
        reason=value(d,'reason',200)
        if c.execute('SELECT 1 FROM hr_contracts WHERE company_id=? AND code=?',(co,code)).fetchone():
            raise HTTPException(409,'Código duplicado')
        i=c.execute('INSERT INTO hr_contracts(company_id,worker_id,code,kind,start_date,end_date,weekly_minutes,created_by) VALUES(?,?,?,?,?,?,?,?)',
          (co,worker,code,kind,start,end,minutes,u['id'])).lastrowid
        event(c,u,co,i,0,'draft',reason);audit(c,u,co,'hr.contract.create',i)
        return {'id':i,'revision':0,'state':'draft'}

def transition(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        x=one(c,'SELECT * FROM hr_contracts WHERE company_id=? AND id=?',(co,i))
        if type(d.get('revision')) is not int or d['revision']!=x['revision'] or x['state']!='draft':
            raise HTTPException(409,'Borrador modificado o cerrado')
        state=d.get('state')
        if state not in ('recorded','cancelled'):raise HTTPException(422,'Estado inválido')
        reason=value(d,'reason',200)
        if state=='recorded':
            w=one(c,'SELECT active FROM hr_workers WHERE company_id=? AND id=?',(co,x['worker_id']))
            if not w['active']:raise HTTPException(409,'Trabajador inactivo')
        c.execute('UPDATE hr_contracts SET state=?,revision=revision+1 WHERE company_id=? AND id=?',(state,co,i))
        rev=x['revision']+1
        event(c,u,co,i,rev,state,reason);audit(c,u,co,'hr.contract.'+state,i)
        return {'revision':rev,'state':state}
