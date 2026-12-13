"""HR beta readiness and correction review queue. Never edits original punches."""
from datetime import datetime,timezone
from fastapi import Request,HTTPException
from hr_portal import identity
from hr_attendance import latest

def register_hr_beta(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_correction_requests(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,
          event_id INTEGER NOT NULL REFERENCES hr_attendance_events(id),proposed_at TEXT NOT NULL,
          reason TEXT NOT NULL CHECK(reason IN ('time_error','forgotten_punch','other')),
          state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','accepted_for_review','rejected')),
          revision INTEGER NOT NULL DEFAULT 0,created_by INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,reviewed_by INTEGER REFERENCES users(id),reviewed_at TEXT,
          FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id))""")
        c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS hr_correction_pending ON hr_correction_requests(company_id,event_id) WHERE state='pending'""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_correction_scope BEFORE INSERT ON hr_correction_requests
          WHEN NOT EXISTS(SELECT 1 FROM hr_attendance_events e WHERE e.id=NEW.event_id AND e.company_id=NEW.company_id AND e.worker_id=NEW.worker_id)
          OR NEW.state<>'pending' OR NEW.revision<>0 OR NEW.reviewed_by IS NOT NULL OR NEW.reviewed_at IS NOT NULL
          BEGIN SELECT RAISE(ABORT,'Solicitud incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_correction_identity BEFORE UPDATE ON hr_correction_requests
          WHEN NEW.id<>OLD.id OR NEW.company_id<>OLD.company_id OR NEW.worker_id<>OLD.worker_id OR NEW.event_id<>OLD.event_id
          OR NEW.proposed_at<>OLD.proposed_at OR NEW.reason<>OLD.reason OR NEW.created_by<>OLD.created_by OR NEW.created<>OLD.created
          OR OLD.state<>'pending' OR NEW.state NOT IN ('accepted_for_review','rejected') OR NEW.revision<>OLD.revision+1
          OR NEW.reviewed_by IS NULL OR NEW.reviewed_at IS NULL
          BEGIN SELECT RAISE(ABORT,'Resolución incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_correction_no_delete BEFORE DELETE ON hr_correction_requests
          BEGIN SELECT RAISE(ABORT,'Solicitud protegida'); END""")
        c.execute('PRAGMA user_version=68')
    g['migrate']=migrate
    for method,path,fn in [('GET','/api/c/{co}/hr/readiness',readiness),
      ('GET','/api/c/{co}/hr/corrections',admin_list),('POST','/api/c/{co}/hr/corrections/{i}/review',review),
      ('GET','/api/worker/corrections',worker_list),('POST','/api/worker/corrections',create)]:
        app.add_api_route(path,fn,methods=[method])
def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);return u
def page(limit,offset):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
def readiness(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        counts={k:c.execute(f'SELECT COUNT(*) FROM {t} WHERE company_id=?',(co,)).fetchone()[0] for k,t in
          [('workers','hr_workers'),('contracts','hr_contracts'),('leave','hr_leave_requests'),('shifts','hr_shifts'),
           ('punches','hr_attendance_events'),('portal_accounts','hr_portal_accounts'),('corrections','hr_correction_requests')]}
        issues={}
        issues['open_sessions']=c.execute("""SELECT COUNT(*) FROM hr_attendance_events e WHERE e.company_id=? AND e.kind<>'out'
          AND e.ordinal=(SELECT MAX(q.ordinal) FROM hr_attendance_events q WHERE q.company_id=e.company_id AND q.worker_id=e.worker_id)""",(co,)).fetchone()[0]
        issues['pending_corrections']=c.execute("SELECT COUNT(*) FROM hr_correction_requests WHERE company_id=? AND state='pending'",(co,)).fetchone()[0]
        issues['accepted_not_applied']=c.execute("SELECT COUNT(*) FROM hr_correction_requests WHERE company_id=? AND state='accepted_for_review' AND NOT EXISTS(SELECT 1 FROM hr_applied_corrections a WHERE a.request_id=hr_correction_requests.id)",(co,)).fetchone()[0]
        issues['inactive_open_sessions']=c.execute("""SELECT COUNT(*) FROM hr_workers w JOIN hr_attendance_events e ON e.company_id=w.company_id AND e.worker_id=w.id
          WHERE w.company_id=? AND w.active=0 AND e.kind<>'out' AND e.ordinal=(SELECT MAX(q.ordinal) FROM hr_attendance_events q WHERE q.company_id=w.company_id AND q.worker_id=w.id)""",(co,)).fetchone()[0]
        return {'schema':c.execute('PRAGMA user_version').fetchone()[0],'production_ready':False,'counts':counts,'issues':issues,
          'blockers':['Rectificación de fichajes omitidos, reversión, validación de cierres mensuales y conservación reglamentaria pendientes.','Calendarios oficiales, convenios y validación de contratos pendientes.',
           'Validación en dispositivos reales de PWA y QR, política de fichaje, recuperación de cuentas sin códigos, MFA administrativo, política de obligatoriedad MFA y limitación de accesos distribuida pendientes.',
           'Validación de custodia cifrada, análisis antimalware, rotación de claves, conservación y gestión de derechos pendientes.',
           'Auditoría de seguridad independiente, validación de carga en infraestructura comercial y revisión jurídica pendientes.'],
          'note':'Diagnóstico interno de alcance limitado; no equivale a una auditoría legal ni a una certificación.'}
def create(r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');x=identity(c,r);co,w=x['company_id'],x['worker_id']
        if set(d)!={'ordinal','proposed_at','reason'} or type(d['ordinal']) is not int or d['reason'] not in ('time_error','forgotten_punch','other'):raise HTTPException(422,'Solicitud inválida')
        e=one(c,'SELECT * FROM hr_attendance_events WHERE company_id=? AND worker_id=? AND ordinal=?',(co,w,d['ordinal']))
        try:
            t=datetime.fromisoformat(d['proposed_at'])
            if t.tzinfo is None or t.utcoffset() is None:raise ValueError()
            t=t.astimezone(timezone.utc)
            if t>datetime.now(timezone.utc) or t==datetime.fromisoformat(e['occurred']):raise ValueError()
            proposed=t.isoformat(timespec='microseconds')
        except (ValueError,TypeError,OverflowError):raise HTTPException(422,'Fecha propuesta inválida; debe incluir zona horaria y no ser futura')
        if c.execute('SELECT 1 FROM hr_applied_corrections WHERE event_id=?',(e['id'],)).fetchone():raise HTTPException(409,'Fichaje ya rectificado')
        if c.execute("SELECT 1 FROM hr_correction_requests WHERE company_id=? AND event_id=? AND state='pending'",(co,e['id'])).fetchone():raise HTTPException(409,'Ya existe una solicitud pendiente')
        i=c.execute('INSERT INTO hr_correction_requests(company_id,worker_id,event_id,proposed_at,reason,created_by) VALUES(?,?,?,?,?,?)',
          (co,w,e['id'],proposed,d['reason'],x['actor_id'])).lastrowid
        audit(c,{'id':x['actor_id']},co,'hr.correction.create',i)
        return {'id':i,'state':'pending','revision':0}
def list_data(c,co,worker_id,state,limit,offset):
    where="r.company_id=? AND (? IS NULL OR r.worker_id=?) AND (?='all' OR r.state=?)"
    args=(co,worker_id,worker_id,state,state)
    return {'items':rows(c,"""SELECT r.id,r.revision,r.proposed_at,r.reason,r.state,r.created,r.reviewed_at,
      e.ordinal,e.kind,e.occurred,w.code worker_code,EXISTS(SELECT 1 FROM hr_applied_corrections a WHERE a.request_id=r.id) applied,EXISTS(SELECT 1 FROM hr_applied_corrections a WHERE a.event_id=e.id) event_corrected FROM hr_correction_requests r JOIN hr_attendance_events e ON e.id=r.event_id
      AND e.company_id=r.company_id AND e.worker_id=r.worker_id JOIN hr_workers w ON w.company_id=r.company_id AND w.id=r.worker_id WHERE """+where+' ORDER BY r.id DESC LIMIT ? OFFSET ?',args+(limit,offset)),
      'total':c.execute('SELECT COUNT(*) FROM hr_correction_requests r WHERE '+where,args).fetchone()[0]}
def worker_list(r:Request,limit:int=50,offset:int=0):
    page(limit,offset)
    with db() as c:
        c.execute('BEGIN');x=identity(c,r);return list_data(c,x['company_id'],x['worker_id'],'all',limit,offset)
def admin_list(co:int,r:Request,state:str='all',limit:int=50,offset:int=0):
    page(limit,offset)
    if state not in ('all','pending','accepted_for_review','rejected'):raise HTTPException(422,'Estado inválido')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return list_data(c,co,None,state,limit,offset)
def review(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        x=one(c,'SELECT * FROM hr_correction_requests WHERE company_id=? AND id=?',(co,i))
        if set(d)!={'revision','state'} or d['state'] not in ('accepted_for_review','rejected'):raise HTTPException(422,'Resolución inválida')
        if type(d['revision']) is not int or d['revision']!=x['revision'] or x['state']!='pending':raise HTTPException(409,'Solicitud ya revisada')
        c.execute('UPDATE hr_correction_requests SET state=?,revision=revision+1,reviewed_by=?,reviewed_at=CURRENT_TIMESTAMP WHERE company_id=? AND id=?',(d['state'],u['id'],co,i))
        audit(c,u,co,'hr.correction.'+d['state'],i)
        return {'state':d['state'],'revision':x['revision']+1,'applied':False}
