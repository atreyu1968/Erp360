"""Read-only internal HR indicators. No legal absence or overtime classification."""
from datetime import datetime,date,timedelta,timezone
from zoneinfo import ZoneInfo
from fastapi import Request,HTTPException,Response
from hr_schedules import period
from hr_attendance import calculate
from accounting_reports import sheet,xlsx

MAX_WORKERS=1000
MAX_EVENTS=100000
def register_hr_reports(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute('CREATE INDEX IF NOT EXISTS hr_attendance_report ON hr_attendance_events(company_id,worker_id,occurred)')
        c.execute('PRAGMA user_version=67')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/hr/reports',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/hr/reports/export',export,methods=['GET'])
def access(c,r,co):
    u=auth(c,r);permit(c,u,co,'rrhh')
def compute(c,co,start,end,zone,center_id=None):
    a,b=period(start,end)
    if zone not in ('Atlantic/Canary','Europe/Madrid','UTC'):raise HTTPException(422,'Zona no admitida')
    try:
        z=ZoneInfo(zone);lo=datetime.combine(date.fromisoformat(a),datetime.min.time(),z).astimezone(timezone.utc)
        hi=datetime.combine(date.fromisoformat(b)+timedelta(days=1),datetime.min.time(),z).astimezone(timezone.utc)
    except (ValueError,OverflowError,KeyError):raise HTTPException(422,'Fecha o zona no disponible')
    if center_id is not None:one(c,'SELECT id FROM centers WHERE company_id=? AND id=?',(co,center_id))
    company=one(c,'SELECT name FROM companies WHERE id=?',(co,))['name']
    # Center filter is the CURRENT organizational assignment, not historic attribution.
    workers=rows(c,"""SELECT w.id,w.code,w.given_name,w.surnames,w.active,z.name center,p.name position,d.name department
      FROM hr_workers w JOIN centers z ON z.company_id=w.company_id AND z.id=w.center_id
      JOIN hr_positions p ON p.company_id=w.company_id AND p.id=w.position_id
      JOIN hr_departments d ON d.company_id=p.company_id AND d.id=p.department_id
      WHERE w.company_id=? AND (? IS NULL OR w.center_id=?) ORDER BY w.code LIMIT ?""",(co,center_id,center_id,MAX_WORKERS+1))
    if len(workers)>MAX_WORKERS:raise HTTPException(422,'Acota por centro; máximo 1000 trabajadores')
    bounds=(lo.isoformat(timespec='microseconds'),hi.isoformat(timespec='microseconds'))
    totals=dict(workers=len(workers),active_workers=0,planned_minutes=0,worked_seconds_closed=0,incomplete_workers=0,
      vacation_days=0,permission_days=0,absence_days=0,pending_requests=0,recorded_contracts=0,ends_in_period=0)
    out=[];event_count=0;ends=[]
    for w in workers:
        i=w['id'];args=(co,i)
        ev=rows(c,'SELECT kind,effective_at occurred FROM hr_effective_attendance WHERE company_id=? AND worker_id=? AND effective_at<? ORDER BY ordinal LIMIT ?',args+(bounds[1],MAX_EVENTS+1-event_count))
        event_count+=len(ev)
        if event_count>MAX_EVENTS:raise HTTPException(422,'Historial demasiado extenso; acota por centro')
        after=c.execute('SELECT kind,effective_at occurred FROM hr_effective_attendance WHERE company_id=? AND worker_id=? AND effective_at>=? ORDER BY ordinal LIMIT 1',args+(bounds[1],)).fetchone()
        try:
            secs,status=calculate(ev,lo,hi)
            if after and status in ('in','resume'):secs,_=calculate(ev+[dict(after)],lo,hi)
        except (ValueError,TypeError,KeyError):raise HTTPException(409,'Historial de fichajes incoherente')
        planned=c.execute("SELECT COALESCE(SUM(end_min-start_min),0) FROM hr_shifts WHERE company_id=? AND worker_id=? AND day BETWEEN ? AND ? AND state='planned'",args+(a,b)).fetchone()[0]
        vals={k:0 for k in ('vacation_days','permission_days','absence_days','pending_requests')}
        for l in c.execute("SELECT kind,state,start_date,end_date FROM hr_leave_requests WHERE company_id=? AND worker_id=? AND start_date<=? AND end_date>=? AND state IN ('approved','pending')",args+(b,a)):
            if l['state']=='pending':vals['pending_requests']+=1
            else:vals[l['kind']+'_days']+=(date.fromisoformat(min(b,l['end_date']))-date.fromisoformat(max(a,l['start_date']))).days+1
        contracts=rows(c,"""SELECT h.code,CASE WHEN z.id IS NULL THEN h.end_date ELSE z.end_date END end_date,COALESCE(z.terminated,0) terminated
          FROM hr_contracts h LEFT JOIN hr_contract_changes z ON z.company_id=h.company_id AND z.contract_id=h.id
            AND z.ordinal=(SELECT MAX(q.ordinal) FROM hr_contract_changes q WHERE q.company_id=h.company_id AND q.contract_id=h.id)
          WHERE h.company_id=? AND h.worker_id=? AND h.state='recorded'""",args)
        due=[x for x in contracts if x['end_date'] and a<=x['end_date']<=b]
        if len(ends)+len(due)>10000:raise HTTPException(422,'Demasiados vencimientos; acota por centro o fechas')
        ends.extend({**x,'worker_code':w['code']} for x in due)
        record={**w,**vals,'planned_minutes':planned,'worked_seconds_closed':secs,'difference_seconds':secs-planned*60,
          'incomplete_at_cutoff':status!='out','recorded_contracts':len(contracts),'ends_in_period':len(due)}
        out.append(record)
        for k in vals:totals[k]+=vals[k]
        totals['active_workers']+=w['active'];totals['planned_minutes']+=planned;totals['worked_seconds_closed']+=secs
        totals['incomplete_workers']+=int(status!='out');totals['recorded_contracts']+=len(contracts);totals['ends_in_period']+=len(due)
    totals['difference_seconds']=totals['worked_seconds_closed']-totals['planned_minutes']*60
    return {'company':company,'start':a,'end':b,'zone':zone,'center_id':center_id,'center_scope':'current_assignment',
      'totals':totals,'workers':out,'expirations':sorted(ends,key=lambda x:(x['end_date'],x['worker_code'],x['code'])),'laboratory':True}
def detail(co:int,r:Request,start:str,end:str,zone:str='Atlantic/Canary',center_id:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return compute(c,co,start,end,zone,center_id)
def export(co:int,r:Request,start:str,end:str,zone:str='Atlantic/Canary',center_id:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=compute(c,co,start,end,zone,center_id)
    labels={'workers':'Trabajadores actuales e históricos','active_workers':'Activos administrativos actuales','planned_minutes':'Minutos previstos','worked_seconds_closed':'Segundos efectivos de intervalos cerrados','difference_seconds':'Diferencia en segundos','incomplete_workers':'Sesiones abiertas al corte','vacation_days':'Días naturales de vacaciones aprobadas','permission_days':'Días naturales de permisos aprobados','absence_days':'Días naturales de ausencias genéricas aprobadas','pending_requests':'Solicitudes pendientes intersectantes','recorded_contracts':'Contratos registrados acumulados','ends_in_period':'Fines previstos en período'}
    meta={'informe':'Indicadores internos de RRHH','empresa':d['company'],'ejercicio':d['start']+' / '+d['end'],'zona':zone,'centro':'Asignación actual; '+str(center_id or 'todos'),'advertencia':'Solo datos ficticios. Diferencias no equivalen a horas extraordinarias. No es informe oficial.'}
    sheets=[sheet('Resumen',['Indicador','Valor'],[[labels[k],v] for k,v in d['totals'].items()]),
      sheet('Plantilla',['Código','Nombre','Apellidos','Centro actual','Departamento actual','Puesto actual','Activo actual','Minutos previstos','Segundos efectivos registrados','Diferencia segundos','Sesión abierta al corte','Vacaciones días','Permisos días','Ausencias días','Pendientes','Contratos acumulados','Fines en período'],
      [[w['code'],w['given_name'],w['surnames'],w['center'],w['department'],w['position'],w['active'],w['planned_minutes'],w['worked_seconds_closed'],w['difference_seconds'],int(w['incomplete_at_cutoff']),w['vacation_days'],w['permission_days'],w['absence_days'],w['pending_requests'],w['recorded_contracts'],w['ends_in_period']] for w in d['workers']]),
      sheet('Vencimientos',['Trabajador','Contrato','Fin previsto','Finalización registrada'],[[e['worker_code'],e['code'],e['end_date'],e['terminated']] for e in d['expirations']])]
    return Response(xlsx(meta,sheets),media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',headers={'Content-Disposition':'attachment; filename="erp360-rrhh-interno.xlsx"'})
