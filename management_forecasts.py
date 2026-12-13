"""Scenario-based full-period forecasts; no accounting or cash movements."""
from fastapi import Request,HTTPException,Response
from management_budgets import access,canonical,hash_of
from management_variances import payload,ratio
from treasury_forecast import calculate as cash_forecast
from accounting_reports import sheet,xlsx,pdf

SCENARIOS=('conservador','base','favorable')
DEFAULTS={'conservador':(8500,11000),'base':(10000,10000),'favorable':(11000,9500)}
CASH={'conservador':'pesimista','base':'base','favorable':'optimista'}

def register_forecasts(g):
    globals().update({k:g[k] for k in ('app','db','permit','one','audit')})
    root='/api/c/{co}/management/budgets/{i}/forecast'
    app.add_api_route(root,detail,methods=['GET'])
    app.add_api_route(root+'/export',export,methods=['GET'])

def factor(value,bp):
    if type(value) is not int or type(bp) is not int or not 0<=bp<=30000:raise HTTPException(422,'Factor fuera de rango (0–300 %)')
    return (1 if value>=0 else -1)*((abs(value)*bp+5000)//10000)

def compute(c,co,i,revision,as_of,completed,center_id,con_income,con_expense,base_income,base_expense,fav_income,fav_expense):
    d=payload(c,co,i,revision,as_of,None,None,center_id,1000)
    ps=d['periods'];valid={v['ordinal'] for v in ps}
    if completed!=0 and completed not in valid:raise HTTPException(422,'Último período real inválido')
    assumptions=dict(zip(SCENARIOS,[(con_income,con_expense),(base_income,base_expense),(fav_income,fav_expense)]))
    for a,b in assumptions.values():factor(0,a);factor(0,b)
    out={}
    for name,(fi,fe) in assumptions.items():
        periods=[];cum=0
        totals={k:0 for k in ('actual_income_cents','actual_expense_cents','remaining_income_cents','remaining_expense_cents','projected_income_cents','projected_expense_cents','budget_income_cents','budget_expense_cents','future_posted_income_cents','future_posted_expense_cents')}
        for p in ps:
            t=p['totals'];real=p['ordinal']<=completed
            bi,be=t['planned_income_cents'],t['planned_expense_cents']
            ai,ae=t['actual_income_cents'],t['actual_expense_cents']
            # Forecast is a complete period replacement, never added to posted future actuals.
            ri,re=(0,0) if real else (factor(bi,fi),factor(be,fe))
            v={'actual_income_cents':ai if real else 0,'actual_expense_cents':ae if real else 0,
                'remaining_income_cents':ri,'remaining_expense_cents':re,'projected_income_cents':ai if real else ri,
                'projected_expense_cents':ae if real else re,'budget_income_cents':bi,'budget_expense_cents':be,
                'future_posted_income_cents':0 if real else ai,'future_posted_expense_cents':0 if real else ae}
            for k in totals:totals[k]+=v[k]
            margin=v['projected_income_cents']-v['projected_expense_cents'];cum+=margin
            periods.append({'ordinal':p['ordinal'],'start_date':p['start_date'],'end_date':p['end_date'],'source':'actual' if real else 'hypothesis',
                **v,'projected_margin_cents':margin,'cumulative_margin_cents':cum})
        for prefix in ('actual','remaining','projected','budget'):
            totals[prefix+'_margin_cents']=totals[prefix+'_income_cents']-totals[prefix+'_expense_cents']
        totals['variance_cents']=totals['projected_margin_cents']-totals['budget_margin_cents']
        totals['projected_margin_bp']=ratio(totals['projected_margin_cents'],totals['projected_income_cents'])
        out[name]={'income_bp':fi,'expense_bp':fe,'periods':periods,'totals':totals}
    planned={v['ordinal'] for v in d['rows'] if v['budgeted']}
    missing=[p['ordinal'] for p in ps if p['ordinal']>completed and p['ordinal'] not in planned]
    return {'budget_id':i,'code':d['code'],'revision':d['revision'],'state':d['state'],'digest':d['digest'],'year_id':d['year_id'],
        'year_label':d['year_label'],'completed':completed,'period_options':d['period_options'],'center_id':center_id,'center_options':d['center_options'],
        'as_of':d['as_of'],'latest_number':d['latest_number'],'scenarios':out,'missing_future_periods':missing,'currency':'EUR',
        'note':'Simulación, no predicción estadística. Los períodos hasta el indicado usan diario contabilizado; los posteriores usan presupuesto ajustado completo, sin sumar sus asientos ya registrados (se muestran aparte). Los períodos futuros sin plan se valoran a cero y se señalan. No presupone cierre de períodos ni equivale a liquidez.'}

def liquidity(c,co,year,cutoff,horizon,minimum):
    return {'cutoff':cutoff,'horizon':horizon,'minimum':minimum,
        'scenarios':{k:cash_forecast(c,co,year,cutoff,horizon,v,minimum) for k,v in CASH.items()},
        'note':'Escenarios de tesorería independientes, con hipótesis fijas del módulo de tesorería. No transforman el presupuesto económico en flujos de caja. Excluyen saldos sin confirmar y otros conceptos indicados por Tesorería.'}

def report(c,r,co,i,revision,as_of,completed,center_id,con_income,con_expense,base_income,base_expense,fav_income,fav_expense,cash_cutoff,cash_horizon,cash_minimum):
    u=access(c,r,co)
    if cash_cutoff is not None:permit(c,u,co,'tesoreria')
    d=compute(c,co,i,revision,as_of,completed,center_id,con_income,con_expense,base_income,base_expense,fav_income,fav_expense)
    if cash_cutoff is not None:
        if center_id is not None:raise HTTPException(422,'La previsión de liquidez es global; selecciona todos los centros')
        d['liquidity']=liquidity(c,co,d['year_id'],cash_cutoff,cash_horizon,cash_minimum)
    else:d['liquidity']=None
    return d

def detail(co:int,i:int,r:Request,completed:int=0,revision:int|None=None,as_of:int|None=None,center_id:int|None=None,
           con_income:int=8500,con_expense:int=11000,base_income:int=10000,base_expense:int=10000,fav_income:int=11000,fav_expense:int=9500,
           cash_cutoff:str|None=None,cash_horizon:int=90,cash_minimum:int=0):
    with db() as c:
        c.execute('BEGIN')
        return report(c,r,co,i,revision,as_of,completed,center_id,con_income,con_expense,base_income,base_expense,fav_income,fav_expense,cash_cutoff,cash_horizon,cash_minimum)

def export(co:int,i:int,r:Request,format:str,completed:int=0,revision:int|None=None,as_of:int|None=None,center_id:int|None=None,
           con_income:int=8500,con_expense:int=11000,base_income:int=10000,base_expense:int=10000,fav_income:int=11000,fav_expense:int=9500,
           cash_cutoff:str|None=None,cash_horizon:int=90,cash_minimum:int=0):
    if format not in ('xlsx','pdf'):raise HTTPException(422,'Formato inválido')
    with db() as c:
        c.execute('BEGIN');d=report(c,r,co,i,revision,as_of,completed,center_id,con_income,con_expense,base_income,base_expense,fav_income,fav_expense,cash_cutoff,cash_horizon,cash_minimum)
        company=one(c,'SELECT name FROM companies WHERE id=?',(co,))
        meta={'informe':'Previsión económica por escenarios','empresa':company['name'],'ejercicio':d['year_label'],'escenario_presupuestario':d['code'],
          'revisión':d['revision'],'estado':d['state'],'último_período_real':completed,'corte_contable':d['as_of'],'centro':center_id if center_id is not None else 'Todos',
          'períodos_sin_plan':','.join(map(str,d['missing_future_periods'])),'huella_presupuesto':d['digest'],'huella_datos':hash_of(canonical(d)),'alcance':d['note']}
    heads=['Ingresos (EUR)','Gastos (EUR)','Resultado (EUR)','Desviación (EUR)','Ingresos futuros ya contabilizados (EUR)','Gastos futuros ya contabilizados (EUR)']
    keys=('projected_income_cents','projected_expense_cents','projected_margin_cents','variance_cents','future_posted_income_cents','future_posted_expense_cents')
    docs=[sheet('Escenarios',['Escenario','Factor ingresos (%)','Factor gastos (%)']+heads,
        [[k,v['income_bp']/100,v['expense_bp']/100]+[v['totals'][n] for n in keys] for k,v in d['scenarios'].items()])]
    for k,v in d['scenarios'].items():
        docs.append(sheet(k.capitalize(),['Período','Origen','Ingresos (EUR)','Gastos (EUR)','Resultado (EUR)','Acumulado (EUR)','Ingresos futuros contabilizados (EUR)','Gastos futuros contabilizados (EUR)'],
          [[p['ordinal'],p['source']]+[p[n] for n in ('projected_income_cents','projected_expense_cents','projected_margin_cents','cumulative_margin_cents','future_posted_income_cents','future_posted_expense_cents')] for p in v['periods']]))
    if d['liquidity']:
        l=d['liquidity'];meta['alcance_liquidez']=l['note'];meta['fecha_base_liquidez']=l['cutoff']
        docs.append(sheet('Liquidez',['Escenario','Inicial (EUR)','Final (EUR)','Mínimo (EUR)','Déficit máximo (EUR)','Primer déficit'],
          [[k,v['opening'],v['closing'],v['lowest_balance'],v['maximum_gap'],v['first_gap_date']] for k,v in l['scenarios'].items()]))
        docs.append(sheet('Exclusiones liquidez',['Escenario','Concepto','Importe (EUR)','Número'],
          [[k,n,None if n=='past_manual' else a,a if n=='past_manual' else None] for k,v in l['scenarios'].items() for n,a in v['excluded'].items()]))
        docs.append(sheet('Advertencias liquidez',['Escenario','Advertencia'],[[k,w] for k,v in l['scenarios'].items() for w in v['warnings']]))
    raw=xlsx(meta,docs) if format=='xlsx' else pdf(meta,docs,footer='ERP360 · Simulación interna · EUR')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co)
        if cash_cutoff is not None:permit(c,u,co,'tesoreria')
        audit(c,u,co,'management.forecast.export',meta['huella_datos'])
    return Response(raw,media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' if format=='xlsx' else 'application/pdf',
        headers={'Content-Disposition':f'attachment; filename="ERP360-prevision-{i}.{format}"','Cache-Control':'no-store'})
