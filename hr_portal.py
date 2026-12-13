"""Independent employee self-service laboratory; no administrative membership."""
import os,re,time,secrets,hashlib,hmac
from pathlib import Path
from fastapi import Request,Response,HTTPException
from fastapi.responses import FileResponse,JSONResponse
import hr_attendance as attendance
import hr_leave as leave
from hr_schedules import period

COOKIE='erp_worker_session'
TTL=28800
def register_portal(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit','password','validate_password','ROOT')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        sql=c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='hr_attendance_events'").fetchone()[0]
        if "CHECK(source='supervisor')" in sql:
            triggers=[x[0] for x in c.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name='hr_attendance_events'")]
            c.execute('ALTER TABLE hr_attendance_events RENAME TO hr_attendance_legacy')
            c.execute(sql.replace("CHECK(source='supervisor')","CHECK(source IN ('supervisor','worker'))"))
            c.execute('INSERT INTO hr_attendance_events SELECT * FROM hr_attendance_legacy')
            c.execute('DROP TABLE hr_attendance_legacy')
            for trigger in triggers:c.execute(trigger)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_portal_accounts(
          company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,actor_id INTEGER NOT NULL UNIQUE REFERENCES users(id),
          username TEXT NOT NULL UNIQUE COLLATE NOCASE,password_hash TEXT NOT NULL,
          enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),revision INTEGER NOT NULL DEFAULT 0,
          failures INTEGER NOT NULL DEFAULT 0,locked_until INTEGER NOT NULL DEFAULT 0,
          PRIMARY KEY(company_id,worker_id),FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_portal_sessions(
          token_hash TEXT PRIMARY KEY,company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,expires INTEGER NOT NULL,
          FOREIGN KEY(company_id,worker_id) REFERENCES hr_portal_accounts(company_id,worker_id))""")
        for table in ('memberships','sessions'):
            for op in ('INSERT','UPDATE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS hr_portal_deny_{table}_{op.lower()} BEFORE {op} ON {table}
                  WHEN EXISTS(SELECT 1 FROM hr_portal_accounts WHERE actor_id=NEW.user_id)
                  BEGIN SELECT RAISE(ABORT,'Identidad exclusiva del portal'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_portal_account_identity BEFORE UPDATE ON hr_portal_accounts
          WHEN NEW.company_id<>OLD.company_id OR NEW.worker_id<>OLD.worker_id OR NEW.actor_id<>OLD.actor_id
          BEGIN SELECT RAISE(ABORT,'Identidad de portal inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_portal_revoke_worker AFTER UPDATE OF active ON hr_workers
          WHEN NEW.active=0 BEGIN DELETE FROM hr_portal_sessions WHERE company_id=NEW.company_id AND worker_id=NEW.id; END""")
        c.execute('PRAGMA user_version=66')
    g['migrate']=migrate
    app.add_api_route('/worker',home,methods=['GET'],include_in_schema=False)
    for method,path,fn in [('GET','/api/c/{co}/hr/workers/{i}/portal',account),('PUT','/api/c/{co}/hr/workers/{i}/portal',configure),
      ('POST','/api/worker/login',login),('POST','/api/worker/logout',logout),('GET','/api/worker/me',me),
      ('GET','/api/worker/attendance',punches),('POST','/api/worker/attendance',punch),
      ('GET','/api/worker/schedules',schedules),('GET','/api/worker/leave',requests),('POST','/api/worker/leave',request_leave)]:
        app.add_api_route(path,fn,methods=[method])
def home():return FileResponse(ROOT/'static'/'worker.html')
def key(token):return hashlib.sha256(token.encode()).hexdigest()
def username(raw):
    if not isinstance(raw,str) or not re.fullmatch(r'[A-Za-z0-9._-]{4,80}',raw):raise HTTPException(422,'Usuario de portal inválido')
    return raw.lower()
def access(c,r,co,i,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write)
    one(c,'SELECT id FROM hr_workers WHERE company_id=? AND id=?',(co,i))
    return u
def account(co:int,i:int,r:Request):
    with db() as c:
        access(c,r,co,i)
        x=c.execute('SELECT username,enabled,revision FROM hr_portal_accounts WHERE company_id=? AND worker_id=?',(co,i)).fetchone()
        return dict(x) if x else {'username':'','enabled':0,'revision':-1}
def configure(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,i,True)
        x=c.execute('SELECT * FROM hr_portal_accounts WHERE company_id=? AND worker_id=?',(co,i)).fetchone()
        if type(d.get('revision')) is not int or d['revision']!=(x['revision'] if x else -1):raise HTTPException(409,'Cuenta modificada')
        n=username(d.get('username'));enabled=d.get('enabled');p=d.get('password','')
        if type(enabled) is not bool or not isinstance(p,str):raise HTTPException(422,'Cuenta inválida')
        if c.execute('SELECT 1 FROM hr_portal_accounts WHERE username=? AND NOT (company_id=? AND worker_id=?)',(n,co,i)).fetchone():raise HTTPException(409,'Usuario ya asignado')
        if not x or p:ph=password(validate_password(p))
        else:ph=x['password_hash']
        if not x:
            actor=c.execute('INSERT INTO users(email,password) VALUES(?,?)',('portal-'+secrets.token_hex(24)+'@invalid.example',password(secrets.token_urlsafe(48)))).lastrowid
            c.execute('INSERT INTO hr_portal_accounts(company_id,worker_id,actor_id,username,password_hash,enabled) VALUES(?,?,?,?,?,?)',(co,i,actor,n,ph,int(enabled)))
        else:
            c.execute('UPDATE hr_portal_accounts SET username=?,password_hash=?,enabled=?,revision=revision+1,failures=0,locked_until=0 WHERE company_id=? AND worker_id=?',(n,ph,int(enabled),co,i))
        c.execute('DELETE FROM hr_portal_sessions WHERE company_id=? AND worker_id=?',(co,i))
        c.execute('DELETE FROM hr_portal_mfa WHERE company_id=? AND worker_id=? AND enabled=0',(co,i))
        audit(c,u,co,'hr.portal.configure',i)
        return {'ok':True}
def login(d:dict,response:Response):
    from hr_security import login_limit,mfa,verify_factor
    n=username(d.get('username'));p=d.get('password')
    if not isinstance(p,str) or len(p)>128:raise HTTPException(401,'Credenciales incorrectas')
    failure=JSONResponse({'detail':'Credenciales incorrectas o acceso no disponible'},status_code=401)
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        if not login_limit(c):return JSONResponse({'detail':'Acceso temporalmente limitado'},status_code=429)
        x=c.execute("""SELECT a.*,w.active FROM hr_portal_accounts a JOIN hr_workers w ON w.company_id=a.company_id AND w.id=a.worker_id WHERE a.username=?""",(n,)).fetchone()
        t=int(time.time())
        if x and x['locked_until']>t:return failure
        expected=x['password_hash'] if x else password('invalid-portal-password')
        valid=hmac.compare_digest(password(p,expected.split(':')[0]),expected)
        if not x:return failure
        args=(x['company_id'],x['worker_id'])
        if not valid or not x['enabled'] or not x['active'] or not verify_factor(c,mfa(c,*args),d.get('code')):
            failures=x['failures']+1
            c.execute('UPDATE hr_portal_accounts SET failures=?,locked_until=? WHERE company_id=? AND worker_id=?',(0 if failures>=5 else failures,t+300 if failures>=5 else 0,*args))
            return failure
        c.execute('UPDATE hr_portal_accounts SET failures=0,locked_until=0 WHERE company_id=? AND worker_id=?',args)
        c.execute('DELETE FROM hr_portal_sessions WHERE expires<=? OR (company_id=? AND worker_id=?)',(t,*args))
        token=secrets.token_urlsafe(32)
        c.execute('INSERT INTO hr_portal_sessions VALUES(?,?,?,?)',(key(token),*args,t+TTL))
        response.set_cookie(COOKIE,token,max_age=TTL,httponly=True,samesite='strict',secure=os.getenv('ERP_SECURE_COOKIE')=='1',path='/api/worker')
        audit(c,{'id':x['actor_id']},x['company_id'],'hr.portal.login',x['worker_id'])
        return {'ok':True}
def identity(c,r):
    x=c.execute("""SELECT a.company_id,a.worker_id,a.actor_id,w.active,w.code,w.given_name,w.surnames,w.center_id,c.name company_name
      FROM hr_portal_sessions s JOIN hr_portal_accounts a ON a.company_id=s.company_id AND a.worker_id=s.worker_id
      JOIN hr_workers w ON w.company_id=a.company_id AND w.id=a.worker_id JOIN companies c ON c.id=a.company_id
      WHERE s.token_hash=? AND s.expires>? AND a.enabled=1 AND w.active=1""",(key(r.cookies.get(COOKIE,'')),int(time.time()))).fetchone()
    if not x:raise HTTPException(401,'Inicia sesión en el portal')
    return x
def logout(r:Request,response:Response):
    with db() as c:c.execute('DELETE FROM hr_portal_sessions WHERE token_hash=?',(key(r.cookies.get(COOKIE,'')),))
    response.delete_cookie(COOKIE,path='/api/worker');return {'ok':True}
def me(r:Request):
    with db() as c:
        x=identity(c,r);return {k:x[k] for k in ('code','given_name','surnames','company_name')}
def punches(r:Request,limit:int=50,offset:int=0):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');x=identity(c,r);co,i=x['company_id'],x['worker_id']
        return {'state':attendance.state(attendance.latest(c,co,i)),
          'items':rows(c,'SELECT ordinal,kind,occurred,source FROM hr_attendance_events WHERE company_id=? AND worker_id=? ORDER BY ordinal DESC LIMIT ? OFFSET ?',(co,i,limit,offset)),
          'total':c.execute('SELECT COUNT(*) FROM hr_attendance_events WHERE company_id=? AND worker_id=?',(co,i)).fetchone()[0]}
def punch(r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');x=identity(c,r)
        result=attendance.record_event(c,{'id':x['actor_id']},x['company_id'],x['worker_id'],x,d,'worker')
        return {'event':{k:result['event'][k] for k in ('ordinal','kind','occurred','source')},'replayed':result['replayed']}
def schedules(r:Request,start:str,end:str,limit:int=100,offset:int=0):
    a,b=period(start,end)
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');x=identity(c,r)
        args=(x['company_id'],x['worker_id'],a,b)
        where="s.company_id=? AND s.worker_id=? AND s.day BETWEEN ? AND ? AND s.state='planned'"
        return {'items':rows(c,'SELECT s.day,s.start_min,s.end_min,z.name center_name FROM hr_shifts s JOIN centers z ON z.company_id=s.company_id AND z.id=s.center_id WHERE '+where+' ORDER BY s.day,s.start_min,s.id LIMIT ? OFFSET ?',args+(limit,offset)),
          'total':c.execute('SELECT COUNT(*) FROM hr_shifts s WHERE '+where,args).fetchone()[0]}
def requests(r:Request,year:int,limit:int=50,offset:int=0):
    leave.yearcheck(year)
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');x=identity(c,r);co,i=x['company_id'],x['worker_id']
        return {'balance':leave.amounts(c,co,i,year),'items':rows(c,'SELECT id,kind,start_date,end_date,days,state FROM hr_leave_requests WHERE company_id=? AND worker_id=? AND year=? ORDER BY start_date DESC,id DESC LIMIT ? OFFSET ?',(co,i,year,limit,offset)),
          'total':c.execute('SELECT COUNT(*) FROM hr_leave_requests WHERE company_id=? AND worker_id=? AND year=?',(co,i,year)).fetchone()[0]}
def request_leave(r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');x=identity(c,r)
        if set(d)!={'kind','start_date','end_date'}:raise HTTPException(422,'Campos inválidos')
        return leave.create_request(c,{'id':x['actor_id']},x['company_id'],{**d,'worker_id':x['worker_id']})
