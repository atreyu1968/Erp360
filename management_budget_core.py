"""Read-only prototype for management budgets; no API, persistence or posting."""
from fastapi import HTTPException
from accounting_periods import get_year
from accounting_reports import verify_entries

MAX_PLAN=5000
MAX_GROUPS=10000

def direction(code):
    if code.startswith('6'):return 'expense'
    if code.startswith('7'):return 'income'
    raise HTTPException(422,'Solo cuentas de gastos e ingresos (grupos 6 y 7)')

def compare(planned,actual):
    """Exact account, period and center. Center None means unassigned, never all."""
    def index(records,amount,limit):
        if not isinstance(records,list) or len(records)>limit:raise HTTPException(422,'Demasiadas líneas')
        result={}
        for v in records:
            key=(v['period_id'],v['account_id'],v['center_id'])
            if key in result:raise HTTPException(422,'Partida duplicada')
            if type(v[amount]) is not int or (amount=='planned_cents' and v[amount]<0):raise HTTPException(422,'Importe inválido')
            result[key]=v
        return result
    p=index(planned,'planned_cents',MAX_PLAN)
    a=index(actual,'actual_cents',MAX_GROUPS)
    out=[]
    totals={k:0 for k in ('planned_income_cents','planned_expense_cents','actual_income_cents','actual_expense_cents')}
    for key in sorted(p.keys()|a.keys(),key=lambda k:(k[0],k[1],-1 if k[2] is None else k[2])):
        pv,av=p.get(key),a.get(key);v=pv or av
        if pv and av and pv['account_code']!=av['account_code']:raise HTTPException(503,'Identidad contable incompatible')
        kind=direction(v['account_code'])
        budget=pv['planned_cents'] if pv else 0
        realized=av['actual_cents'] if av else 0
        delta=realized-budget
        out.append({**{k:v[k] for k in ('period_id','account_id','account_code','center_id')},
            'kind':kind,'planned_cents':budget,'actual_cents':realized,
            'variance_cents':delta,'favorable_cents':delta if kind=='income' else -delta,
            'budgeted':pv is not None})
        totals['planned_'+kind+'_cents']+=budget
        totals['actual_'+kind+'_cents']+=realized
    totals['planned_margin_cents']=totals['planned_income_cents']-totals['planned_expense_cents']
    totals['actual_margin_cents']=totals['actual_income_cents']-totals['actual_expense_cents']
    totals['margin_variance_cents']=totals['actual_margin_cents']-totals['planned_margin_cents']
    return {'rows':out,'totals':totals}

def compute(c,co,year_id,plan,as_of=None):
    """Caller owns the read transaction and authorization. Amounts in integer cents."""
    if type(co) is not int or type(year_id) is not int:raise HTTPException(422,'Empresa o ejercicio inválidos')
    year=get_year(c,co,year_id)
    if not isinstance(plan,list) or len(plan)>MAX_PLAN:raise HTTPException(422,'Máximo 5000 partidas de presupuesto')
    periods={r[0] for r in c.execute('SELECT id FROM accounting_periods WHERE company_id=? AND year_id=?',(co,year_id))}
    accounts={r['id']:r['code'] for r in c.execute('SELECT id,code FROM accounting_accounts WHERE company_id=?',(co,))}
    centers={r[0] for r in c.execute('SELECT id FROM centers WHERE company_id=?',(co,))}
    planned=[]
    for v in plan:
        if not isinstance(v,dict) or set(v)!={'period_id','account_id','center_id','planned_cents'} or any(type(v[k]) is not int for k in ('period_id','account_id','planned_cents')) or (v['center_id'] is not None and type(v['center_id']) is not int) or not 0<=v['planned_cents']<=10**12:
            raise HTTPException(422,'Partida de presupuesto inválida')
        if v['period_id'] not in periods or v['account_id'] not in accounts or (v['center_id'] is not None and v['center_id'] not in centers):
            raise HTTPException(404,'Período, cuenta o centro no pertenecen al ámbito')
        code=accounts[v['account_id']];direction(code)
        planned.append({**v,'account_code':code})
    maximum=c.execute("SELECT COALESCE(MAX(number),0) FROM journal_entries WHERE company_id=? AND year_id=? AND status='contabilizado'",(co,year_id)).fetchone()[0]
    if as_of is None:as_of=maximum
    if type(as_of) is not int or not 0<=as_of<=maximum:raise HTTPException(422,'Corte contable inválido')
    where="""j.company_id=? AND j.year_id=? AND j.status='contabilizado' AND j.number<=?
      AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries x WHERE x.entry_id=j.id)"""
    args=(co,year_id,as_of)
    verify_entries(c,co,where,args)
    records=c.execute("""SELECT j.period_id,l.account_id,l.account_code,j.center_id,
      SUM(CASE WHEN substr(l.account_code,1,1)='6' THEN l.debit-l.credit ELSE l.credit-l.debit END) actual_cents
      FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id WHERE """+where+"""
      AND substr(l.account_code,1,1) IN ('6','7') GROUP BY j.period_id,l.account_id,l.account_code,j.center_id
      ORDER BY j.period_id,l.account_id,j.center_id LIMIT ?""",args+(MAX_GROUPS+1,)).fetchall()
    if len(records)>MAX_GROUPS:raise HTTPException(422,'Demasiadas agrupaciones contables')
    actual=[dict(r) for r in records]
    if any(v['account_id'] not in accounts or accounts[v['account_id']]!=v['account_code'] or v['period_id'] not in periods or (v['center_id'] is not None and v['center_id'] not in centers) for v in actual):
        raise HTTPException(503,'Ámbito contable no verificable')
    return {'year_id':year_id,'year_label':year['label'],'as_of':as_of,'latest_number':maximum,
            'currency':'EUR','scope':'exact_account_period_center','excludes_year_end_entries':True,
            **compare(planned,actual)}
