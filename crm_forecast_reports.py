"""CRM forecast exports and comparison with approved sales-account budgets."""
from datetime import date
import calendar
from fastapi import Request,HTTPException,Response
from crm_forecast import build
from crm_forecast_snapshots import unpack,compare,canonical,digest
from crm_opportunities import access
from crm_acl import require_global
from management_budgets import access as budget_access
from management_variances import payload
from accounting_reports import sheet,xlsx,pdf

def register_forecast_reports(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    root='/api/c/{co}/crm/forecast'
    for suffix,fn in [('/export',export_live),('/snapshots/{i}/export',export_saved),
        ('/budgets',budgets),('/budgets/{i}',budget_compare),('/budgets/{i}/export',budget_export)]:
        app.add_api_route(root+suffix,fn,methods=['GET'])

def authorize(c,r,co):
    u=access(c,r,co);require_global(c,u,co);return u

def freeze_names(d):
    d['team_name']=next((t['name'] for t in d.pop('teams') if t['id']==d['team_id']),None)
    d['owner_name']=next((u['email'] for u in d.pop('users') if u['id']==d['owner_id']),None)
    return d

def sheets(d):
    heads=['Abiertas','Cartera (EUR)','Ganadas CRM (EUR)','Pesimista (EUR)','Base (EUR)','Optimista (EUR)','Objetivo (EUR)','Desviación prevista (EUR)']
    def vals(v):
        return [v['open_count'],v['open_cents'],v['won_cents'],v['pessimistic_projection_cents'],v['base_projection_cents'],v['optimistic_projection_cents'],v['target_cents'] if v['goal_count'] else None,v['base_gap_cents']]
    return [sheet('Resumen',heads,[vals(d['totals'])]),
        sheet('Mensual',['Mes']+heads,[[v['month'],*vals(v)] for v in d['monthly']]),
        sheet('Trimestral',['Trimestre','Meses']+heads,[[v['quarter'],', '.join(v['months']),*vals(v)] for v in d['quarterly']]),
        sheet('Cartera excluida',['Concepto','Oportunidades','Importe (EUR)','Ponderado (EUR)'],
          [['Vencidas',d['overdue']['open_count'],d['overdue']['open_cents'],d['overdue']['base_cents']],
           ['Fuera del horizonte',d['outside']['open_count'],d['outside']['open_cents'],d['outside']['base_cents']]])]

def metadata(company,d):
    return {'informe':'Previsión comercial CRM','empresa':company,'ejercicio':d['start']+' · '+str(d['months'])+' meses',
      'fecha_base':d['as_at'],'equipo':d.get('team_name') or 'Todos','comercial':d.get('owner_name') or 'Todos',
      'reducción_pesimista_pp':d['down_bp']/100,'incremento_optimista_pp':d['up_bp']/100,'alcance':d['note'],
      'huella_informe':digest(canonical(d))}

def render(format,meta,docs,name):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    raw=xlsx(meta,docs) if format=='xlsx' else pdf(meta,docs,footer='ERP360 · Previsión comercial interna · No equivale a facturación')
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
       headers={'Content-Disposition':f'attachment; filename="{name}.{format}"','Cache-Control':'no-store'})

def export_live(co:int,r:Request,format:str,start:str|None=None,months:int=12,down_bp:int=1500,up_bp:int=1500,team_id:int|None=None,owner_id:int|None=None):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');authorize(c,r,co);d=freeze_names(build(c,co,start,months,down_bp,up_bp,team_id,owner_id))
        meta=metadata(one(c,'SELECT name FROM companies WHERE id=?',(co,))['name'],d);docs=sheets(d)
    response=render(format,meta,docs,'ERP360-prevision-comercial')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=authorize(c,r,co);audit(c,u,co,'crm.forecast.export',meta['huella_informe'])
    return response

def export_saved(co:int,i:int,r:Request,format:str):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');authorize(c,r,co)
        row=one(c,'SELECT * FROM crm_forecast_snapshots WHERE company_id=? AND id=?',(co,i))
        d=unpack(row);comp=compare(c,co,d);d.pop('cohort')
        meta=metadata(one(c,'SELECT name FROM companies WHERE id=?',(co,))['name'],d)
        meta.update(informe='Previsión comercial histórica',nombre=row['label'],motivo=row['reason'],
          guardada=row['created'],huella_original=row['report_hash'],fecha_comparacion=comp['as_at'],alcance_comparacion=comp['note'],
          huella_comparacion=digest(canonical(comp)))
        docs=sheets(d)+[sheet('Comparación histórica',['Mes','Previsión original (EUR)','Ganadas de cohorte (EUR)','Desviación (EUR)','Periodo'],
          [[v['month'],v['forecast_cents'],v['actual_cents'],v['deviation_cents'],'Cerrado' if v['closed_period'] else 'Provisional'] for v in comp['monthly']])]
    response=render(format,meta,docs,f'ERP360-prevision-historica-{i}')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=authorize(c,r,co);audit(c,u,co,'crm.forecast.snapshot.export',f"{i}/{meta['huella_comparacion']}")
    return response

def budgets(co:int,r:Request,offset:int=0):
    if not 0<=offset<=10000:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');authorize(c,r,co);budget_access(c,r,co)
        sql=""" FROM management_budgets b JOIN management_budget_revisions v ON v.company_id=b.company_id AND v.budget_id=b.id
          AND v.revision=(SELECT MAX(x.revision) FROM management_budget_revisions x
          WHERE x.company_id=b.company_id AND x.budget_id=b.id AND x.state='approved') WHERE b.company_id=?"""
        return {'items':rows(c,'SELECT b.id,b.code,b.name,b.year_id,v.revision'+sql+' ORDER BY b.year_id DESC,b.code LIMIT 100 OFFSET ?',(co,offset)),
          'count':c.execute('SELECT COUNT(*)'+sql,(co,)).fetchone()[0],'offset':offset,'page_size':100}

def build_budget_compare(c,co,i,start=None,months=12,down_bp=1500,up_bp=1500,revision=None,threshold_bp=1000):
        if not 0<=threshold_bp<=10000:raise HTTPException(422,'Umbral entre 0 y 100 %')
        f=build(c,co,start,months,down_bp,up_bp)
        b=payload(c,co,i,revision,None,None,None,None,1000)
        if b['state']!='approved':raise HTTPException(422,'Selecciona una revisión presupuestaria aprobada')
        pmap={}
        for p in b['periods']:
            m=p['start_date'][:7];y,mo=map(int,m.split('-'))
            if p['start_date']==m+'-01' and p['end_date']==m+'-'+str(calendar.monthrange(y,mo)[1]).zfill(2):
                pmap[m]=p['ordinal']
        values={}
        for v in b['rows']:
            if not v['account_code'].startswith('70'):continue
            t=values.setdefault(v['ordinal'],{'planned':0,'posted':0,'lines':0})
            t['planned']+=v['planned_cents'];t['posted']+=v['actual_cents'];t['lines']+=int(v['budgeted'])
        records=[];current_month=date.today().isoformat()[:7]
        for m in f['monthly']:
            o=pmap.get(m['month']);v=values.get(o,{'planned':0,'posted':0,'lines':0})
            planned=v['planned'] if o is not None and v['lines'] else None
            closed=m['month']<current_month
            forecast=m['base_projection_cents'];posted=v['posted'] if o is not None else None
            alerts=[]
            if o is None:alerts.append('period_unavailable')
            elif planned is None:alerts.append('budget_missing')
            elif planned>0:
                if not closed and shortfall(forecast,planned,threshold_bp):alerts.append('forecast_shortfall')
                if closed and shortfall(posted,planned,threshold_bp):alerts.append('posted_shortfall')
            elif planned==0 and (forecast!=0 or posted!=0):alerts.append('zero_budget_activity')
            records.append({'alerts':alerts,'forecast_execution_bp':execution(forecast,planned),'posted_execution_bp':execution(posted,planned),'month':m['month'],'goal_cents':m['target_cents'] if m['goal_count'] else None,
              'forecast_cents':m['base_projection_cents'],'won_cents':m['won_cents'],'budget_cents':planned,
              'posted_sales_cents':v['posted'] if o is not None else None,
              'forecast_gap_cents':m['base_projection_cents']-planned if planned is not None else None,
              'posted_gap_cents':v['posted']-planned if planned is not None else None,
              'closed_month':closed})
        return {'budget_id':i,'code':b['code'],'revision':b['revision'],'digest':b['digest'],'as_of':b['as_of'],
          'start':f['start'],'months':f['months'],'down_bp':f['down_bp'],'up_bp':f['up_bp'],'threshold_bp':threshold_bp,
          'alert_count':sum(len(v['alerts']) for v in records),'monthly':records,'note':'Comparación global de empresa. Presupuesto aprobado y diario contabilizado de cuentas 70 (ventas y prestaciones), al corte de asiento indicado, incluso asientos de fecha futura. Solo períodos contables de mes natural completo. Sin partida presupuestaria o período compatible, importe no disponible. Cierres CRM estimados no equivalen a ingresos contabilizados; no se suman entre sí. No incluye cobros ni verifica correspondencia individual de facturas. Alertas de previsión solo en meses actuales o futuros; alertas contables solo en meses naturales terminados (no implica cierre contable). Umbral sobre presupuesto positivo, sin prorrateo. Cero y ausencia de presupuesto se distinguen.'}

def shortfall(actual,planned,threshold_bp):
    return actual<planned and (planned-actual)*10000>=planned*threshold_bp

def execution(actual,planned):
    if actual is None or planned is None or planned<=0:return None
    return (1 if actual>=0 else -1)*((abs(actual)*10000+planned//2)//planned)

def budget_compare(co:int,i:int,r:Request,start:str|None=None,months:int=12,down_bp:int=1500,up_bp:int=1500,revision:int|None=None,threshold_bp:int=1000):
    with db() as c:
        c.execute('BEGIN');authorize(c,r,co);budget_access(c,r,co)
        return build_budget_compare(c,co,i,start,months,down_bp,up_bp,revision,threshold_bp)

ALERT_LABELS={'period_unavailable':'Período no compatible','budget_missing':'Sin presupuesto de ventas',
    'forecast_shortfall':'Previsión inferior al presupuesto','posted_shortfall':'Ventas contabilizadas inferiores al presupuesto',
    'zero_budget_activity':'Actividad con presupuesto cero'}

def budget_sheets(d):
    def pct(bp):return None if bp is None else bp/100
    return [sheet('Contraste mensual',['Mes','Objetivo CRM (EUR)','Previsión CRM (EUR)','Ganadas CRM (EUR)',
        'Presupuesto (EUR)','Ventas contabilizadas (EUR)','Desviación prevista (EUR)','Desviación contable (EUR)',
        'Ejecución prevista (%)','Ejecución contable (%)','Mes terminado'],
        [[v['month'],v['goal_cents'],v['forecast_cents'],v['won_cents'],v['budget_cents'],v['posted_sales_cents'],
          v['forecast_gap_cents'],v['posted_gap_cents'],pct(v['forecast_execution_bp']),pct(v['posted_execution_bp']),
          'Sí' if v['closed_month'] else 'No'] for v in d['monthly']]),
        sheet('Alertas',['Mes','Alerta'],[[v['month'],ALERT_LABELS[a]] for v in d['monthly'] for a in v['alerts']])]

def budget_export(co:int,i:int,r:Request,format:str,start:str|None=None,months:int=12,down_bp:int=1500,up_bp:int=1500,revision:int|None=None,threshold_bp:int=1000):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');authorize(c,r,co);budget_access(c,r,co)
        d=build_budget_compare(c,co,i,start,months,down_bp,up_bp,revision,threshold_bp)
        meta={'informe':'Contraste económico-comercial','empresa':one(c,'SELECT name FROM companies WHERE id=?',(co,))['name'],
          'ejercicio':d['start']+' / '+str(d['months'])+' meses','presupuesto':d['code'],'revisión':d['revision'],
          'huella_presupuesto':d['digest'],'corte_contable':d['as_of'],'umbral_alerta_pct':d['threshold_bp']/100,
          'reducción_pesimista_pp':d['down_bp']/100,'incremento_optimista_pp':d['up_bp']/100,
          'alcance':d['note'],'huella_informe':digest(canonical(d))}
        docs=budget_sheets(d)
    raw=xlsx(meta,docs) if format=='xlsx' else pdf(meta,docs,footer='ERP360 · Contraste interno · CRM no equivale a facturación')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=authorize(c,r,co);budget_access(c,r,co);audit(c,u,co,'crm.forecast.budget.export',meta['huella_informe'])
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
       headers={'Content-Disposition':f'attachment; filename="ERP360-contraste-presupuestario.{format}"','Cache-Control':'no-store'})
