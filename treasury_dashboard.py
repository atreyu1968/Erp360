"""Read-only management dashboard, operational metrics and on-demand alerts."""
from datetime import timedelta,date
from fastapi import Request,HTTPException,Response
from accounting_periods import parse_date,get_year
from treasury_forecast import calculate as forecast
from treasury_portfolio import record,unmatched
from treasury_receipts import saved as receipt
from treasury_payments import saved as payment
from treasury_statements import saved as statement
from accounting_statements import at_date
from treasury import access

def register_dashboard(g):
    globals().update({k:g[k] for k in ('app','db','permit','rows','one')})
    for method,path,fn in [('GET','treasury/dashboard',detail),('GET','treasury/dashboard/export',export)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def commercial(c,co,cutoff,soon):
    day=parse_date(cutoff);unknown=unmatched(c,co,cutoff)
    ids=rows(c,"""SELECT d.id FROM accounting_external_documents d JOIN accounting_document_postings p ON p.company_id=d.company_id AND p.document_id=d.id
      JOIN journal_entries j ON j.id=p.entry_id AND j.company_id=d.company_id WHERE d.company_id=? AND j.status='contabilizado' AND j.entry_date<=?
      ORDER BY d.id LIMIT 2001""",(co,cutoff))
    if len(ids)>2000:raise HTTPException(422,'Cartera global superior a 2000 documentos')
    totals={k:{'pending':0,'overdue':0,'due_soon':0,'undated':0,'unconfirmed_gross':0,'reserved':0,'invoices':0,
        'aging':{b:0 for b in ('sin_fecha','no_vencido','1_30','31_60','61_90','mas_90')}} for k in ('venta','compra')}
    groups={};due=[];review=[]
    for r in ids:
        x=record(c,co,r['id'],cutoff,unknown);side=x['direction'];t=totals[side]
        if x['state']=='revertido':continue
        if x['state']!='confirmado':
            t['unconfirmed_gross']+=x['amount']
            review.append({'document_id':x['id'],'direction':side,'contact':x['contact_name'],'amount':x['amount'],'state':x['state']})
            continue
        if not x['pending']:continue
        t['invoices']+=1
        g=groups.setdefault((side,x['contact_id']),{'direction':side,'contact_id':x['contact_id'],'contact':x['contact_name'],'pending':0,'overdue':0,'invoices':0})
        g['invoices']+=1
        for p in x['installments']:
            n=p['pending'] or 0
            if not n:continue
            t['pending']+=n;g['pending']+=n;t['aging'][p['bucket']]+=n
            if p.get('reserved'):t['reserved']+=n
            if not p['due_date']:t['undated']+=n;continue
            delta=(parse_date(p['due_date'])-day).days
            if delta<0:t['overdue']+=n;g['overdue']+=n
            elif delta<=soon:t['due_soon']+=n
            if delta<=soon:due.append({'document_id':x['id'],'ordinal':p['ordinal'],'direction':side,'contact':x['contact_name'],
              'document':x['series']+' '+x['number'],'due_date':p['due_date'],'days_until':delta,'amount':n,'reserved':p.get('reserved',False)})
    concentration={}
    for side,t in totals.items():
        t['overdue_pct']=round(t['overdue']*100/t['pending'],2) if t['pending'] else None
        a=sorted((g for g in groups.values() if g['direction']==side),key=lambda g:(-g['pending'],g['contact_id']))
        for g in a:g['share_pct']=round(g['pending']*100/t['pending'],2)
        concentration[side]={'top_one_pct':a[0]['share_pct'] if a else None,'top_five_pct':round(sum(g['pending'] for g in a[:5])*100/t['pending'],2) if a else None,'third_parties':a}
    return {'totals':totals,'concentration':concentration,'due':sorted(due,key=lambda x:(x['due_date'],x['document_id'],x['ordinal'])),'review':review}

def settlement_metrics(c,co,start,end):
    result={}
    for side,table,kind,load in [('venta','treasury_receipts','cobro',receipt),('compra','treasury_payments','pago',payment)]:
        ids=rows(c,f"""SELECT r.id FROM {table} r WHERE r.company_id=? AND r.kind=? AND r.event_date BETWEEN ? AND ?
          AND NOT EXISTS(SELECT 1 FROM {table} z WHERE z.company_id=r.company_id AND z.original_id=r.id AND z.event_date<=?)
          ORDER BY r.id LIMIT 5001""",(co,kind,start,end,end))
        if len(ids)>5000:raise HTTPException(422,'Más de 5000 liquidaciones en periodo')
        amount=weighted=0;count=0
        for r in ids:
            x=load(c,co,r['id'])
            for a in x['data']['allocations']:
                p=one(c,"""SELECT d.issued FROM treasury_portfolio p JOIN accounting_external_documents d ON d.id=p.document_id AND d.company_id=p.company_id
                  WHERE p.company_id=? AND p.id=?""",(co,a['portfolio_id']))
                days=(parse_date(x['event_date'])-parse_date(p['issued'])).days
                if days<0:raise HTTPException(409,'Liquidación anterior a expedición')
                amount+=a['amount'];weighted+=a['amount']*days;count+=1
        result[side]={'settled_amount':amount,'operations':len(ids),'allocations':count,'weighted_days':round(weighted/amount,2) if amount else None}
    return result

def banks(c,co,cutoff,stale_days):
    day=parse_date(cutoff);out=[]
    for t in rows(c,"SELECT id,code,name,account_id,active FROM treasury_accounts WHERE company_id=? AND kind='banco' ORDER BY code",(co,)):
        r=c.execute("""SELECT id,start_date,end_date,closing FROM treasury_bank_statements WHERE company_id=? AND treasury_id=? AND end_date<=?
          ORDER BY end_date DESC,id DESC LIMIT 1""",(co,t['id'],cutoff)).fetchone()
        if not r:
            out.append({**t,'statement_id':None,'end':None,'stale':bool(t['active']),'pending_count':None,'pending_net':None,'movement_difference':None});continue
        p=statement(c,co,r['id'])['data']
        b=c.execute("""SELECT COUNT(*) n,COALESCE(SUM(m.amount),0) net FROM treasury_bank_movements m WHERE m.statement_id=? AND NOT EXISTS(
          SELECT 1 FROM treasury_reconciliation_bank a WHERE a.movement_id=m.id AND NOT EXISTS(
          SELECT 1 FROM treasury_reconciliation_cancellations z WHERE z.reconciliation_id=a.reconciliation_id))""",(r['id'],)).fetchone()
        l=c.execute("""SELECT COALESCE(SUM(l.debit-l.credit),0) FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id
          WHERE j.company_id=? AND l.account_id=? AND j.status='contabilizado' AND j.entry_date BETWEEN ? AND ?
          AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries e WHERE e.entry_id=j.id)""",(co,t['account_id'],p['start_date'],p['end_date'])).fetchone()[0]
        age=(day-parse_date(p['end_date'])).days
        out.append({**t,'statement_id':r['id'],'end':p['end_date'],'age_days':age,'stale':bool(t['active'] and age>stale_days),
          'statement_closing':p['closing'],'pending_count':b['n'],'pending_net':b['net'],'movement_difference':p['closing']-p['opening']-l})
    return out

def calculate(c,co,u,year_id,cutoff,soon=7,minimum=0,concentration_pct=40,stale_days=30):
    day=parse_date(cutoff);cutoff=day.isoformat()
    if day>date.today() or not 1<=soon<=90 or not 0<=minimum<=10**14 or not 1<=concentration_pct<=100 or not 1<=stale_days<=366:raise HTTPException(422,'Parámetros de alerta inválidos')
    y=get_year(c,co,year_id)
    if not y['start_date']<=cutoff<=y['end_date']:raise HTTPException(422,'Corte fuera del ejercicio')
    f=forecast(c,co,year_id,cutoff,30,'base',minimum)
    p=commercial(c,co,cutoff,soon)
    metrics=settlement_metrics(c,co,y['start_date'],cutoff)
    b=banks(c,co,cutoff,stale_days)
    alerts=[]
    def alert(code,level,message,amount=None,count=None):
        alerts.append({'code':code,'level':level,'message':message,'amount':amount,'count':count})
    if f['maximum_gap']:alert('liquidity_gap','critica','Previsión de 30 días por debajo del umbral',f['maximum_gap'])
    if f['unmapped_net'] or any(a['treasury_id'] is None for a in f['accounts']):alert('unmapped','revision','Subcuentas de tesorería sin ficha; neto excluido',f['unmapped_net'])
    if f['excluded']['past_manual']:alert('manual_overdue','revision','Estimaciones manuales vencidas por revisar',count=f['excluded']['past_manual'])
    for side,t in p['totals'].items():
        name='cobros' if side=='venta' else 'pagos'
        if t['overdue']:alert(side+'_overdue','alta',name.capitalize()+' vencidos confirmados',t['overdue'])
        if t['due_soon']:alert(side+'_soon','aviso',name.capitalize()+' con vencimiento próximo (incluido hoy)',t['due_soon'])
        if t['undated']:alert(side+'_undated','revision',name.capitalize()+' sin fecha confirmada',t['undated'])
        if t['unconfirmed_gross']:alert(side+'_unconfirmed','revision','Importes brutos de facturas de '+name+' sin confirmar',t['unconfirmed_gross'])
        top=p['concentration'][side]['top_one_pct']
        if top is not None and top>=concentration_pct:alert(side+'_concentration','alta','Concentración de '+name+' en un tercero: '+str(top)+' %')
    for t in b:
        if t['stale']:alert('bank_stale','revision',t['code']+': extracto ausente o desactualizado')
        if t['pending_count']:alert('bank_pending','revision',t['code']+': movimientos bancarios sin conciliar',t['pending_net'],t['pending_count'])
        if t['movement_difference']:alert('bank_difference','revision',t['code']+': diferencia de movimientos en último extracto',t['movement_difference'])
    # Accounting figures require their own permission. Treasury users get no additional accounting data.
    try:permit(c,u,co,'contabilidad');allowed=True
    except HTTPException as e:
        if e.status_code!=403:raise
        allowed=False
    financial=None
    if allowed:
        s=at_date(c,co,year_id,cutoff,None)
        financial={'balance':s['balance'],'ratios':s['ratios'],'complete_mapping':s['complete_mapping'],'trial_balanced':s['trial_balanced'],
          'review_warnings':s['review_warnings'],'archived_preclose':s['archived_preclose']}
        if s['ratios'] is None:alert('financial_review','revision','Ratios no disponibles: revisar clasificación y controles contables')
    return {'year_id':year_id,'start':y['start_date'],'cutoff':cutoff,'currency':'EUR','thresholds':{'soon':soon,'minimum':minimum,'concentration_pct':concentration_pct,'stale_days':stale_days},
      'liquidity':{k:f[k] for k in ('opening','closing','lowest_balance','maximum_gap','first_gap_date','unmapped_net','daily','excluded')},
      'portfolio':p,'settlement_metrics':metrics,'banks':b,'financial':financial,'alerts':alerts,
      'warnings':['Indicadores internos de gestión, no ratios oficiales de morosidad ni certificación de solvencia.',
       'Días medios ponderados por importe de liquidaciones ERP360 no rectificadas al corte, desde expedición hasta cobro/pago; no incluyen facturas pendientes ni pagos anteriores al ERP.',
       'Cartera, reservas, condiciones y conciliaciones vigentes al consultar; no reconstruyen el estado histórico de sus revisiones.',
       'Previsión base a 30 días, saldo contable vinculado; las diferencias de movimientos bancarios no certifican diferencias de saldo.',
       'Alertas calculadas al abrir o actualizar; no se envían automáticamente. Los umbrales son hipótesis configurables por consulta.']}

def detail(co:int,r:Request,year_id:int,cutoff:str,soon:int=7,minimum:int=0,concentration_pct:int=40,stale_days:int=30):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);return calculate(c,co,u,year_id,cutoff,soon,minimum,concentration_pct,stale_days)

def export(co:int,r:Request,year_id:int,cutoff:str,soon:int=7,minimum:int=0,concentration_pct:int=40,stale_days:int=30,format:str='xlsx'):
    from accounting_reports import sheet,xlsx,pdf
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);d=calculate(c,co,u,year_id,cutoff,soon,minimum,concentration_pct,stale_days)
        t=one(c,'SELECT name,tax_id FROM companies WHERE id=?',(co,))
    meta={'informe':'Dirección financiera · informe interno','empresa':t['name'],'NIF':t['tax_id'],'ejercicio':str(year_id),'fecha':cutoff,
      'umbral EUR':str(minimum/100),'vencimientos días':soon,'concentración %':concentration_pct,'extractos días':stale_days}
    p=d['portfolio'];labels={'pending':'Pendiente confirmado','overdue':'Vencido confirmado','due_soon':'Vencimiento próximo','undated':'Sin fecha','unconfirmed_gross':'Bruto sin confirmar','reserved':'Reservado en remesas'};sheets=[sheet('Cartera',['Indicador','Cobros (EUR)','Pagos (EUR)'],[[labels[k],p['totals']['venta'][k],p['totals']['compra'][k]] for k in ('pending','overdue','due_soon','undated','unconfirmed_gross','reserved')]),
      sheet('Antigüedad',['Tramo','Cobros (EUR)','Pagos (EUR)'],[[{'sin_fecha':'Sin fecha','no_vencido':'No vencido','1_30':'1–30 días','31_60':'31–60 días','61_90':'61–90 días','mas_90':'Más de 90 días'}[k],p['totals']['venta']['aging'][k],p['totals']['compra']['aging'][k]] for k in p['totals']['venta']['aging']]),
      sheet('Terceros',['Dirección','Tercero','Pendiente (EUR)','Vencido (EUR)','Cuota %'],[[v['direction'],v['contact'],v['pending'],v['overdue'],str(v['share_pct'])] for k in ('venta','compra') for v in p['concentration'][k]['third_parties']]),
      sheet('Vencimientos',['Dirección','Factura','Tercero','Fecha','Importe'],[[v[k] for k in ('direction','document','contact','due_date','amount')] for v in p['due']]),
      sheet('Liquidaciones',['Dirección','Importe','Operaciones (n)','Días ponderados'],[[k,v['settled_amount'],str(v['operations']),str(v['weighted_days']) if v['weighted_days'] is not None else 'Sin datos'] for k,v in d['settlement_metrics'].items()]),
      sheet('Liquidez',['Fecha','Cobros (EUR)','Pagos (EUR)','Saldo','Déficit (EUR)'],[[v[k] for k in ('date','receipts','payments','balance','gap')] for v in d['liquidity']['daily']]),
      sheet('Bancos',['Cuenta','Último extracto','Pendientes (n)','Neto pendiente (EUR)','Diferencia movimientos (EUR)'],[[v['code'],v['end'] or '',str(v['pending_count']) if v['pending_count'] is not None else '',v['pending_net'],v['movement_difference']] for v in d['banks']]),
      sheet('Alertas',['Nivel','Mensaje','Importe','Número'],[[v['level'],v['message'],v['amount'],str(v['count']) if v['count'] is not None else ''] for v in d['alerts']]),
      sheet('Advertencias',['Advertencia'],[[w] for w in d['warnings']])]
    if d['financial'] and d['financial']['ratios'] is not None:
        sheets.append(sheet('Ratios',['Indicador','Valor'],[[k,str(v/100)+' EUR' if k=='working_capital' else str(v) if v is not None else 'Sin datos'] for k,v in d['financial']['ratios'].items()]))
    body=xlsx(meta,sheets) if format=='xlsx' else pdf(meta,sheets)
    return Response(body,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',headers={'Content-Disposition':f'attachment; filename="ERP360-direccion-financiera.{format}"','Cache-Control':'private, no-store'})
