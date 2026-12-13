"""Immutable applied time adjustments, separate from original attendance events."""
from datetime import datetime,timezone
from fastapi import Request,HTTPException
from hr_portal import identity

def register_rectifications(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_applied_corrections(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,
          event_id INTEGER NOT NULL UNIQUE REFERENCES hr_attendance_events(id),
          request_id INTEGER NOT NULL UNIQUE REFERENCES hr_correction_requests(id),
          effective_at TEXT NOT NULL,applied_by INTEGER NOT NULL REFERENCES users(id),
          applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_applied_scope BEFORE INSERT ON hr_applied_corrections
          WHEN NOT EXISTS(SELECT 1 FROM hr_correction_requests r JOIN hr_attendance_events e ON e.id=r.event_id
            WHERE r.id=NEW.request_id AND r.company_id=NEW.company_id AND r.worker_id=NEW.worker_id
            AND e.company_id=NEW.company_id AND e.worker_id=NEW.worker_id AND e.id=NEW.event_id
            AND r.state='accepted_for_review' AND r.proposed_at=NEW.effective_at)
          OR EXISTS(SELECT 1 FROM hr_attendance_events e LEFT JOIN hr_applied_corrections a ON a.event_id=e.id
            JOIN hr_attendance_events target ON target.id=NEW.event_id
            WHERE e.company_id=NEW.company_id AND e.worker_id=NEW.worker_id
            AND ((e.ordinal<target.ordinal AND COALESCE(a.effective_at,e.occurred)>NEW.effective_at)
              OR (e.ordinal>target.ordinal AND COALESCE(a.effective_at,e.occurred)<NEW.effective_at)))
          BEGIN SELECT RAISE(ABORT,'Rectificación incompatible'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS hr_applied_no_{op.lower()} BEFORE {op} ON hr_applied_corrections
              BEGIN SELECT RAISE(ABORT,'Rectificación protegida'); END""")
        c.execute("""CREATE VIEW IF NOT EXISTS hr_effective_attendance AS
          SELECT e.*,COALESCE(a.effective_at,e.occurred) effective_at,a.id correction_id
          FROM hr_attendance_events e LEFT JOIN hr_applied_corrections a ON a.event_id=e.id""")
        c.execute('PRAGMA user_version=69')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/hr/corrections/{i}/apply',apply,methods=['POST'])
    app.add_api_route('/api/c/{co}/hr/workers/{i}/effective-attendance',admin_history,methods=['GET'])
    app.add_api_route('/api/worker/effective-attendance',worker_history,methods=['GET'])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);return u

def apply(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        x=one(c,'SELECT * FROM hr_correction_requests WHERE company_id=? AND id=?',(co,i))
        if set(d)!={'revision'} or type(d['revision']) is not int:raise HTTPException(422,'Revisión inválida')
        if x['state']!='accepted_for_review' or x['revision']!=d['revision']:raise HTTPException(409,'Solicitud no admitida o modificada')
        if c.execute('SELECT 1 FROM hr_applied_corrections WHERE event_id=?',(x['event_id'],)).fetchone():raise HTTPException(409,'Fichaje ya rectificado')
        e=one(c,'SELECT * FROM hr_attendance_events WHERE company_id=? AND worker_id=? AND id=?',(co,x['worker_id'],x['event_id']))
        t=x['proposed_at']
        try:
            dt=datetime.fromisoformat(t)
            if dt.utcoffset()!=timezone.utc.utcoffset(None) or dt>datetime.now(timezone.utc):raise ValueError()
        except (ValueError,TypeError):raise HTTPException(422,'Hora propuesta inválida')
        args=(co,x['worker_id'],e['ordinal'])
        before=c.execute('SELECT effective_at FROM hr_effective_attendance WHERE company_id=? AND worker_id=? AND ordinal<? ORDER BY ordinal DESC LIMIT 1',args).fetchone()
        after=c.execute('SELECT effective_at FROM hr_effective_attendance WHERE company_id=? AND worker_id=? AND ordinal>? ORDER BY ordinal LIMIT 1',args).fetchone()
        if (before and t<before['effective_at']) or (after and t>after['effective_at']):raise HTTPException(409,'La propuesta altera el orden temporal de los fichajes')
        from hr_periods import guard
        guard(c,co,e['occurred'],t)
        j=c.execute('INSERT INTO hr_applied_corrections(company_id,worker_id,event_id,request_id,effective_at,applied_by) VALUES(?,?,?,?,?,?)',
          (co,x['worker_id'],e['id'],i,t,u['id'])).lastrowid
        audit(c,u,co,'hr.correction.apply',j)
        return {'applied':True,'id':j,'original_at':e['occurred'],'effective_at':t}

def history(c,co,i,limit,offset):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    return {'items':rows(c,'SELECT e.ordinal,e.kind,e.occurred,e.effective_at,e.correction_id,e.source,EXISTS(SELECT 1 FROM hr_qr_redemptions r WHERE r.event_id=e.id) qr FROM hr_effective_attendance e WHERE e.company_id=? AND e.worker_id=? ORDER BY e.ordinal DESC LIMIT ? OFFSET ?',(co,i,limit,offset)),
      'total':c.execute('SELECT COUNT(*) FROM hr_attendance_events WHERE company_id=? AND worker_id=?',(co,i)).fetchone()[0]}

def admin_history(co:int,i:int,r:Request,limit:int=50,offset:int=0):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);one(c,'SELECT id FROM hr_workers WHERE company_id=? AND id=?',(co,i))
        return history(c,co,i,limit,offset)

def worker_history(r:Request,limit:int=50,offset:int=0):
    with db() as c:
        c.execute('BEGIN');x=identity(c,r);return history(c,x['company_id'],x['worker_id'],limit,offset)
