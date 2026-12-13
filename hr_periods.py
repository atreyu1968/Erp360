"""Monthly attendance snapshots and audited reopening; not payroll closure."""
import calendar,hashlib,json
from datetime import date,datetime,timedelta,timezone
from zoneinfo import ZoneInfo
from fastapi import Request,HTTPException,Response
from hr_reports import compute
from accounting_reports import sheet,xlsx,pdf

def register_periods(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_period_events(
          company_id INTEGER NOT NULL REFERENCES companies(id),month TEXT NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
          zone TEXT NOT NULL,lo TEXT NOT NULL,hi TEXT NOT NULL CHECK(hi>lo),
          state TEXT NOT NULL CHECK(state IN ('closed','reopened')),snapshot TEXT,digest TEXT,
          reason TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,month,revision),
          CHECK((state='closed' AND snapshot IS NOT NULL AND length(digest)=64) OR
            (state='reopened' AND snapshot IS NULL AND digest IS NULL)))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_period_sequence BEFORE INSERT ON hr_period_events
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM hr_period_events WHERE company_id=NEW.company_id AND month=NEW.month),1)
          OR NEW.state=COALESCE((SELECT state FROM hr_period_events WHERE company_id=NEW.company_id AND month=NEW.month ORDER BY revision DESC LIMIT 1),'reopened')
          OR EXISTS(SELECT 1 FROM hr_period_events WHERE company_id=NEW.company_id AND zone<>NEW.zone)
          OR EXISTS(SELECT 1 FROM hr_period_events WHERE company_id=NEW.company_id AND month=NEW.month AND (lo<>NEW.lo OR hi<>NEW.hi))
          BEGIN SELECT RAISE(ABORT,'Secuencia de cierre inválida'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS hr_period_no_{op.lower()} BEFORE {op} ON hr_period_events
              BEGIN SELECT RAISE(ABORT,'Cierre protegido'); END""")
        c.execute("""CREATE VIEW IF NOT EXISTS hr_closed_periods AS SELECT p.company_id,p.month,p.lo,p.hi
          FROM hr_period_events p WHERE p.state='closed' AND p.revision=(SELECT MAX(q.revision) FROM hr_period_events q
          WHERE q.company_id=p.company_id AND q.month=p.month)""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_period_punch_lock BEFORE INSERT ON hr_attendance_events
          WHEN EXISTS(SELECT 1 FROM hr_closed_periods p WHERE p.company_id=NEW.company_id AND NEW.occurred>=p.lo AND NEW.occurred<p.hi)
          BEGIN SELECT RAISE(ABORT,'Período de jornada cerrado'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_period_correction_lock BEFORE INSERT ON hr_applied_corrections
          WHEN EXISTS(SELECT 1 FROM hr_closed_periods p JOIN hr_attendance_events e ON e.id=NEW.event_id
          WHERE p.company_id=NEW.company_id AND MIN(e.occurred,NEW.effective_at)<p.hi AND MAX(e.occurred,NEW.effective_at)>=p.lo)
          BEGIN SELECT RAISE(ABORT,'Período de jornada cerrado'); END""")
        c.execute('PRAGMA user_version=73')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','',listing),('GET','/{month}',detail),('POST','/{month}/close',close),
      ('POST','/{month}/reopen',reopen),('GET','/{month}/export',export)]:
        app.add_api_route('/api/c/{co}/hr/periods'+suffix,fn,methods=[method])
def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);return u
def bounds(month,zone):
    if zone not in ('Atlantic/Canary','Europe/Madrid','UTC'):raise HTTPException(422,'Zona no admitida')
    try:
        if len(month)!=7:raise ValueError()
        a=date.fromisoformat(month+'-01')
        b=a.replace(day=calendar.monthrange(a.year,a.month)[1])
        z=ZoneInfo(zone)
        lo=datetime.combine(a,datetime.min.time(),z).astimezone(timezone.utc)
        hi=datetime.combine(b+timedelta(days=1),datetime.min.time(),z).astimezone(timezone.utc)
        return a.isoformat(),b.isoformat(),lo.isoformat(timespec='microseconds'),hi.isoformat(timespec='microseconds')
    except (ValueError,KeyError,OverflowError,TypeError):raise HTTPException(422,'Mes inválido')
def guard(c,co,a,b):
    if c.execute('SELECT 1 FROM hr_closed_periods WHERE company_id=? AND lo<=? AND hi>? LIMIT 1',(co,max(a,b),min(a,b))).fetchone():
        raise HTTPException(409,'Período de jornada cerrado; requiere reapertura')
def current(c,co,month):
    return c.execute('SELECT * FROM hr_period_events WHERE company_id=? AND month=? ORDER BY revision DESC LIMIT 1',(co,month)).fetchone()
def reason(d):
    x=d.get('reason')
    if not isinstance(x,str) or not 1<=len(x.strip())<=200 or any(ord(v)<32 for v in x):raise HTTPException(422,'Motivo obligatorio, máximo 200 caracteres')
    return x.strip()
def revision(d,x):
    if type(d.get('revision')) is not int or d['revision']!=(x['revision'] if x else 0):raise HTTPException(409,'Período modificado')
def listing(co:int,r:Request,limit:int=50,offset:int=0):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'items':rows(c,"""SELECT p.month,p.zone,p.revision,p.state,p.digest,p.created FROM hr_period_events p WHERE p.company_id=?
          AND p.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=p.company_id AND q.month=p.month)
          ORDER BY p.month DESC LIMIT ? OFFSET ?""",(co,limit,offset)),
          'total':c.execute('SELECT COUNT(DISTINCT month) FROM hr_period_events WHERE company_id=?',(co,)).fetchone()[0]}
def detail(co:int,month:str,r:Request,export_revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);bounds(month,'UTC')
        x=current(c,co,month)
        target=one(c,"SELECT * FROM hr_period_events WHERE company_id=? AND month=? AND revision=? AND state='closed'",(co,month,export_revision)) if export_revision is not None else x
        workers=[{'id':w['id'],'code':w['code'],'name':w['given_name']+' '+w['surnames']} for w in verified(target)['workers']] if target and target['state']=='closed' else []
        return {'workers':workers,'export_revision':target['revision'] if target and target['state']=='closed' else None,'revision':x['revision'] if x else 0,'state':x['state'] if x else 'open','zone':x['zone'] if x else None,
          'history':rows(c,'SELECT revision,state,zone,digest,reason,actor,created FROM hr_period_events WHERE company_id=? AND month=? ORDER BY revision DESC LIMIT 100',(co,month))}
def close(co:int,month:str,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=current(c,co,month);revision(d,x);why=reason(d)
        zone=d.get('zone');a,b,lo,hi=bounds(month,zone)
        if hi>datetime.now(timezone.utc).isoformat(timespec='microseconds'):raise HTTPException(409,'Solo meses finalizados')
        if x and x['state']=='closed':raise HTTPException(409,'Período ya cerrado')
        if c.execute('SELECT 1 FROM hr_period_events WHERE company_id=? AND zone<>?',(co,zone)).fetchone():raise HTTPException(409,'La zona de cierre de la empresa es fija')
        data=compute(c,co,a,b,zone)
        if data['totals']['incomplete_workers']:raise HTTPException(409,'Existen sesiones abiertas al corte; no se admite cierre')
        pending=c.execute("""SELECT COUNT(*) FROM hr_correction_requests r JOIN hr_attendance_events e ON e.id=r.event_id
          WHERE r.company_id=? AND r.state IN ('pending','accepted_for_review')
          AND NOT EXISTS(SELECT 1 FROM hr_applied_corrections a WHERE a.event_id=e.id)
          AND MIN(e.occurred,r.proposed_at)<? AND MAX(e.occurred,r.proposed_at)>=?""",(co,hi,lo)).fetchone()[0]
        if pending:raise HTTPException(409,'Existen rectificaciones pendientes que afectan al período')
        events=rows(c,"""SELECT e.worker_id,e.ordinal,e.kind,e.occurred,e.effective_at,e.source,
          EXISTS(SELECT 1 FROM hr_qr_redemptions r WHERE r.event_id=e.id) qr
          FROM hr_effective_attendance e WHERE e.company_id=? AND e.effective_at>=? AND e.effective_at<?
          ORDER BY e.worker_id,e.ordinal LIMIT 20001""",(co,lo,hi))
        if len(events)>20000:raise HTTPException(422,'Máximo 20000 fichajes por cierre en esta versión')
        data['events']=events;data['month']=month;data['revision']=d['revision']+1
        raw=json.dumps(data,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)
        sha=hashlib.sha256(raw.encode()).hexdigest()
        c.execute('INSERT INTO hr_period_events(company_id,month,revision,zone,lo,hi,state,snapshot,digest,reason,actor) VALUES(?,?,?,?,?, ?,?,?,?,?,?)',
          (co,month,data['revision'],zone,lo,hi,'closed',raw,sha,why,u['id']))
        audit(c,u,co,'hr.period.close',month+'/'+str(data['revision']))
        return {'revision':data['revision'],'digest':sha,'state':'closed'}
def reopen(co:int,month:str,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=current(c,co,month);revision(d,x);why=reason(d)
        if not x or x['state']!='closed':raise HTTPException(409,'Período no cerrado')
        rev=x['revision']+1
        c.execute("""INSERT INTO hr_period_events(company_id,month,revision,zone,lo,hi,state,reason,actor)
          VALUES(?,?,?,?,?,?,'reopened',?,?)""",(co,month,rev,x['zone'],x['lo'],x['hi'],why,u['id']))
        audit(c,u,co,'hr.period.reopen',month+'/'+str(rev));return {'revision':rev,'state':'reopened'}
def verified(x):
    raw=x['snapshot']
    if not raw or hashlib.sha256(raw.encode()).hexdigest()!=x['digest']:raise HTTPException(503,'Instantánea de cierre no verificable')
    return json.loads(raw)
def export(co:int,month:str,r:Request,revision:int,format:str='xlsx',worker_id:int|None=None):
    if format not in ('pdf','xlsx') or (format=='pdf' and worker_id is None):raise HTTPException(422,'PDF requiere trabajador')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co)
        x=one(c,"SELECT * FROM hr_period_events WHERE company_id=? AND month=? AND revision=? AND state='closed'",(co,month,revision))
        d=verified(x)
        workers=[w for w in d['workers'] if worker_id is None or w['id']==worker_id]
        if worker_id is not None and not workers:raise HTTPException(404,'Trabajador no incluido')
        events=[e for e in d['events'] if worker_id is None or e['worker_id']==worker_id]
        audit(c,u,co,'hr.period.export',month+'/'+str(revision))
    codes={w['id']:w['code'] for w in workers}
    meta={'informe':'Cierre interno de jornada','empresa':d['company'],'ejercicio':month,'zona':d['zone'],'revisión':revision,
      'SHA256 de instantánea':x['digest'],'advertencia':'Ensayo. No es nómina ni registro oficial. Planificación y plantilla al cierre.'}
    sheets=[sheet('Jornada',['Código','Trabajador','Minutos previstos','Segundos efectivos','Diferencia segundos'],
      [[w['code'],w['given_name']+' '+w['surnames'],w['planned_minutes'],w['worked_seconds_closed'],w['difference_seconds']] for w in workers]),
      sheet('Fichajes',['Código','N.º','Evento','Original UTC','Efectiva UTC','Origen','QR'],
      [[codes[e['worker_id']],e['ordinal'],e['kind'],e['occurred'],e['effective_at'],e['source'],e['qr']] for e in events])]
    raw=pdf(meta,sheets,footer='Registro interno de ensayo · No es nómina ni documento oficial') if format=='pdf' else xlsx(meta,sheets)
    return Response(raw,media_type='application/pdf' if format=='pdf' else 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      headers={'Content-Disposition':f'attachment; filename="ERP360-jornada-{month}-R{revision}.{format}"','Cache-Control':'no-store'})
