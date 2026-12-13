"""Supervisor-recorded attendance laboratory; UTC server timestamps, append-only."""
from datetime import datetime,timezone,date,timedelta
from zoneinfo import ZoneInfo
import re
from fastapi import Request,HTTPException
from hr_contracts import iso

NEXT={'out':('in',),'in':('pause','out'),'pause':('resume','out'),'resume':('pause','out')}
def register_attendance(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_attendance_events(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,center_id INTEGER NOT NULL REFERENCES centers(id),
          ordinal INTEGER NOT NULL CHECK(ordinal>0),kind TEXT NOT NULL CHECK(kind IN ('in','out','pause','resume')),
          occurred TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),
          source TEXT NOT NULL DEFAULT 'supervisor' CHECK(source='supervisor'),
          request_key TEXT NOT NULL,UNIQUE(company_id,worker_id,ordinal),UNIQUE(company_id,worker_id,request_key),
          FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_attendance_sequence BEFORE INSERT ON hr_attendance_events
          WHEN NEW.ordinal<>(SELECT COALESCE(MAX(ordinal),0)+1 FROM hr_attendance_events WHERE company_id=NEW.company_id AND worker_id=NEW.worker_id)
          OR EXISTS(SELECT 1 FROM hr_attendance_events WHERE company_id=NEW.company_id AND worker_id=NEW.worker_id AND occurred>NEW.occurred)
          OR NOT EXISTS(SELECT 1 FROM centers WHERE company_id=NEW.company_id AND id=NEW.center_id)
          BEGIN SELECT RAISE(ABORT,'Secuencia de fichaje inválida'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS hr_attendance_no_{op.lower()} BEFORE {op} ON hr_attendance_events
              BEGIN SELECT RAISE(ABORT,'Fichaje protegido'); END""")
        c.execute('PRAGMA user_version=65')
    g['migrate']=migrate
    for method,path,fn in [('GET','hr/workers/{i}/attendance',listing),
      ('POST','hr/workers/{i}/attendance',record),('GET','hr/workers/{i}/attendance-summary',summary)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])
def now():
    return datetime.now(timezone.utc)
def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);return u
def worker(c,co,i):
    return one(c,'SELECT * FROM hr_workers WHERE company_id=? AND id=?',(co,i))
def latest(c,co,i):
    return c.execute('SELECT * FROM hr_attendance_events WHERE company_id=? AND worker_id=? ORDER BY ordinal DESC LIMIT 1',(co,i)).fetchone()
def state(x):
    return {'ordinal':x['ordinal'] if x else 0,'kind':x['kind'] if x else 'out','next':list(NEXT[x['kind'] if x else 'out'])}
def listing(co:int,i:int,r:Request,limit:int=50,offset:int=0):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);worker(c,co,i)
        return {'state':state(latest(c,co,i)),'items':rows(c,'SELECT * FROM hr_attendance_events WHERE company_id=? AND worker_id=? ORDER BY ordinal DESC LIMIT ? OFFSET ?',(co,i,limit,offset)),
          'total':c.execute('SELECT COUNT(*) FROM hr_attendance_events WHERE company_id=? AND worker_id=?',(co,i)).fetchone()[0],'limit':limit,'offset':offset}
def record(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);w=worker(c,co,i)
        return record_event(c,u,co,i,w,d,'supervisor')

def record_event(c,u,co,i,w,d,source):
    if set(d)!={'kind','ordinal','request_key'}:raise HTTPException(422,'Campos de fichaje inválidos')
    k=d.get('kind');key=d.get('request_key');ordinal=d.get('ordinal')
    if not isinstance(k,str) or k not in NEXT or type(ordinal) is not int or not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',key):raise HTTPException(422,'Fichaje inválido')
    existing=c.execute('SELECT * FROM hr_attendance_events WHERE company_id=? AND worker_id=? AND request_key=?',(co,i,key)).fetchone()
    if existing:
        if existing['kind']!=k or existing['ordinal']!=ordinal+1 or existing['actor']!=u['id'] or existing['source']!=source:raise HTTPException(409,'Clave de solicitud reutilizada')
        return {'event':dict(existing),'replayed':True}
    last=latest(c,co,i);s=state(last)
    if ordinal!=s['ordinal'] or k not in s['next']:raise HTTPException(409,'Estado de jornada modificado o acción incompatible')
    if k=='in' and not w['active']:raise HTTPException(409,'Trabajador inactivo')
    # Preserve the entry center throughout a session even if reassigned meanwhile.
    z=w['center_id'] if k=='in' else last['center_id']
    t=now().isoformat(timespec='microseconds')
    if last and (t<last['occurred'] or t<c.execute('SELECT effective_at FROM hr_effective_attendance WHERE id=?',(last['id'],)).fetchone()[0]):raise HTTPException(409,'Reloj del servidor retrocedido')
    from hr_periods import guard
    guard(c,co,t,t)
    j=c.execute('INSERT INTO hr_attendance_events(company_id,worker_id,center_id,ordinal,kind,occurred,actor,request_key,source) VALUES(?,?,?,?,?,?,?,?,?)',
      (co,i,z,ordinal+1,k,t,u['id'],key,source)).lastrowid
    audit(c,u,co,'hr.attendance.'+k,j)
    return {'event':dict(one(c,'SELECT * FROM hr_attendance_events WHERE id=?',(j,))),'replayed':False}
def calculate(events,lo,hi):
    seconds=0;opened=None;status='out'
    for e in events:
        k=e['kind'];t=datetime.fromisoformat(e['occurred'])
        if k not in NEXT[status]:raise ValueError('Secuencia inválida')
        if status in ('in','resume'):
            if opened is None or t<opened:raise ValueError('Tiempo inválido')
            seconds+=max(0,(min(t,hi)-max(opened,lo)).total_seconds())
        opened=t if k in ('in','resume') else None
        status=k
    return int(seconds),status
def summary(co:int,i:int,r:Request,start:str,end:str,zone:str='Atlantic/Canary'):
    a,b=iso(start),iso(end)
    if a>b or (date.fromisoformat(b)-date.fromisoformat(a)).days>92:raise HTTPException(422,'Intervalo máximo de 93 días')
    if zone not in ('Atlantic/Canary','Europe/Madrid','UTC'):raise HTTPException(422,'Zona no admitida')
    try:
        z=ZoneInfo(zone);lo=datetime.combine(date.fromisoformat(a),datetime.min.time(),z).astimezone(timezone.utc)
        hi=datetime.combine(date.fromisoformat(b)+timedelta(days=1),datetime.min.time(),z).astimezone(timezone.utc)
    except (ValueError,OverflowError,KeyError):raise HTTPException(422,'Fecha o zona no disponible')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);worker(c,co,i)
        events=rows(c,'SELECT kind,effective_at occurred FROM hr_effective_attendance WHERE company_id=? AND worker_id=? AND effective_at<? ORDER BY ordinal',(co,i,hi.isoformat(timespec='microseconds')))
        # Include first following event to close a work interval crossing the cutoff.
        after=c.execute('SELECT kind,effective_at occurred FROM hr_effective_attendance WHERE company_id=? AND worker_id=? AND effective_at>=? ORDER BY ordinal LIMIT 1',(co,i,hi.isoformat(timespec='microseconds'))).fetchone()
        try:seconds,status=calculate(events,lo,hi)
        except ValueError:raise HTTPException(409,'Historial incoherente')
        if after and status in ('in','resume'):
            seconds,_=calculate(events+[dict(after)],lo,hi)
        planned=c.execute("SELECT COALESCE(SUM(end_min-start_min),0) FROM hr_shifts WHERE company_id=? AND worker_id=? AND day BETWEEN ? AND ? AND state='planned'",(co,i,a,b)).fetchone()[0]
        return {'start':a,'end':b,'zone':zone,'worked_seconds_closed':seconds,'planned_minutes':planned,
          'difference_seconds':seconds-planned*60,'incomplete_at_cutoff':status!='out','laboratory':True}
