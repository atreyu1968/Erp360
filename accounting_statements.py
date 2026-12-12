"""Internal financial statements, conservative mapping of supported PGC accounts."""
import csv,io
from fastapi import Request,HTTPException,Response
from accounting_trial_balance import calculate,money
from accounting_tax_books import safe_csv

# Mapping deliberately explicit. Unknown accounts are exposed, never hidden in a balancing plug.
BALANCE={
 'intangible':'200 201 202 203 204 205 206 209 280 290',
 'material':'210 211 212 213 214 215 216 217 218 219 231 233 239 281 291',
 'investment_property':'220 221 282 292',
 'long_investments':'250 252 260',
 'deferred_tax_asset':'474',
 'stock':'300 301 310 320 321 322 325 326 327 328 330 340 350 360 390 391 407',
 'receivables':'430 431 433 436 440 441 446 460 470 471 472 473 437 490',
 'short_investments':'540 542 543 565 566',
 'prepaid':'480',
 'cash':'570 571 572 573 574 576',
 'equity':'100 101 102 103 110 112 113 114 118 120 121 129 130 133',
 'long_provisions':'141 142 143',
 'long_debt':'170 171 173 174 180 185',
 'deferred_tax_liability':'479',
 'short_debt':'500 520 521 523 524 525 526 527 528',
 'payables':'400 401 403 410 411 406 438 465 475 476 477',
 'deferred_income':'485'}
PL={
 'turnover':'700 701 702 703 704 705 706 708 709',
 'inventory_change':'710 711 712',
 'capitalized_work':'730 731',
 'supplies':'600 601 602 606 607 608 609 610 611 612 693 793',
 'other_operating_income':'740 752 753 754 755 759',
 'personnel':'640 641 642 649',
 'other_operating_expenses':'620 621 622 623 624 625 626 627 628 629 631 650 659 694 794',
 'depreciation':'680 681 682',
 'capital_grants':'746',
 'asset_results':'670 671 672 770 771 772',
 'other_results':'678 778',
 'financial_income':'760 762 769',
 'financial_expense':'662 665 669',
 'income_tax':'630'}
ASSET_NONCURRENT=('intangible','material','investment_property','long_investments','deferred_tax_asset')
ASSET_CURRENT=('stock','receivables','short_investments','prepaid','cash')
LIABILITY_NONCURRENT=('long_provisions','long_debt','deferred_tax_liability')
LIABILITY_CURRENT=('short_debt','payables','deferred_income')
ASSETS=ASSET_NONCURRENT+ASSET_CURRENT
CONTRA_ASSET={'280','281','282','290','291','292','390','391','490','437'}
OPERATING=tuple(k for k in PL if k not in ('financial_income','financial_expense','income_tax'))
BMAP={code:k for k,cs in BALANCE.items() for code in cs.split()}
PMAP={code:k for k,cs in PL.items() for code in cs.split()}

def register_financial_statements(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit')})
    previous=g['migrate']
    def migrate(c):
        previous(c);c.execute('PRAGMA user_version=45')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/accounting/statements',report,methods=['GET'])
    app.add_api_route('/api/c/{co}/accounting/statements/export',export,methods=['GET'])

def access(c,r,co):
    permit(c,auth(c,r),co,'contabilidad')

def build(d):
    b=dict.fromkeys(BALANCE,0);p=dict.fromkeys(PL,0);details=[];unclassified=[];warnings=[]
    for a in d['rows']:
        net=a['closing_debtor']-a['closing_creditor'];code=a['code'][:3]
        if not net:continue
        k=BMAP.get(code)
        if k:
            # Bank overdraft, debit supplier or credit customer balances need a review of presentation.
            if code in ('572','573','574') and net<0:
                k='short_debt';warnings.append({'code':a['code'],'reason':'Saldo bancario acreedor reclasificado provisionalmente'})
            elif k in ASSETS and net<0 and code not in CONTRA_ASSET:
                warnings.append({'code':a['code'],'reason':'Saldo acreedor en activo: revisar naturaleza y reclasificación'})
            elif k in LIABILITY_NONCURRENT+LIABILITY_CURRENT and net>0 and code!='406':
                warnings.append({'code':a['code'],'reason':'Saldo deudor en pasivo: revisar naturaleza y reclasificación'})
            amount=net if k in ASSETS else -net;b[k]+=amount;section='balance'
        elif code in PMAP:
            k=PMAP[code];amount=-net;p[k]+=amount;section='profit_loss'
        else:
            unclassified.append({'code':a['code'],'name':a['name'],'net_debit':net,'account_id':a['account_id']});continue
        details.append({'code':a['code'],'name':a['name'],'account_id':a['account_id'],'section':section,'category':k,'amount':amount})
    if any(x['code'].startswith('129') for x in details) and any(p.values()):
        warnings.append({'code':'129','reason':'Coexiste resultado contabilizado y cuentas de gestión con saldo: revisar cierre'})
    op=sum(p[k] for k in OPERATING);fin=p['financial_income']+p['financial_expense'];before=op+fin;result=before+p['income_tax']
    anc=sum(b[k] for k in ASSET_NONCURRENT);ac=sum(b[k] for k in ASSET_CURRENT);pn=b['equity']+result
    pnc=sum(b[k] for k in LIABILITY_NONCURRENT);pc=sum(b[k] for k in LIABILITY_CURRENT);asset=anc+ac;liability=pnc+pc
    difference=asset-pn-liability
    complete=d['balanced'] and not unclassified and not warnings and difference==0
    def ratio(n,den):return round(n/den,6) if den>0 else None
    ratios={'working_capital':ac-pc,'liquidity':ratio(ac,pc),'solvency':ratio(asset,liability),'debt_ratio':ratio(liability,asset),
      'roa_period_end':ratio(result,asset),'roe_period_end':ratio(result,pn),'net_margin':ratio(result,p['turnover'])} if complete else None
    return {'year_id':d['year_id'],'start':d['start'],'end':d['end'],'as_of':d['as_of'],'latest_number':d['latest_number'],
      'balance':{'categories':b,'noncurrent_assets':anc,'current_assets':ac,'assets':asset,'equity_excluding_unclosed_result':b['equity'],
        'unclosed_result':result,'equity':pn,'noncurrent_liabilities':pnc,'current_liabilities':pc,'liabilities':liability,
        'equity_and_liabilities':pn+liability,'difference':difference},
      'profit_loss':{'categories':p,'operating_result':op,'financial_result':fin,'before_tax':before,'result':result},
      'details':details,'unclassified':unclassified,'review_warnings':warnings,'trial_balanced':d['balanced'],'complete_mapping':complete,
      'ratios':ratios,'statutory_ready':False,'currency':'EUR',
      'warnings':['Estados internos acumulados desde el inicio del ejercicio. Los saldos de apertura, si existen, están registrados en el diario.','La clasificación usa cuentas seleccionadas del PGC y no sustituye la revisión de vencimientos, deterioros, impuestos, ajustes y cierre.','ROA y ROE usan resultado acumulado y saldos finales, sin anualización ni promedio.']}

def at_date(c,co,year_id,end,as_of):
    from accounting_year_end import get_saved
    from accounting_periods import get_year
    y=get_year(c,co,year_id);saved=get_saved(c,co,year_id)
    if saved and (end is None or end==y['end_date']) and as_of is None:
        return {**saved['proposal']['financial'],'archived_preclose':True}
    return {**build(calculate(c,co,year_id,None,end,None,as_of,'exact',False)),'archived_preclose':False}

def calculate_report(c,co,year_id,end,as_of,compare_year_id,compare_end,compare_as_of):
    d=at_date(c,co,year_id,end,as_of)
    if compare_year_id is None:
        if compare_end is not None or compare_as_of is not None:raise HTTPException(422,'Indica ejercicio comparativo')
        d['comparison']=None
    else:d['comparison']=at_date(c,co,compare_year_id,compare_end,compare_as_of)
    return d

def report(co:int,r:Request,year_id:int,end:str|None=None,as_of:int|None=None,compare_year_id:int|None=None,compare_end:str|None=None,compare_as_of:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return calculate_report(c,co,year_id,end,as_of,compare_year_id,compare_end,compare_as_of)

def export(co:int,r:Request,year_id:int,end:str|None=None,as_of:int|None=None,compare_year_id:int|None=None,compare_end:str|None=None,compare_as_of:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=calculate_report(c,co,year_id,end,as_of,compare_year_id,compare_end,compare_as_of)
    out=io.StringIO();w=csv.writer(out,delimiter=';');w.writerow(['ERP360 ESTADOS FINANCIEROS INTERNOS NO OFICIALES'])
    for title,v in [('Actual',d),('Comparativo',d['comparison'])]:
        if v is None:continue
        w.writerow([title,v['year_id'],v['start'],v['end'],'Corte',v['as_of'],'Clasificación completa',str(v['complete_mapping'])])
        for section in ('balance','profit_loss'):
            w.writerow([section,'Partida','EUR'])
            for k,n in v[section]['categories'].items():w.writerow([section,k,money(n)])
            for k,n in v[section].items():
                if k!='categories':w.writerow([section,k,money(n)])
        w.writerow(['Cuenta','Denominación','Sección','Partida','EUR'])
        for a in v['details']:w.writerow([safe_csv(a['code']),safe_csv(a['name']),a['section'],a['category'],money(a['amount'])])
        for a in v['unclassified']:w.writerow([safe_csv(a['code']),safe_csv(a['name']),'SIN CLASIFICAR','Saldo deudor neto',money(a['net_debit'])])
        for a in v['review_warnings']:w.writerow([safe_csv(a['code']),a['reason']])
    return Response('\ufeff'+out.getvalue(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="ERP360-estados-internos.csv"','Cache-Control':'private, no-store'})
