"""Internal shift planning, local wall-clock minutes, not actual attendance."""
from datetime import date
from fastapi import Request,HTTPException
from hr_contracts import iso

def register_schedules(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_calendar_days(
          company_id INTEGER NOT NULL REFERENCES companies(id),center_id INTEGER NOT NULL REFERENCES centers(id),
          day TEXT NOT NULL,label TEXT NOT NULL,closed INTEGER NOT NULL CHECK(closed IN (0,1)),
          revision INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(company_id,center_id,day))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_shifts(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,center_id INTEGER NOT NULL REFERENCES centers(id),
          day TEXT NOT NULL,start_min INTEGER NOT NULL CHECK(start_min BETWEEN 0 AND 1439),
          end_min INTEGER NOT NULL CHECK(end_min BETWEEN 1 AND 1440 AND end_min>start_min),
          state TEXT NOT NULL DEFAULT 'planned' CHECK(state IN ('planned','cancelled')),
          revision INTEGER NOT NULL DEFAULT 0,created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          cancelled_by INTEGER REFERENCES users(id),cancelled_at TEXT,
          FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id))""")
        c.execute('CREATE INDEX IF NOT EXISTS hr_shift_scope ON hr_shifts(company_id,worker_id,day,state)')
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_shift_identity BEFORE UPDATE ON hr_shifts
          WHEN NEW.id<>OLD.id OR NEW.company_id<>OLD.company_id OR NEW.worker_id<>OLD.worker_id OR NEW.center_id<>OLD.center_id
          OR NEW.day<>OLD.day OR NEW.start_min<>OLD.start_min OR NEW.end_min<>OLD.end_min OR NEW.created_by<>OLD.created_by
          OR NEW.created<>OLD.created OR OLD.state<>'planned' OR NEW.state<>'cancelled' OR NEW.revision<>OLD.revision+1
          OR NEW.cancelled_by IS NULL OR NEW.cancelled_at IS NULL
          BEGIN SELECT RAISE(ABORT,'Turno inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_shift_no_delete BEFORE DELETE ON hr_shifts
          BEGIN SELECT RAISE(ABORT,'Turno protegido'); END""")
        c.execute('PRAGMA user_version=64')
    g['migrate']=migrate
    for method,path,fn in [('GET','hr/schedules',listing),('POST','hr/schedules',create),
      ('POST','hr/schedules/{i}/cancel',cancel),('GET','hr/calendar-days',calendar),('PUT','hr/calendar-days',set_day)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])
def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);return u
def center(c,co,i):
    if type(i) is not int:raise HTTPException(422,'Centro inválido')
    return one(c,'SELECT id,active FROM centers WHERE company_id=? AND id=?',(co,i))
def period(start,end):
    a,b=iso(start),iso(end)
    if a>b or (date.fromisoformat(b)-date.fromisoformat(a)).days>92:raise HTTPException(422,'Intervalo máximo de 93 días')
    return a,b
def listing(co:int,r:Request,start:str,end:str,worker_id:int|None=None,center_id:int|None=None,limit:int=50,offset:int=0):
    a,b=period(start,end)
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        if worker_id is not None:one(c,'SELECT id FROM hr_workers WHERE company_id=? AND id=?',(co,worker_id))
        if center_id is not None:center(c,co,center_id)
        where='s.company_id=? AND s.day BETWEEN ? AND ? AND (? IS NULL OR s.worker_id=?) AND (? IS NULL OR s.center_id=?)'
        args=(co,a,b,worker_id,worker_id,center_id,center_id)
        ls=rows(c,"""SELECT s.*,w.code worker_code,w.given_name,w.surnames,z.name center_name FROM hr_shifts s
          JOIN hr_workers w ON w.company_id=s.company_id AND w.id=s.worker_id
          JOIN centers z ON z.company_id=s.company_id AND z.id=s.center_id WHERE """+where+' ORDER BY s.day,s.start_min,s.id LIMIT ? OFFSET ?',args+(limit,offset))
        n=c.execute('SELECT COUNT(*) FROM hr_shifts s WHERE '+where,args).fetchone()[0]
        mins=c.execute("SELECT COALESCE(SUM(end_min-start_min),0) FROM hr_shifts s WHERE "+where+" AND state='planned'",args).fetchone()[0]
        return {'items':ls,'total':n,'planned_minutes':mins,'limit':limit,'offset':offset,'start':a,'end':b}
def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        i=d.get('worker_id');z=d.get('center_id')
        if type(i) is not int:raise HTTPException(422,'Trabajador inválido')
        w=one(c,'SELECT * FROM hr_workers WHERE company_id=? AND id=?',(co,i))
        if not center(c,co,z)['active'] or not w['active'] or w['center_id']!=z:raise HTTPException(409,'Asignación al centro incompatible')
        day=iso(d.get('day'));a=d.get('start_min');b=d.get('end_min')
        if type(a) is not int or type(b) is not int or not 0<=a<b<=1440:raise HTTPException(422,'Tramo horario inválido; divide turnos nocturnos')
        if c.execute('SELECT 1 FROM hr_calendar_days WHERE company_id=? AND center_id=? AND day=? AND closed=1',(co,z,day)).fetchone():raise HTTPException(409,'Centro cerrado')
        if c.execute("SELECT 1 FROM hr_leave_requests WHERE company_id=? AND worker_id=? AND state='approved' AND start_date<=? AND end_date>=?",(co,i,day,day)).fetchone():raise HTTPException(409,'Ausencia aprobada')
        if c.execute("SELECT 1 FROM hr_shifts WHERE company_id=? AND worker_id=? AND day=? AND state='planned' AND start_min<? AND end_min>?",(co,i,day,b,a)).fetchone():raise HTTPException(409,'Turno solapado')
        j=c.execute('INSERT INTO hr_shifts(company_id,worker_id,center_id,day,start_min,end_min,created_by) VALUES(?,?,?,?,?,?,?)',(co,i,z,day,a,b,u['id'])).lastrowid
        audit(c,u,co,'hr.shift.create',j);return {'id':j,'revision':0,'minutes':b-a}
def cancel(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        x=one(c,'SELECT * FROM hr_shifts WHERE company_id=? AND id=?',(co,i))
        if type(d.get('revision')) is not int or d['revision']!=x['revision'] or x['state']!='planned':raise HTTPException(409,'Turno modificado o cancelado')
        c.execute("UPDATE hr_shifts SET state='cancelled',revision=revision+1,cancelled_by=?,cancelled_at=CURRENT_TIMESTAMP WHERE company_id=? AND id=?",(u['id'],co,i))
        audit(c,u,co,'hr.shift.cancel',i);return {'revision':x['revision']+1,'state':'cancelled'}
def calendar(co:int,r:Request,center_id:int,start:str,end:str):
    a,b=period(start,end)
    with db() as c:
        c.execute('BEGIN');access(c,r,co);center(c,co,center_id)
        return rows(c,'SELECT * FROM hr_calendar_days WHERE company_id=? AND center_id=? AND day BETWEEN ? AND ? ORDER BY day',(co,center_id,a,b))
def set_day(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        z=d.get('center_id');center(c,co,z);day=iso(d.get('day'))
        closed=d.get('closed')
        if type(closed) is not bool:raise HTTPException(422,'Estado de calendario inválido')
        label=value(d,'label',100)
        x=c.execute('SELECT revision FROM hr_calendar_days WHERE company_id=? AND center_id=? AND day=?',(co,z,day)).fetchone()
        rev=x['revision'] if x else -1
        if type(d.get('revision')) is not int or d['revision']!=rev:raise HTTPException(409,'Calendario modificado')
        if closed and c.execute("SELECT 1 FROM hr_shifts WHERE company_id=? AND center_id=? AND day=? AND state='planned'",(co,z,day)).fetchone():raise HTTPException(409,'Existen turnos planificados; cancélalos primero')
        c.execute("""INSERT INTO hr_calendar_days(company_id,center_id,day,label,closed,revision) VALUES(?,?,?,?,?,?)
          ON CONFLICT(company_id,center_id,day) DO UPDATE SET label=excluded.label,closed=excluded.closed,revision=excluded.revision""",(co,z,day,label,int(closed),rev+1))
        audit(c,u,co,'hr.calendar.set',f'{z}/{day}/{rev+1}')
        return {'revision':rev+1}
