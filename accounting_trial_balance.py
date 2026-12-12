"""Trial balance with exact-account amounts and non-duplicating aggregation."""
import csv,io
from fastapi import Request,HTTPException,Response
from accounting_ledger import scope,AMOUNTS
from accounting_chart import GROUPS
from accounting_tax_books import safe_csv

FIELDS=('opening_debit','opening_credit','debit','credit','opening_debtor','opening_creditor','closing_debtor','closing_creditor','movement_count')

def register_trial_balance(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute('PRAGMA user_version=44')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/accounting/trial-balance',report,methods=['GET'])
    app.add_api_route('/api/c/{co}/accounting/trial-balance/export',export,methods=['GET'])

def access(c,r,co):
    permit(c,auth(c,r),co,'contabilidad')

def split(x):
    v=dict(x);opening=v['opening_debit']-v['opening_credit'];closing=opening+v['debit']-v['credit']
    v.update(opening_debtor=max(opening,0),opening_creditor=max(-opening,0),closing_debtor=max(closing,0),closing_creditor=max(-closing,0))
    return v

def sum_fields(xs):
    return {k:sum(x[k] for x in xs) for k in FIELDS}

def calculate(c,co,year_id,start,end,center_id,as_of,level,include_zero):
    if level not in ('exact','main','group'):raise HTTPException(422,'Nivel de agrupación inválido')
    meta,where,args=scope(c,co,year_id,start,end,center_id,as_of)
    # Scope is constructed only from fixed SQL and bound parameters.
    # Independent check of journal lines, including any anomalous account linkage.
    checks=rows(c,f"""SELECT j.id,COUNT(l.id) n,COALESCE(SUM(l.debit),0) debit,COALESCE(SUM(l.credit),0) credit,
        SUM(CASE WHEN l.id IS NOT NULL AND (a.id IS NULL OR a.company_id<>j.company_id OR a.code<>l.account_code) THEN 1 ELSE 0 END) invalid_accounts
        FROM journal_entries j LEFT JOIN journal_lines l ON l.entry_id=j.id LEFT JOIN accounting_accounts a ON a.id=l.account_id
        WHERE {where} GROUP BY j.id HAVING COUNT(l.id)<2 OR COALESCE(SUM(l.debit),0)<>COALESCE(SUM(l.credit),0) OR SUM(CASE WHEN l.id IS NOT NULL AND (a.id IS NULL OR a.company_id<>j.company_id OR a.code<>l.account_code) THEN 1 ELSE 0 END)>0""",args)
    accounts=rows(c,f"""SELECT a.id,a.code,a.name,a.parent_id,a.active,{AMOUNTS}
        FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id
        JOIN accounting_accounts a ON a.id=l.account_id AND a.company_id=j.company_id
        WHERE {where} GROUP BY a.id ORDER BY a.code""",[meta['start']]*5+args)
    exact={x['id']:split(x) for x in accounts}
    catalog=rows(c,'SELECT id,code,name,parent_id,active FROM accounting_accounts WHERE company_id=? ORDER BY code',(co,))
    cat={x['id']:x for x in catalog}
    if include_zero:
        for a in catalog:exact.setdefault(a['id'],{**a,**dict.fromkeys(FIELDS,0)})
    groups={}
    for x in exact.values():
        if level=='group':
            code=x['code'][0];name=GROUPS.get(code,'Grupo '+code);account_id=None
        elif level=='main':
            parent=cat.get(x['parent_id']) if x['parent_id'] else x
            if parent is None:raise HTTPException(409,'Cuenta principal incoherente')
            code=parent['code'];name=parent['name'];account_id=parent['id']
        else:code=x['code'];name=x['name'];account_id=x['id']
        a=groups.setdefault(code,{'code':code,'name':name,'account_id':account_id,'account_count':0,**dict.fromkeys(FIELDS,0)})
        for k in FIELDS:a[k]+=x[k]
        a['account_count']+=1
    result=[groups[k] for k in sorted(groups)]
    totals=sum_fields(result)
    differences={'opening':totals['opening_debtor']-totals['opening_creditor'],'movements':totals['debit']-totals['credit'],'closing':totals['closing_debtor']-totals['closing_creditor']}
    return {**meta,'level':level,'include_zero':include_zero,'rows':result,'totals':totals,'differences':differences,'anomalies':checks,
            'balanced':not checks and not any(differences.values()),'currency':'EUR','source':'posted_journal','statutory_ready':False,
            'warnings':['Los saldos iniciales incluyen movimientos anteriores dentro del ejercicio; no existe arrastre automático de ejercicios previos.','Las agrupaciones suman saldos deudores y acreedores de cuentas exactas sin compensarlos entre sí.','Un balance cuadrado no acredita la corrección contable ni constituye cuentas anuales.']}

def combined(c,co,year_id,start,end,center_id,as_of,level,include_zero,compare_year_id,compare_start,compare_end,compare_as_of):
    d=calculate(c,co,year_id,start,end,center_id,as_of,level,include_zero)
    if compare_year_id is None:
        if any(x is not None for x in (compare_start,compare_end,compare_as_of)):raise HTTPException(422,'Indica el ejercicio comparativo')
        return {**d,'comparison':None}
    other=calculate(c,co,compare_year_id,compare_start,compare_end,center_id,compare_as_of,level,include_zero)
    left={a['code']:a for a in d['rows']};right={a['code']:a for a in other['rows']}
    empty=dict.fromkeys(FIELDS,0)
    d['comparison']={**other,'differences_by_code':[{'code':k,'name':(left.get(k) or right[k])['name'],
        'current':{f:left.get(k,empty)[f] for f in FIELDS},'previous':{f:right.get(k,empty)[f] for f in FIELDS},
        'delta':{f:left.get(k,empty)[f]-right.get(k,empty)[f] for f in FIELDS}} for k in sorted(left.keys()|right.keys())]}
    return d

def report(co:int,r:Request,year_id:int,start:str|None=None,end:str|None=None,center_id:int|None=None,as_of:int|None=None,
           level:str='exact',include_zero:bool=False,compare_year_id:int|None=None,compare_start:str|None=None,compare_end:str|None=None,compare_as_of:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return combined(c,co,year_id,start,end,center_id,as_of,level,include_zero,compare_year_id,compare_start,compare_end,compare_as_of)

def money(n):
    return ('-' if n<0 else '')+str(abs(n)//100)+','+str(abs(n)%100).zfill(2)

def export(co:int,r:Request,year_id:int,start:str|None=None,end:str|None=None,center_id:int|None=None,as_of:int|None=None,
           level:str='exact',include_zero:bool=False,compare_year_id:int|None=None,compare_start:str|None=None,compare_end:str|None=None,compare_as_of:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        d=combined(c,co,year_id,start,end,center_id,as_of,level,include_zero,compare_year_id,compare_start,compare_end,compare_as_of)
    b=io.StringIO();w=csv.writer(b,delimiter=';')
    fields=['opening_debtor','opening_creditor','debit','credit','closing_debtor','closing_creditor']
    headers=['Saldo inicial deudor','Saldo inicial acreedor','Debe','Haber','Saldo final deudor','Saldo final acreedor']
    w.writerow(['ERP360 BALANCE DE COMPROBACION INTERNO','No oficial'])
    for title,v in [('Actual',d),('Comparativo',d['comparison'])]:
        if v is None:continue
        w.writerow([title,v['year_id'],v['start'],v['end'],'Corte',v['as_of'],'Centro',v['center_id'] if v['center_id'] is not None else 'Todos','Cuadrado',str(v['balanced'])])
        w.writerow(['Cuenta','Denominacion',*headers])
        for a in v['rows']:w.writerow([safe_csv(a['code']),safe_csv(a['name']),*[money(a[k]) for k in fields]])
        w.writerow(['TOTAL','',*[money(v['totals'][k]) for k in fields]])
    return Response('\ufeff'+b.getvalue(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="ERP360-balance-comprobacion.csv"','Cache-Control':'private, no-store'})
