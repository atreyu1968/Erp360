"""Internal leave planning laboratory; calendar days, no medical details."""
from datetime import date
from fastapi import Request,HTTPException
from hr_contracts import iso

KINDS=('vacation','permission','absence')
def register_leave(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_leave_allowances(
          company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,year INTEGER NOT NULL CHECK(year BETWEEN 1900 AND 9999),
          days INTEGER NOT NULL CHECK(days BETWEEN 0 AND 366),revision INTEGER NOT NULL DEFAULT 0,
          PRIMARY KEY(company_id,worker_id,year),FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_leave_requests(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,
          kind TEXT NOT NULL CHECK(kind IN ('vacation','permission','absence')),
          start_date TEXT NOT NULL,end_date TEXT NOT NULL,year INTEGER NOT NULL,
          days INTEGER NOT NULL CHECK(days BETWEEN 1 AND 366),
          state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','approved','rejected','cancelled')),
          revision INTEGER NOT NULL DEFAULT 0,created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,id),CHECK(end_date>=start_date),
          FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_leave_events(
          company_id INTEGER NOT NULL,request_id INTEGER NOT NULL,revision INTEGER NOT NULL,state TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,request_id,revision),FOREIGN KEY(company_id,request_id) REFERENCES hr_leave_requests(company_id,id))""")
        c.execute('CREATE INDEX IF NOT EXISTS hr_leave_worker ON hr_leave_requests(company_id,worker_id,year,state,start_date)')
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_leave_identity BEFORE UPDATE ON hr_leave_requests
          WHEN NEW.id<>OLD.id OR NEW.company_id<>OLD.company_id OR NEW.worker_id<>OLD.worker_id OR NEW.kind<>OLD.kind
          OR NEW.start_date<>OLD.start_date OR NEW.end_date<>OLD.end_date OR NEW.year<>OLD.year OR NEW.days<>OLD.days
          OR NEW.created_by<>OLD.created_by OR NEW.created<>OLD.created OR NEW.revision<>OLD.revision+1
          OR NOT ((OLD.state='pending' AND NEW.state IN ('approved','rejected','cancelled')) OR (OLD.state='approved' AND NEW.state='cancelled'))
          BEGIN SELECT RAISE(ABORT,'Transición de ausencia inválida'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_leave_event_scope BEFORE INSERT ON hr_leave_events
          WHEN NOT EXISTS(SELECT 1 FROM hr_leave_requests h WHERE h.company_id=NEW.company_id AND h.id=NEW.request_id AND h.revision=NEW.revision AND h.state=NEW.state)
          OR NEW.revision<>(SELECT COALESCE(MAX(revision),-1)+1 FROM hr_leave_events WHERE company_id=NEW.company_id AND request_id=NEW.request_id)
          BEGIN SELECT RAISE(ABORT,'Historial de ausencia inválido'); END""")
        for t,ops in [('hr_leave_requests',('DELETE',)),('hr_leave_events',('UPDATE','DELETE'))]:
            for op in ops:
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t}
                  BEGIN SELECT RAISE(ABORT,'Registro de ausencia protegido'); END""")
        c.execute('PRAGMA user_version=63')
    g['migrate']=migrate
    for method,path,fn in [('GET','hr/leave',listing),('POST','hr/leave',create),
      ('GET','hr/leave/{i}',detail),('POST','hr/leave/{i}/transition',transition),
      ('GET','hr/workers/{i}/leave-balance/{year}',balance),('PUT','hr/workers/{i}/leave-balance/{year}',allowance)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])
def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);return u
def worker(c,co,i):
    return one(c,'SELECT id,active FROM hr_workers WHERE company_id=? AND id=?',(co,i))
def yearcheck(year):
    if not 1900<=year<=9999:raise HTTPException(422,'Ejercicio inválido')
def amounts(c,co,i,year):
    a=c.execute('SELECT * FROM hr_leave_allowances WHERE company_id=? AND worker_id=? AND year=?',(co,i,year)).fetchone()
    used=c.execute("SELECT COALESCE(SUM(days),0) FROM hr_leave_requests WHERE company_id=? AND worker_id=? AND year=? AND kind='vacation' AND state='approved'",(co,i,year)).fetchone()[0]
    pending=c.execute("SELECT COALESCE(SUM(days),0) FROM hr_leave_requests WHERE company_id=? AND worker_id=? AND year=? AND kind='vacation' AND state='pending'",(co,i,year)).fetchone()[0]
    return {'configured':a is not None,'allowance':a['days'] if a else 0,'revision':a['revision'] if a else -1,'approved':used,'pending':pending,'available':(a['days'] if a else 0)-used,'year':year}
def balance(co:int,i:int,year:int,r:Request):
    yearcheck(year)
    with db() as c:
        c.execute('BEGIN');access(c,r,co);worker(c,co,i);return amounts(c,co,i,year)
def allowance(co:int,i:int,year:int,r:Request,d:dict):
    yearcheck(year)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);worker(c,co,i)
        a=amounts(c,co,i,year);n=d.get('days')
        if type(d.get('revision')) is not int or d['revision']!=a['revision']:raise HTTPException(409,'Saldo modificado')
        if type(n) is not int or not 0<=n<=366:raise HTTPException(422,'Saldo inválido')
        if n<a['approved']:raise HTTPException(409,'Saldo inferior a vacaciones aprobadas')
        rev=a['revision']+1
        c.execute("""INSERT INTO hr_leave_allowances(company_id,worker_id,year,days,revision) VALUES(?,?,?,?,?)
          ON CONFLICT(company_id,worker_id,year) DO UPDATE SET days=excluded.days,revision=excluded.revision""",(co,i,year,n,rev))
        audit(c,u,co,'hr.leave.allowance',f'{i}/{year}/{n}/{rev}')
        return amounts(c,co,i,year)
def event(c,u,co,i,rev,state):
    c.execute('INSERT INTO hr_leave_events(company_id,request_id,revision,state,actor) VALUES(?,?,?,?,?)',(co,i,rev,state,u['id']))
def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        return create_request(c,u,co,d)

def create_request(c,u,co,d):
    if set(d)!={'worker_id','kind','start_date','end_date'}:raise HTTPException(422,'Solo campos de planificación; no incluir datos médicos')
    i=d.get('worker_id');kind=d.get('kind')
    if type(i) is not int or kind not in KINDS:raise HTTPException(422,'Solicitud inválida')
    if not worker(c,co,i)['active']:raise HTTPException(409,'Trabajador inactivo')
    start=iso(d.get('start_date'));end=iso(d.get('end_date'))
    a,b=date.fromisoformat(start),date.fromisoformat(end)
    yearcheck(a.year)
    if b<a or a.year!=b.year:raise HTTPException(422,'Intervalo inválido; separa solicitudes por ejercicio')
    n=(b-a).days+1
    j=c.execute('INSERT INTO hr_leave_requests(company_id,worker_id,kind,start_date,end_date,year,days,created_by) VALUES(?,?,?,?,?,?,?,?)',(co,i,kind,start,end,a.year,n,u['id'])).lastrowid
    event(c,u,co,j,0,'pending');audit(c,u,co,'hr.leave.create',j)
    return {'id':j,'days':n,'revision':0,'state':'pending'}
def listing(co:int,r:Request,worker_id:int|None=None,year:int|None=None,state:str='all',limit:int=50,offset:int=0):
    if year is not None:yearcheck(year)
    if state not in ('all','pending','approved','rejected','cancelled') or not 1<=limit<=100 or offset<0:raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        if worker_id is not None:worker(c,co,worker_id)
        where="h.company_id=? AND (? IS NULL OR h.worker_id=?) AND (? IS NULL OR h.year=?) AND (?='all' OR h.state=?)"
        args=(co,worker_id,worker_id,year,year,state,state)
        return {'items':rows(c,'SELECT h.*,w.code worker_code,w.given_name,w.surnames FROM hr_leave_requests h JOIN hr_workers w ON w.company_id=h.company_id AND w.id=h.worker_id WHERE '+where+' ORDER BY h.start_date DESC,h.id DESC LIMIT ? OFFSET ?',args+(limit,offset)),
          'total':c.execute('SELECT COUNT(*) FROM hr_leave_requests h WHERE '+where,args).fetchone()[0],'limit':limit,'offset':offset}
def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        x=one(c,'SELECT * FROM hr_leave_requests WHERE company_id=? AND id=?',(co,i))
        return {'request':dict(x),'history':rows(c,'SELECT revision,state,actor,created FROM hr_leave_events WHERE company_id=? AND request_id=? ORDER BY revision',(co,i)),
          'balance':amounts(c,co,x['worker_id'],x['year'])}
def transition(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        x=one(c,'SELECT * FROM hr_leave_requests WHERE company_id=? AND id=?',(co,i));state=d.get('state')
        if set(d)!={'state','revision'} or state not in ('approved','rejected','cancelled'):raise HTTPException(422,'Operación inválida')
        if type(d.get('revision')) is not int or d['revision']!=x['revision'] or not (x['state']=='pending' or x['state']=='approved' and state=='cancelled'):raise HTTPException(409,'Solicitud modificada o cerrada')
        if state=='approved':
            if c.execute("SELECT 1 FROM hr_shifts WHERE company_id=? AND worker_id=? AND state='planned' AND day BETWEEN ? AND ?",(co,x['worker_id'],x['start_date'],x['end_date'])).fetchone():raise HTTPException(409,'Existen turnos planificados; cancélalos primero')
            if not worker(c,co,x['worker_id'])['active']:raise HTTPException(409,'Trabajador inactivo')
            if c.execute("SELECT 1 FROM hr_leave_requests WHERE company_id=? AND worker_id=? AND state='approved' AND start_date<=? AND end_date>=?",(co,x['worker_id'],x['end_date'],x['start_date'])).fetchone():raise HTTPException(409,'Solapamiento con ausencia aprobada')
            if x['kind']=='vacation':
                a=amounts(c,co,x['worker_id'],x['year'])
                if not a['configured'] or a['available']<x['days']:raise HTTPException(409,'Saldo de vacaciones insuficiente o no configurado')
        rev=x['revision']+1
        c.execute('UPDATE hr_leave_requests SET state=?,revision=? WHERE company_id=? AND id=?',(state,rev,co,i))
        event(c,u,co,i,rev,state);audit(c,u,co,'hr.leave.'+state,i)
        return {'state':state,'revision':rev}
