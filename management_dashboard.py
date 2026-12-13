"""Read-only management dashboard with explicit scope and per-source authorization."""
from datetime import date
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from accounting_ledger import scope
from accounting_reports import verify_entries
from management_variances import payload,ratio
from management_profitability import compute as profit
from treasury_dashboard import commercial as portfolio

def register_management_dashboard(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one')})
    app.add_api_route('/api/c/{co}/management/dashboard/options',options,methods=['GET'])
    app.add_api_route('/api/c/{co}/management/dashboard',dashboard,methods=['GET'])

def allowed(c,u,co,*keys):
    try:
        for k in keys:permit(c,u,co,k)
        return True
    except HTTPException as e:
        if e.status_code==403:return False
        raise

def access(c,r,co):
    u=auth(c,r);permit(c,u,co,'gestion');return u

def options_data(c,u,co):
    acc=allowed(c,u,co,'contabilidad')
    return {'years':rows(c,'SELECT id,label,start_date,end_date FROM accounting_years WHERE company_id=? ORDER BY start_date DESC',(co,)) if acc else [],
        'budgets':rows(c,"""SELECT b.id,b.year_id,b.code,b.name,MAX(v.revision) revision FROM management_budgets b
          JOIN management_budget_revisions v ON v.company_id=b.company_id AND v.budget_id=b.id
          WHERE b.company_id=? AND v.state='approved' GROUP BY b.id ORDER BY b.code""",(co,)) if acc else []}

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);return options_data(c,u,co)

def section(c,u,co,keys,fn):
    if not allowed(c,u,co,*keys):return {'status':'restricted'}
    try:return {'status':'ok','data':fn()}
    except HTTPException as e:
        # Never turn an unavailable or unverified source into a zero-valued KPI.
        if e.status_code in (404,409,422,503):return {'status':'unavailable','reason':'Fuente no disponible o ámbito incompatible; consulta el módulo de origen.'}
        raise

def economics(c,co,year,start,end,cut):
    if year is None:return {'selection_required':True}
    m,where,args=scope(c,co,year,start,end,None,cut)
    where+=" AND j.entry_date>=? AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries x WHERE x.entry_id=j.id)"
    args=args+[m['start']]
    verify_entries(c,co,where,args)
    data=c.execute("""SELECT COALESCE(SUM(CASE WHEN substr(l.account_code,1,1)='7' THEN l.credit-l.debit ELSE 0 END),0) income,
      COALESCE(SUM(CASE WHEN substr(l.account_code,1,1)='6' THEN l.debit-l.credit ELSE 0 END),0) expense
      FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id WHERE """+where,args).fetchone()
    return {'scope':m,'income_cents':data['income'],'expense_cents':data['expense'],'margin_cents':data['income']-data['expense'],
      'margin_bp':ratio(data['income']-data['expense'],data['income']),'note':'Grupos 6/7 contabilizados; excluye asientos especiales.'}

def budget(c,co,year,i,start,end,cut):
    if i is None or year is None:return {'selection_required':True}
    b=one(c,'SELECT year_id FROM management_budgets WHERE company_id=? AND id=?',(co,i))
    if b['year_id']!=year:raise HTTPException(422,'Ejercicio incompatible')
    ps=rows(c,'SELECT ordinal,start_date,end_date FROM accounting_periods WHERE company_id=? AND year_id=? ORDER BY ordinal',(co,year))
    first=next((v['ordinal'] for v in ps if v['start_date']==start),None)
    last=next((v['ordinal'] for v in ps if v['end_date']==end),None)
    if first is None or last is None:raise HTTPException(422,'Selecciona períodos completos')
    d=payload(c,co,i,None,cut,first,last,None,1000)
    return {'code':d['code'],'revision':d['revision'],'as_of':d['as_of'],'start':d['start'],'end':d['end'],'first':first,'last':last,'totals':d['totals'],'alerts':d['alerts'],
        'note':'Última revisión aprobada; umbral desfavorable 10 %. Solo períodos completos.'}

def sales(c,co,start,end):
    return {'start':start,'end':end,'documents':rows(c,"""SELECT kind,COUNT(*) n FROM documents WHERE company_id=?
        AND date BETWEEN ? AND ? GROUP BY kind ORDER BY kind""",(co,start,end)),
        'note':'Documentos comerciales por fecha, incluidos borradores; no ingresos reconocidos.'}

def profitability(c,co,start,end):
    d=profit(c,co,start,end)
    t=d['totals']
    return {'start':d['start'],'end':d['end'],'batch_cut':d['batch_cut'],'products':len(d['rows']),
       **{k:t[k] for k in ('dispatch_base_cents','fifo_cost_cents','pmp_cost_cents','fifo_margin_cents','pmp_margin_cents','fifo_margin_bp','pmp_margin_bp','fifo_unknown_quantity','pmp_unknown_quantity')},
       'note':d['note']}

def treasury(c,co,day):
    if day>date.today().isoformat():raise HTTPException(422,'Fecha futura')
    d=portfolio(c,co,day,7)
    return {'as_at':day,'sales':d['totals']['venta'],'purchases':d['totals']['compra'],
        'note':'Cartera documentada; admisiones y vencimientos actuales. No equivale al saldo de banco ni a reconstrucción histórica completa.'}

def inventory(c,co):
    d=c.execute("""SELECT COUNT(*) locations,COUNT(DISTINCT CASE WHEN quantity>0 THEN product_id END) references_in_stock,
      COALESCE(SUM(CASE WHEN quantity<0 THEN 1 ELSE 0 END),0) negative_positions
      FROM (SELECT warehouse_id,product_id,SUM(quantity) quantity FROM stock_movements WHERE company_id=?
      GROUP BY warehouse_id,product_id)""",(co,)).fetchone()
    return {**dict(d),'warehouses':c.execute('SELECT COUNT(*) FROM warehouses WHERE company_id=?',(co,)).fetchone()[0],
        'note':'Existencias actuales por artículo y almacén. No se suman cantidades de unidades heterogéneas.'}

def people(c,co):
    # No names, contracts, remuneration, health records or confidential data.
    return {'active_workers':c.execute('SELECT COUNT(*) FROM hr_workers WHERE company_id=? AND active=1',(co,)).fetchone()[0],
        'active_departments':c.execute('SELECT COUNT(*) FROM hr_departments WHERE company_id=? AND active=1',(co,)).fetchone()[0],
        'active_positions':c.execute('SELECT COUNT(*) FROM hr_positions WHERE company_id=? AND active=1',(co,)).fetchone()[0],
        'note':'Catálogo organizativo actual; no equivale a equivalentes de jornada completa ni plantilla histórica.'}

def dashboard(co:int,r:Request,start:str|None=None,end:str|None=None,year_id:int|None=None,budget_id:int|None=None,as_of:int|None=None):
    today=date.today().isoformat()
    start=parse_date(start if start is not None else today[:4]+'-01-01').isoformat()
    end=parse_date(end if end is not None else today).isoformat()
    if start>end:raise HTTPException(422,'Intervalo inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co)
        return {'start':start,'end':end,'currency':'EUR','sections':{
          'economics':section(c,u,co,('contabilidad',),lambda:economics(c,co,year_id,start,end,as_of)),
          'budget':section(c,u,co,('contabilidad',),lambda:budget(c,co,year_id,budget_id,start,end,as_of)),
          'sales':section(c,u,co,('ventas',),lambda:sales(c,co,start,end)),
          'profitability':section(c,u,co,('ventas','compras','almacen'),lambda:profitability(c,co,start,end)),
          'treasury':section(c,u,co,('tesoreria',),lambda:treasury(c,co,end)),
          'inventory':section(c,u,co,('almacen',),lambda:inventory(c,co)),
          'people':section(c,u,co,('rrhh',),lambda:people(c,co))},
          'note':'Indicadores de distintos subsistemas y ámbitos. No sumar márgenes operativos con resultados contables; inventario y plantilla son actuales. Las secciones restringidas o no verificables no se muestran como cero.'}
