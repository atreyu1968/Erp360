"""Organizational master data. No contracts, payroll or private identifiers in this alpha."""
import re
from fastapi import Request,HTTPException

def register_hr(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_departments(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,name TEXT NOT NULL,
          active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),revision INTEGER NOT NULL DEFAULT 0,
          UNIQUE(company_id,code),UNIQUE(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_positions(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),department_id INTEGER NOT NULL,
          code TEXT NOT NULL,name TEXT NOT NULL,active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),revision INTEGER NOT NULL DEFAULT 0,
          UNIQUE(company_id,code),UNIQUE(company_id,id),FOREIGN KEY(company_id,department_id) REFERENCES hr_departments(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_workers(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,
          given_name TEXT NOT NULL,surnames TEXT NOT NULL,work_email TEXT NOT NULL DEFAULT '',work_phone TEXT NOT NULL DEFAULT '',
          center_id INTEGER NOT NULL REFERENCES centers(id),position_id INTEGER NOT NULL,
          active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),revision INTEGER NOT NULL DEFAULT 0,
          UNIQUE(company_id,code),UNIQUE(company_id,id),FOREIGN KEY(company_id,position_id) REFERENCES hr_positions(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_assignment_events(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,revision INTEGER NOT NULL,
          center_id INTEGER NOT NULL REFERENCES centers(id),position_id INTEGER NOT NULL,
          active INTEGER NOT NULL CHECK(active IN (0,1)),reason TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,worker_id,revision),FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id),
          FOREIGN KEY(company_id,position_id) REFERENCES hr_positions(company_id,id))""")
        c.execute('CREATE INDEX IF NOT EXISTS hr_worker_position ON hr_workers(company_id,position_id,active)')
        c.execute('CREATE INDEX IF NOT EXISTS hr_worker_center ON hr_workers(company_id,center_id,active)')
        for table in ('hr_departments','hr_positions','hr_workers'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_identity BEFORE UPDATE ON {table}
              WHEN NEW.company_id<>OLD.company_id OR NEW.code<>OLD.code OR NEW.id<>OLD.id OR NEW.revision<>OLD.revision+1
              BEGIN SELECT RAISE(ABORT,'Identidad o revisión inválida'); END""")
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table}
              BEGIN SELECT RAISE(ABORT,'Registro organizativo protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_position_department BEFORE UPDATE ON hr_positions
          WHEN NEW.department_id<>OLD.department_id
          BEGIN SELECT RAISE(ABORT,'Departamento de puesto inmutable'); END""")
        for op in ('INSERT','UPDATE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS hr_position_active_{op.lower()} BEFORE {op} ON hr_positions
              WHEN NEW.active=1 AND NOT EXISTS(SELECT 1 FROM hr_departments d WHERE d.id=NEW.department_id AND d.company_id=NEW.company_id AND d.active=1)
              BEGIN SELECT RAISE(ABORT,'Departamento no activo'); END""")
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS hr_worker_scope_{op.lower()} BEFORE {op} ON hr_workers
              WHEN NOT EXISTS(SELECT 1 FROM centers z WHERE z.id=NEW.center_id AND z.company_id=NEW.company_id AND (NEW.active=0 OR z.active=1))
              OR NOT EXISTS(SELECT 1 FROM hr_positions p JOIN hr_departments d ON d.id=p.department_id AND d.company_id=p.company_id
                WHERE p.id=NEW.position_id AND p.company_id=NEW.company_id AND (NEW.active=0 OR (p.active=1 AND d.active=1)))
              BEGIN SELECT RAISE(ABORT,'Asignación organizativa incompatible'); END""")
        for table,child,column in [('hr_departments','hr_positions','department_id'),('hr_positions','hr_workers','position_id'),('centers','hr_workers','center_id')]:
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS hr_protect_{table} BEFORE UPDATE OF active ON {table}
              WHEN NEW.active=0 AND EXISTS(SELECT 1 FROM {child} WHERE {column}=OLD.id AND company_id=OLD.company_id AND active=1)
              BEGIN SELECT RAISE(ABORT,'Existen asignaciones activas'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_assignment_scope BEFORE INSERT ON hr_assignment_events
          WHEN NOT EXISTS(SELECT 1 FROM hr_workers w WHERE w.company_id=NEW.company_id AND w.id=NEW.worker_id
            AND w.revision=NEW.revision AND w.center_id=NEW.center_id AND w.position_id=NEW.position_id AND w.active=NEW.active)
          OR NEW.revision<>(SELECT COALESCE(MAX(revision),-1)+1 FROM hr_assignment_events WHERE worker_id=NEW.worker_id)
          BEGIN SELECT RAISE(ABORT,'Historial organizativo incoherente'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS hr_assignment_no_{op.lower()} BEFORE {op} ON hr_assignment_events
              BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute('PRAGMA user_version=59')
    g['migrate']=migrate
    for method,path,fn in [('GET','hr/options',options),('GET','hr/workers',workers),('GET','hr/workers/{i}',detail),
        ('POST','hr/workers',create_worker),('PUT','hr/workers/{i}',update_worker),
        ('POST','hr/departments',create_department),('PUT','hr/departments/{i}',update_department),
        ('POST','hr/positions',create_position),('PUT','hr/positions/{i}',update_position)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);return u

def code(d):
    v=value(d,'code',40).upper()
    if not re.fullmatch(r'[A-Z0-9_-]+',v):raise HTTPException(422,'Código alfanumérico, guion o guion bajo')
    return v

def flag(d):
    if type(d.get('active',True)) is not bool:raise HTTPException(422,'Estado inválido')
    return int(d.get('active',True))

def revision(d,x):
    if type(d.get('revision')) is not int or d['revision']!=x['revision']:raise HTTPException(409,'Ficha modificada; vuelve a cargarla')
    if 'code' in d and code(d)!=x['code']:raise HTTPException(422,'Código inmutable')

def lookup(c,co,table,i):
    if type(i) is not int:raise HTTPException(422,'Identificador inválido')
    return one(c,f'SELECT * FROM {table} WHERE company_id=? AND id=?',(co,i))

def unique_code(c,co,table,k):
    if c.execute(f'SELECT 1 FROM {table} WHERE company_id=? AND code=?',(co,k)).fetchone():raise HTTPException(409,'Código ya registrado')

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'centers':rows(c,'SELECT id,code,name,active FROM centers WHERE company_id=? ORDER BY code',(co,)),
          'departments':rows(c,'SELECT * FROM hr_departments WHERE company_id=? ORDER BY code',(co,)),
          'positions':rows(c,'SELECT p.*,d.name department_name FROM hr_positions p JOIN hr_departments d ON d.id=p.department_id AND d.company_id=p.company_id WHERE p.company_id=? ORDER BY p.code',(co,))}

def workers(co:int,r:Request,limit:int=100,offset:int=0,q:str='',state:str='all'):
    if not 1<=limit<=100 or offset<0 or len(q)>150 or state not in ('all','active','inactive'):raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        search='%'+q.replace('!','!!').replace('%','!%').replace('_','!_')+'%'
        where="""w.company_id=? AND (?='all' OR w.active=?) AND (w.code LIKE ? ESCAPE '!' OR w.given_name LIKE ? ESCAPE '!' OR w.surnames LIKE ? ESCAPE '!')"""
        params=(co,state,1 if state=='active' else 0,search,search,search)
        n=c.execute('SELECT COUNT(*) FROM hr_workers w WHERE '+where,params).fetchone()[0]
        ls=rows(c,"""SELECT w.id,w.code,w.given_name,w.surnames,w.active,w.revision,w.center_id,w.position_id,
          z.name center_name,p.name position_name,d.name department_name FROM hr_workers w
          JOIN centers z ON z.id=w.center_id AND z.company_id=w.company_id
          JOIN hr_positions p ON p.id=w.position_id AND p.company_id=w.company_id
          JOIN hr_departments d ON d.id=p.department_id AND d.company_id=w.company_id WHERE """+where+' ORDER BY w.code LIMIT ? OFFSET ?',params+(limit,offset))
        counts={k:c.execute(sql,(co,)).fetchone()[0] for k,sql in [
          ('active_workers','SELECT COUNT(*) FROM hr_workers WHERE company_id=? AND active=1'),
          ('inactive_workers','SELECT COUNT(*) FROM hr_workers WHERE company_id=? AND active=0'),
          ('departments','SELECT COUNT(*) FROM hr_departments WHERE company_id=? AND active=1'),
          ('positions','SELECT COUNT(*) FROM hr_positions WHERE company_id=? AND active=1')]}
        return {'items':ls,'total':n,'limit':limit,'offset':offset,'counts':counts}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);w=lookup(c,co,'hr_workers',i)
        h=rows(c,"""SELECT e.revision,e.active,e.reason,e.created,z.code center_code,z.name center_name,
          p.code position_code,p.name position_name,d.name department_name FROM hr_assignment_events e
          JOIN centers z ON z.id=e.center_id AND z.company_id=e.company_id
          JOIN hr_positions p ON p.id=e.position_id AND p.company_id=e.company_id
          JOIN hr_departments d ON d.id=p.department_id AND d.company_id=e.company_id
          WHERE e.company_id=? AND e.worker_id=? ORDER BY e.revision DESC""",(co,i))
        return {'worker':dict(w),'history':h}

def create_department(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);k=code(d);unique_code(c,co,'hr_departments',k)
        i=c.execute('INSERT INTO hr_departments(company_id,code,name,active) VALUES(?,?,?,?)',(co,k,value(d,'name'),flag(d))).lastrowid
        audit(c,u,co,'hr.department.create',i);return {'id':i,'revision':0}

def update_department(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=lookup(c,co,'hr_departments',i);revision(d,x);active=flag(d)
        if not active and c.execute('SELECT 1 FROM hr_positions WHERE company_id=? AND department_id=? AND active=1',(co,i)).fetchone():raise HTTPException(409,'Desactiva primero los puestos activos')
        c.execute('UPDATE hr_departments SET name=?,active=?,revision=revision+1 WHERE id=?',(value(d,'name'),active,i))
        audit(c,u,co,'hr.department.update',i);return {'revision':x['revision']+1}

def create_position(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);k=code(d);unique_code(c,co,'hr_positions',k)
        dep=lookup(c,co,'hr_departments',d.get('department_id'));active=flag(d)
        if active and not dep['active']:raise HTTPException(409,'Departamento inactivo')
        i=c.execute('INSERT INTO hr_positions(company_id,department_id,code,name,active) VALUES(?,?,?,?,?)',(co,dep['id'],k,value(d,'name'),active)).lastrowid
        audit(c,u,co,'hr.position.create',i);return {'id':i,'revision':0}

def update_position(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=lookup(c,co,'hr_positions',i);revision(d,x);active=flag(d)
        if 'department_id' in d and d['department_id']!=x['department_id']:raise HTTPException(422,'Departamento inmutable')
        if active and not lookup(c,co,'hr_departments',x['department_id'])['active']:raise HTTPException(409,'Departamento inactivo')
        if not active and c.execute('SELECT 1 FROM hr_workers WHERE company_id=? AND position_id=? AND active=1',(co,i)).fetchone():raise HTTPException(409,'Reasigna o desactiva primero los trabajadores activos')
        c.execute('UPDATE hr_positions SET name=?,active=?,revision=revision+1 WHERE id=?',(value(d,'name'),active,i))
        audit(c,u,co,'hr.position.update',i);return {'revision':x['revision']+1}

def worker_fields(c,co,d):
    z=lookup(c,co,'centers',d.get('center_id'));p=lookup(c,co,'hr_positions',d.get('position_id'));active=flag(d)
    if active and (not z['active'] or not p['active'] or not lookup(c,co,'hr_departments',p['department_id'])['active']):raise HTTPException(409,'Centro, departamento o puesto inactivo')
    email=value(d,'work_email',254,False).lower()
    if email and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):raise HTTPException(422,'Correo profesional inválido')
    return (value(d,'given_name',100),value(d,'surnames',150),email,value(d,'work_phone',40,False),z['id'],p['id'],active)

def event(c,u,co,i,rev,fields,reason):
    c.execute("""INSERT INTO hr_assignment_events(company_id,worker_id,revision,center_id,position_id,active,reason,created_by)
      VALUES(?,?,?,?,?,?,?,?)""",(co,i,rev,*fields[-3:],reason,u['id']))

def create_worker(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);k=code(d);unique_code(c,co,'hr_workers',k)
        f=worker_fields(c,co,d);reason=value(d,'reason',200)
        i=c.execute("""INSERT INTO hr_workers(company_id,code,given_name,surnames,work_email,work_phone,center_id,position_id,active)
          VALUES(?,?,?,?,?,?,?,?,?)""",(co,k,*f)).lastrowid
        event(c,u,co,i,0,f,reason);audit(c,u,co,'hr.worker.create',i);return {'id':i,'revision':0}

def update_worker(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=lookup(c,co,'hr_workers',i);revision(d,x);f=worker_fields(c,co,d);reason=value(d,'reason',200)
        c.execute("""UPDATE hr_workers SET given_name=?,surnames=?,work_email=?,work_phone=?,center_id=?,position_id=?,active=?,revision=revision+1 WHERE id=?""",(*f,i))
        event(c,u,co,i,x['revision']+1,f,reason);audit(c,u,co,'hr.worker.update',i);return {'revision':x['revision']+1}
