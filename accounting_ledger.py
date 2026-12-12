"""Read-only ledger derived from the posted journal; no duplicated balances."""
from fastapi import Request,HTTPException
from accounting_periods import get_year,parse_date

def register_ledger(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute('CREATE INDEX IF NOT EXISTS journal_lines_account ON journal_lines(account_id,entry_id,ordinal)')
        c.execute('CREATE INDEX IF NOT EXISTS journal_ledger_center ON journal_entries(company_id,year_id,status,center_id,entry_date,number)')
        c.execute('PRAGMA user_version=39')
    g['migrate']=migrate
    for path,fn in [('accounting/ledger/options',options),('accounting/ledger',summary),('accounting/ledger/{i}',detail)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=['GET'])

def access(c,r,co):
    permit(c,auth(c,r),co,'contabilidad')

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'accounts':rows(c,'SELECT id,code,name,parent_id,active FROM accounting_accounts WHERE company_id=? ORDER BY code',(co,)),
                'centers':rows(c,'SELECT id,code,name,active FROM centers WHERE company_id=? ORDER BY code',(co,))}

def scope(c,co,year_id,start,end,center_id,as_of):
    y=get_year(c,co,year_id)
    start=parse_date(start if start is not None else y['start_date']).isoformat()
    end=parse_date(end if end is not None else y['end_date']).isoformat()
    if not y['start_date']<=start<=end<=y['end_date']:raise HTTPException(422,'Intervalo fuera del ejercicio')
    maximum=c.execute("SELECT COALESCE(MAX(number),0) FROM journal_entries WHERE company_id=? AND year_id=? AND status='contabilizado'",(co,year_id)).fetchone()[0]
    if as_of is None:as_of=maximum
    if not 0<=as_of<=maximum:raise HTTPException(422,'Corte de numeración inválido')
    where="j.company_id=? AND j.year_id=? AND j.status='contabilizado' AND j.number<=? AND j.entry_date<=?"
    args=[co,year_id,as_of,end]
    if center_id==0:where+=' AND j.center_id IS NULL'
    elif center_id is not None:
        one(c,'SELECT id FROM centers WHERE company_id=? AND id=?',(co,center_id))
        where+=' AND j.center_id=?';args.append(center_id)
    return dict(year_id=year_id,start=start,end=end,center_id=center_id,as_of=as_of,latest_number=maximum),where,args

def balances(d):
    d=dict(d);d['opening_balance']=d['opening_debit']-d['opening_credit']
    d['closing_balance']=d['opening_balance']+d['debit']-d['credit']
    return d

AMOUNTS="""COALESCE(SUM(CASE WHEN j.entry_date<? THEN l.debit ELSE 0 END),0) opening_debit,
 COALESCE(SUM(CASE WHEN j.entry_date<? THEN l.credit ELSE 0 END),0) opening_credit,
 COALESCE(SUM(CASE WHEN j.entry_date>=? THEN l.debit ELSE 0 END),0) debit,
 COALESCE(SUM(CASE WHEN j.entry_date>=? THEN l.credit ELSE 0 END),0) credit,
 COUNT(CASE WHEN j.entry_date>=? THEN 1 END) movement_count"""

def summary(co:int,r:Request,year_id:int,start:str|None=None,end:str|None=None,center_id:int|None=None,as_of:int|None=None):
    """Exact accounts only, including inactive accounts; totals never double count."""
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        meta,where,args=scope(c,co,year_id,start,end,center_id,as_of)
        found=rows(c,f"""SELECT a.id,a.code,a.name,a.parent_id,a.active,{AMOUNTS}
            FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id
            JOIN accounting_accounts a ON a.id=l.account_id AND a.company_id=j.company_id
            WHERE {where} GROUP BY a.id ORDER BY a.code""",([meta['start']]*5)+args)
        results=[balances(x) for x in found]
        totals={k:sum(x[k] for x in results) for k in ('opening_debit','opening_credit','debit','credit','movement_count')}
        return {**meta,'accounts':results,'totals':balances(totals),'source':'posted_journal','currency':'EUR'}

def detail(co:int,i:int,r:Request,year_id:int,start:str|None=None,end:str|None=None,center_id:int|None=None,
           include_children:bool=False,as_of:int|None=None,limit:int=100,offset:int=0):
    if not 1<=limit<=200 or not 0<=offset<=10000000:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        a=one(c,'SELECT id,code,name,parent_id,active FROM accounting_accounts WHERE company_id=? AND id=?',(co,i))
        meta,where,args=scope(c,co,year_id,start,end,center_id,as_of)
        if include_children and a['parent_id'] is not None:raise HTTPException(422,'Solo se agrupan cuentas principales')
        where+=' AND (a.id=? OR a.parent_id=?)' if include_children else ' AND a.id=?'
        args.extend([i,i] if include_children else [i])
        source=""" FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id
         JOIN accounting_accounts a ON a.id=l.account_id AND a.company_id=j.company_id
         LEFT JOIN centers z ON z.id=j.center_id AND z.company_id=j.company_id
         WHERE """+where
        totals=balances(c.execute('SELECT '+AMOUNTS+source,([meta['start']]*5)+args).fetchone())
        movements=rows(c,"""SELECT j.id entry_id,j.number,j.entry_date,j.description,j.reference,j.center_id,z.code center_code,
          z.name center_name,j.source_id,l.ordinal,l.account_id,l.account_code,l.account_name,l.concept,l.debit,l.credit,
          ?+SUM(l.debit-l.credit) OVER(ORDER BY j.entry_date,j.number,l.ordinal ROWS UNBOUNDED PRECEDING) balance
          """+source+" AND j.entry_date>=? ORDER BY j.entry_date,j.number,l.ordinal LIMIT ? OFFSET ?",
          [totals['opening_balance']]+args+[meta['start'],limit,offset])
        centers=rows(c,"SELECT j.center_id,z.code,z.name,"+AMOUNTS+source+" GROUP BY j.center_id ORDER BY z.code,j.center_id",
          [meta['start']]*5+args)
        return {**meta,'account':dict(a),'include_children':include_children,'totals':totals,'movements':movements,
                'centers':[balances(x) for x in centers],'offset':offset,'limit':limit,'source':'posted_journal','currency':'EUR'}
