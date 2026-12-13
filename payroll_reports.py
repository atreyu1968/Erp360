"""Historical internal reports from closed synthetic payrolls. No tax filing."""
import hashlib,json
from collections import defaultdict
from datetime import datetime,timezone
from fastapi import Request,HTTPException,Response
from payroll import access
from payroll_approval import verified as approval_verified
from payroll_calculation import verified as calculation_verified
from payroll_accounting import verified as proposal_verified, historical_items,build_detailed
from payroll_withholding import verified as withholding_verified
from payroll_pdf import collect
from hr_periods import verified as period_verified
from payroll_remittances import month_of,canonical
from accounting_reports import sheet,xlsx,pdf

FIELDS=('gross_cents','salary_cents','non_salary_cents','manual_deductions_cents','worker_contributions_cents',
        'employer_contributions_cents','withholding_cents','deductions_cents','net_cents','employer_cost_cents')
LABELS=('Devengado','Salarial','Extrasalarial','Deducciones manuales','Cuotas trabajador','Cuotas empresa','Retención simulada','Deducciones totales','Líquido','Coste parcial')
MAX_ROWS=5000

def register_payroll_reports(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c);c.execute('PRAGMA user_version=87')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/payroll-reports',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/payroll-reports/export',export,methods=['GET'])

def scope(start,end):
    month_of(start);month_of(end)
    a=int(start[:4])*12+int(start[5:]);b=int(end[:4])*12+int(end[5:])
    if not 0<=b-a<=11:raise HTTPException(422,'Intervalo máximo de doce meses')

def historical(c,co,h,e):
    i=h['id'];frozen=approval_verified(e)
    if h['state']!='draft' or hashlib.sha256(h['input_snapshot'].encode()).hexdigest()!=h['input_digest']:raise HTTPException(503,'Borrador histórico no íntegro')
    origin=json.loads(h['input_snapshot'])
    calc=one(c,'SELECT * FROM payroll_calculations WHERE company_id=? AND draft_id=? AND revision=?',(co,i,e['calculation_revision']))
    p=one(c,'SELECT * FROM payroll_accounting_proposals WHERE company_id=? AND draft_id=? AND revision=?',(co,i,e['proposal_revision']))
    d=calculation_verified(calc);prop=proposal_verified(p)
    expected={'calculation_revision':calc['revision'],'calculation_digest':calc['digest'],'calculation_actor':calc['actor'],
              'proposal_revision':p['revision'],'proposal_digest':p['digest'],'proposal_actor':p['actor'],
              'draft_digest':h['input_digest'],'period_revision':h['period_revision'],'month':h['month'],
              'totals':d['totals'],'legal_validated':False,'posted':False}
    if frozen!=expected or prop['method']!='synthetic_accounting_v2' or prop['calculation_revision']!=calc['revision'] or prop['calculation_digest']!=calc['digest'] or p['calculation_revision']!=calc['revision']:raise HTTPException(503,'Cierre salarial no conciliado')
    # Reuse the historical receipt validator for the exact calculation and its inputs.
    collect(c,co,i,'salary',calc['revision'])
    accounts={v['role']:{'id':v['account_id'],'code':v['account_code'],'name':v['account_name'],'revision':v['account_revision']} for v in prop['lines']}
    rebuilt=build_detailed(historical_items(c,co,i,calc,d),accounts)
    if any(prop[k]!=v for k,v in rebuilt.items()):raise HTTPException(503,'Propuesta histórica no conciliada')
    period=one(c,"SELECT * FROM hr_period_events WHERE company_id=? AND month=? AND revision=? AND state='closed'",(co,h['month'],h['period_revision']))
    ps=period_verified(period)
    w=next((v for v in ps['workers'] if v['id']==h['worker_id']),None)
    if not w or origin['worker']['id']!=h['worker_id'] or origin['period_digest']!=period['digest'] or w['code']!=origin['worker']['code']:raise HTTPException(503,'Adscripción histórica no verificable')
    wh=one(c,'SELECT * FROM payroll_withholding_simulations WHERE company_id=? AND draft_id=? AND revision=?',(co,i,calc['withholding_revision']))
    withholding=withholding_verified(wh)
    return {'draft_id':i,'worker_id':h['worker_id'],'worker_code':w['code'],'month':h['month'],
            'center':w.get('center') or 'Sin adscripción histórica','department':w.get('department') or 'Sin adscripción histórica',
            'payment_date':withholding['payment_date'],'tax_year':withholding['tax_year'],
            'approval_revision':e['revision'],'approval_digest':e['digest'],'calculation_revision':calc['revision'],
            **{k:d['totals'][k] for k in FIELDS}}

def summarize(items,keys):
    groups={}
    for v in items:
        key=tuple(v[k] for k in keys)
        if key not in groups:groups[key]={**dict(zip(keys,key)),'payroll_count':0,**dict.fromkeys(FIELDS,0)}
        a=groups[key];a['payroll_count']+=1
        for k in FIELDS:a[k]+=v[k]
    return [groups[k] for k in sorted(groups)]

def compute(c,co,start,end):
    scope(start,end)
    company=one(c,'SELECT name FROM companies WHERE id=?',(co,))['name']
    candidates=rows(c,"""SELECT d.id,e.revision FROM payroll_drafts d JOIN payroll_approval_events e ON e.company_id=d.company_id AND e.draft_id=d.id
      WHERE d.company_id=? AND d.month BETWEEN ? AND ? AND e.state='closed'
      AND e.revision=(SELECT MAX(q.revision) FROM payroll_approval_events q WHERE q.company_id=e.company_id AND q.draft_id=e.draft_id)
      ORDER BY d.month,d.id LIMIT ?""",(co,start,end,MAX_ROWS+1))
    if len(candidates)>MAX_ROWS:raise HTTPException(422,'Demasiadas nóminas; acota los meses')
    items=[]
    for v in candidates:
        h=one(c,'SELECT * FROM payroll_drafts WHERE company_id=? AND id=?',(co,v['id']))
        e=one(c,'SELECT * FROM payroll_approval_events WHERE company_id=? AND draft_id=? AND revision=?',(co,v['id'],v['revision']))
        items.append(historical(c,co,h,e))
    other=c.execute("""SELECT COUNT(*) FROM payroll_drafts d WHERE d.company_id=? AND d.month BETWEEN ? AND ?
      AND d.state='draft' AND NOT EXISTS(SELECT 1 FROM payroll_approval_events e WHERE e.company_id=d.company_id AND e.draft_id=d.id AND e.state='closed')""",(co,start,end)).fetchone()[0]
    return {'company':company,'start':start,'end':end,'currency':'EUR','laboratory':True,'legal_validated':False,
        'organizational_scope':'attendance_closure_snapshot','excluded_open_drafts':other,
        'totals':{'payroll_count':len(items),**{k:sum(v[k] for v in items) for k in FIELDS}},
        'monthly':summarize(items,('month',)),'workers':summarize(items,('worker_id','worker_code')),
        'centers':summarize(items,('center',)),'departments':summarize(items,('department',)),
        'retention_by_simulated_year':[{'tax_year':v['tax_year'],'payroll_count':v['payroll_count'],'withholding_cents':v['withholding_cents']} for v in summarize(items,('tax_year',))],
        'items':items}

def detail(co:int,r:Request,start:str,end:str):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return compute(c,co,start,end)

def report_sheets(d):
    headers=[v+' (EUR)' for v in LABELS]
    out=[sheet('Totales',['Nóminas']+headers,[[d['totals']['payroll_count']]+[d['totals'][k] for k in FIELDS]])]
    for key,name,keys,names in [('monthly','Meses',('month',),['Mes']),('workers','Trabajadores',('worker_id','worker_code'),['ID','Código']),
       ('centers','Centros',('center',),['Centro al cierre']),('departments','Departamentos',('department',),['Departamento al cierre'])]:
        out.append(sheet(name,names+['Nóminas']+headers,[[v[k] for k in keys]+[v['payroll_count']]+[v[k] for k in FIELDS] for v in d[key]]))
    out.append(sheet('Retenciones simuladas',['Ejercicio simulado','Nóminas','Retención (EUR)'],[[v['tax_year'],v['payroll_count'],v['withholding_cents']] for v in d['retention_by_simulated_year']]))
    out.append(sheet('Trazabilidad',['Borrador','Código','Mes','Fecha prevista','Revisión cierre','Huella cierre','Cálculo','Líquido (EUR)'],
        [[v['draft_id'],v['worker_code'],v['month'],v['payment_date'],v['approval_revision'],v['approval_digest'],v['calculation_revision'],v['net_cents']] for v in d['items']]))
    return out

def export(co:int,r:Request,start:str,end:str,format:str='xlsx'):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co);d=compute(c,co,start,end)
        meta={'informe':'Informes salariales internos de ensayo','empresa':d['company'],'ejercicio':start+' / '+end,
              'moneda':'EUR','generado UTC':datetime.now(timezone.utc).isoformat(timespec='seconds'),
              'advertencia':'Datos sintéticos. No es declaración fiscal, prueba de pago ni liquidación oficial.',
              'adscripción':'Centro y departamento de la instantánea histórica de jornada; agrupados por nombre.',
              'retenciones':'Fecha prevista simulada; no acredita pagos ni ejercicio fiscal real.',
              'borradores abiertos excluidos':d['excluded_open_drafts'],'huella SHA256':hashlib.sha256(canonical(d).encode()).hexdigest()}
        sheets=report_sheets(d)
        raw=xlsx(meta,sheets) if format=='xlsx' else pdf(meta,sheets,footer='Ensayo salarial interno · Sin validez laboral o fiscal')
        audit(c,u,co,'payroll.reports.export',start+'/'+end+'/'+format)
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
       headers={'Content-Disposition':f'attachment; filename="ERP360-nominas-ENSAYO-{start}-{end}.{format}"','Cache-Control':'no-store'})
