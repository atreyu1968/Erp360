"""Read-only integrity report for a stopped or running local ERP360 database."""
from contextlib import closing
import argparse,json,sqlite3
from pathlib import Path

CHECKS={
 'negative_stock':"""SELECT company_id,warehouse_id,product_id,SUM(quantity) AS quantity FROM stock_movements GROUP BY company_id,warehouse_id,product_id HAVING SUM(quantity)<0""",
 'negative_trace':"""SELECT company_id,warehouse_id,trace_id,SUM(quantity) AS quantity FROM trace_events GROUP BY company_id,warehouse_id,trace_id HAVING SUM(quantity)<0""",
 'duplicate_serial_stock':"""SELECT t.company_id,t.id,SUM(e.quantity) AS quantity FROM trace_units t JOIN trace_events e ON e.trace_id=t.id AND e.company_id=t.company_id WHERE t.kind='serie' GROUP BY t.id HAVING SUM(e.quantity) NOT IN (0,1000)""",
 'stock_overcommit':"""WITH physical AS (SELECT company_id,warehouse_id,product_id,SUM(quantity) q FROM stock_movements GROUP BY company_id,warehouse_id,product_id),
 traced AS (SELECT e.company_id,e.warehouse_id,t.product_id,SUM(e.quantity) q FROM trace_events e JOIN trace_units t ON t.id=e.trace_id AND t.company_id=e.company_id GROUP BY e.company_id,e.warehouse_id,t.product_id),
 reserved AS (SELECT r.company_id,r.warehouse_id,l.product_id,SUM(l.quantity) q FROM sale_reservations r JOIN sale_reservation_lines l ON l.reservation_id=r.id WHERE r.status='activa' AND NOT EXISTS(SELECT 1 FROM sale_reservation_trace t WHERE t.reservation_id=r.id) GROUP BY r.company_id,r.warehouse_id,l.product_id),
 keys AS (SELECT company_id,warehouse_id,product_id FROM physical UNION SELECT company_id,warehouse_id,product_id FROM traced UNION SELECT company_id,warehouse_id,product_id FROM reserved)
 SELECT k.*,COALESCE(p.q,0) physical,COALESCE(t.q,0) traced,COALESCE(r.q,0) reserved FROM keys k LEFT JOIN physical p USING(company_id,warehouse_id,product_id) LEFT JOIN traced t USING(company_id,warehouse_id,product_id) LEFT JOIN reserved r USING(company_id,warehouse_id,product_id) WHERE COALESCE(p.q,0)<COALESCE(t.q,0)+COALESCE(r.q,0)""",
 'trace_overcommit':"""SELECT r.company_id,r.warehouse_id,t.trace_id,SUM(t.quantity) reserved FROM sale_reservations r JOIN sale_reservation_trace t ON t.reservation_id=r.id WHERE r.status='activa' GROUP BY r.company_id,r.warehouse_id,t.trace_id HAVING SUM(t.quantity)>(SELECT COALESCE(SUM(e.quantity),0) FROM trace_events e WHERE e.company_id=r.company_id AND e.warehouse_id=r.warehouse_id AND e.trace_id=t.trace_id)""",
 'cross_company_stock':"""SELECT m.id FROM stock_movements m JOIN warehouses w ON w.id=m.warehouse_id JOIN products p ON p.id=m.product_id JOIN stock_batches b ON b.id=m.batch_id WHERE m.company_id!=w.company_id OR m.company_id!=p.company_id OR m.company_id!=b.company_id""",
 'cross_company_trace':"""SELECT e.id FROM trace_events e JOIN warehouses w ON w.id=e.warehouse_id JOIN trace_units t ON t.id=e.trace_id WHERE e.company_id!=w.company_id OR e.company_id!=t.company_id""",
 'cross_company_documents':"""SELECT d.id FROM documents d JOIN contacts c ON c.id=d.contact_id LEFT JOIN lines l ON l.document_id=d.id LEFT JOIN products p ON p.id=l.product_id WHERE d.company_id!=c.company_id OR (p.id IS NOT NULL AND d.company_id!=p.company_id)""",
 'invalid_receipt_quantities':"""SELECT id FROM purchase_lines WHERE received_qty<0 OR received_qty>quantity""",
 'invalid_account_parent':"""SELECT a.id FROM accounting_accounts a LEFT JOIN accounting_accounts p ON p.id=a.parent_id WHERE (length(a.code)=3 AND a.parent_id IS NOT NULL) OR (length(a.code)>3 AND (p.id IS NULL OR p.company_id<>a.company_id OR p.code<>substr(a.code,1,3) OR p.parent_id IS NOT NULL OR (a.active=1 AND p.active=0)))""",
 'overlapping_accounting_years':"""SELECT a.id,b.id AS other_id FROM accounting_years a JOIN accounting_years b ON a.company_id=b.company_id AND a.id<b.id AND a.start_date<=b.end_date AND a.end_date>=b.start_date""",
 'invalid_accounting_periods':"""SELECT p.id FROM accounting_periods p LEFT JOIN accounting_years y ON y.id=p.year_id WHERE y.id IS NULL OR p.company_id<>y.company_id OR p.start_date<y.start_date OR p.end_date>y.end_date OR (y.status='cerrado' AND p.status<>'bloqueado')""",
 'invalid_journal_lines':"""SELECT l.id FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id JOIN accounting_accounts a ON a.id=l.account_id WHERE a.company_id<>j.company_id OR a.code<>l.account_code OR j.status<>'contabilizado'""",
 'unbalanced_journal':"""SELECT j.id FROM journal_entries j LEFT JOIN journal_lines l ON l.entry_id=j.id WHERE j.status='contabilizado' GROUP BY j.id HAVING COUNT(l.id)<2 OR SUM(l.debit)<>SUM(l.credit)""",
 'invalid_journal_sequence':"""SELECT company_id,year_id FROM journal_entries WHERE status='contabilizado' GROUP BY company_id,year_id HAVING MIN(number)<>1 OR MAX(number)<>COUNT(*)""",
 'invalid_journal_dates':"""SELECT j.id FROM journal_entries j JOIN accounting_periods p ON p.id=j.period_id WHERE j.company_id<>p.company_id OR j.year_id<>p.year_id OR j.entry_date<p.start_date OR j.entry_date>p.end_date""",
 'treasury_portfolio_scope':"""SELECT t.id FROM treasury_portfolio t LEFT JOIN accounting_external_documents d ON d.id=t.document_id LEFT JOIN accounting_document_postings p ON p.document_id=t.document_id AND p.company_id=t.company_id LEFT JOIN journal_entries j ON j.id=t.entry_id LEFT JOIN accounting_contact_links m ON m.contact_id=d.contact_id AND m.company_id=t.company_id WHERE d.id IS NULL OR d.company_id<>t.company_id OR p.entry_id IS NULL OR p.entry_id<>t.entry_id OR j.id IS NULL OR j.company_id<>t.company_id OR j.status<>'contabilizado' OR m.account_id IS NULL OR m.account_id<>t.account_id OR t.document_hash<>d.data_hash OR t.journal_hash<>j.posted_hash OR NOT EXISTS(SELECT 1 FROM journal_lines l WHERE l.entry_id=t.entry_id AND l.account_id=t.account_id AND ((d.direction='venta' AND l.debit=t.amount AND l.credit=0) OR (d.direction='compra' AND l.credit=t.amount AND l.debit=0)))""",
 'treasury_account_scope':"""SELECT t.id FROM treasury_accounts t LEFT JOIN accounting_accounts a ON a.id=t.account_id LEFT JOIN centers z ON z.id=t.center_id WHERE a.id IS NULL OR a.company_id<>t.company_id OR length(a.code)<=3 OR NOT ((t.kind='caja' AND substr(a.code,1,3)='570') OR (t.kind='banco' AND substr(a.code,1,3) IN ('572','574'))) OR (t.center_id IS NOT NULL AND (z.id IS NULL OR z.company_id<>t.company_id))""",
 'treasury_method_scope':"""SELECT m.id FROM treasury_methods m LEFT JOIN treasury_accounts t ON t.id=m.treasury_id WHERE (m.treasury_id IS NULL AND m.kind IN ('transferencia','domiciliacion','efectivo','cheque')) OR (m.treasury_id IS NOT NULL AND (t.id IS NULL OR t.company_id<>m.company_id OR (m.active=1 AND t.active=0) OR NOT ((m.kind='efectivo' AND t.kind='caja') OR (m.kind IN ('transferencia','domiciliacion','cheque','tarjeta') AND t.kind='banco') OR m.kind='otros')))""",
 'missing_admin':"""SELECT c.id FROM companies c WHERE EXISTS(SELECT 1 FROM memberships m WHERE m.company_id=c.id) AND NOT EXISTS(SELECT 1 FROM memberships m WHERE m.company_id=c.id AND m.role='admin')"""
}

def inspect(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as c, c:
        c.row_factory=sqlite3.Row;c.execute('BEGIN')
        integrity=[x[0] for x in c.execute('PRAGMA integrity_check')]
        fk=[dict(x) for x in c.execute('PRAGMA foreign_key_check')]
        results={}
        for name,query in CHECKS.items():
            results[name]=[dict(x) for x in c.execute(query)]
        from accounting_periods import calendar_periods,parse_date
        from fastapi import HTTPException
        results['invalid_accounting_calendar']=[]
        for y in c.execute('SELECT * FROM accounting_years'):
            try:
                expected=calendar_periods(parse_date(y['start_date']),parse_date(y['end_date']))
                actual=[tuple(p) for p in c.execute('SELECT ordinal,start_date,end_date FROM accounting_periods WHERE year_id=? ORDER BY ordinal',(y['id'],))]
                if actual!=expected:raise ValueError()
            except (ValueError,TypeError,HTTPException):
                results['invalid_accounting_calendar'].append({'id':y['id']})
        from accounting_journal import fingerprint
        results['invalid_journal_hash']=[]
        for j in c.execute("SELECT * FROM journal_entries WHERE status='contabilizado'"):
            ls=list(c.execute('SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],)))
            if fingerprint(j,ls,j['number'])!=j['posted_hash']:
                results['invalid_journal_hash'].append({'id':j['id']})
        from accounting_bridge import digest
        results['invalid_external_documents']=[]
        for d in c.execute('SELECT * FROM accounting_external_documents'):
            try:
                s=json.loads(d['data'])
                if digest(d['data'])!=d['data_hash'] or any(s[k]!=d[k] for k in ('direction','contact_id','issuer_nif','recipient_nif','series','number','issued')):raise ValueError()
                p=c.execute('SELECT * FROM accounting_document_postings WHERE document_id=?',(d['id'],)).fetchone()
                if p:
                    j=c.execute('SELECT * FROM journal_entries WHERE id=?',(p['entry_id'],)).fetchone()
                    if not j or p['company_id']!=d['company_id'] or j['company_id']!=d['company_id'] or j['status']!='contabilizado' or json.loads(j['draft'])!=s['journal']:raise ValueError()
                    ls=[dict(l) for l in c.execute('SELECT account_id,concept,debit,credit FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))]
                    if ls!=s['journal']['lines']:raise ValueError()
            except (ValueError,TypeError,KeyError):
                results['invalid_external_documents'].append({'id':d['id']})
        results['invalid_tax_reviews']=[]
        for a in c.execute('SELECT r.*,d.data_hash document_hash,j.posted_hash journal_hash FROM accounting_tax_reviews r JOIN accounting_external_documents d ON d.id=r.document_id AND d.company_id=r.company_id JOIN accounting_document_postings p ON p.document_id=d.id AND p.company_id=d.company_id JOIN journal_entries j ON j.id=p.entry_id AND j.company_id=p.company_id'):
            try:
                x=json.loads(a['data'])
                if digest(a['data'])!=a['data_hash'] or any(x[k]!=a[k] for k in ('revision','fiscal_date','document_hash','journal_hash')):raise ValueError()
            except (ValueError,TypeError,KeyError):
                results['invalid_tax_reviews'].append({'id':a['id']})
        from accounting_assets import schedule
        results['invalid_fixed_assets']=[]
        for a in c.execute('SELECT * FROM fixed_assets'):
            try:
                l=c.execute('SELECT l.*,j.company_id,j.posted_hash,j.entry_date,j.center_id,j.status FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE l.id=?',(a['acquisition_line_id'],)).fetchone()
                if not l or l['company_id']!=a['company_id'] or l['debit']!=a['cost'] or l['account_id']!=a['asset_account_id'] or l['posted_hash']!=a['acquisition_hash'] or l['entry_date']!=a['acquired'] or l['center_id']!=a['center_id'] or l['status']!='contabilizado':raise ValueError()
                plan=schedule(a['in_service'],a['life_months'],a['cost']-a['residual']);count=0;retired=False
                for n,e in enumerate(c.execute('SELECT * FROM fixed_asset_events WHERE asset_id=? ORDER BY sequence',(a['id'],)),1):
                    p=json.loads(e['data']);j=c.execute('SELECT * FROM journal_entries WHERE id=?',(e['entry_id'],)).fetchone()
                    if retired or e['sequence']!=n or e['company_id']!=a['company_id'] or digest(e['data'])!=e['data_hash'] or not j or j['company_id']!=a['company_id'] or j['status']!='contabilizado' or json.loads(j['draft'])!=p['journal'] or (p['asset_id'],p['sequence'],p['kind'],p['date'],p['amount'])!=(a['id'],n,e['kind'],e['event_date'],e['amount']):raise ValueError()
                    if e['kind']=='amortizacion':
                        if count>=len(plan) or (e['event_date'],e['amount'])!=(plan[count]['date'],plan[count]['amount']):raise ValueError()
                        count+=1
                    else:retired=True
            except (ValueError,TypeError,KeyError,HTTPException):
                results['invalid_fixed_assets'].append({'id':a['id']})
        from accounting_adjustments import plan_schedule
        results['invalid_adjustments']=[]
        for a in c.execute('SELECT * FROM accounting_adjustment_plans'):
            try:
                s=json.loads(a['data'])
                if digest(a['data'])!=a['data_hash'] or any(s[k]!=a[k] for k in ('kind','code','amount','source_line_id')):raise ValueError()
                if s['deferred']:
                    l=c.execute('SELECT j.company_id,j.posted_hash,j.id FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE l.id=?',(a['source_line_id'],)).fetchone()
                    if not l or l['company_id']!=a['company_id'] or l['posted_hash']!=s['source_hash'] or l['id']!=s['source_entry_id']:raise ValueError()
                plan=plan_schedule(s)
                for n,e in enumerate(c.execute('SELECT * FROM accounting_adjustment_events WHERE plan_id=? ORDER BY sequence',(a['id'],)),1):
                    p=json.loads(e['data']);j=c.execute('SELECT * FROM journal_entries WHERE id=?',(e['entry_id'],)).fetchone()
                    if n>len(plan) or e['sequence']!=n or e['company_id']!=a['company_id'] or digest(e['data'])!=e['data_hash'] or not j or j['company_id']!=a['company_id'] or j['status']!='contabilizado' or json.loads(j['draft'])!=p['journal'] or (e['event_date'],e['amount'])!=(plan[n-1]['date'],plan[n-1]['amount']):raise ValueError()
            except (ValueError,TypeError,KeyError,HTTPException):
                results['invalid_adjustments'].append({'id':a['id']})
        results['invalid_year_closings']=[]
        for a in c.execute('SELECT * FROM accounting_year_closings'):
            try:
                x=json.loads(a['data']);p=x['proposal']
                y=c.execute('SELECT * FROM accounting_years WHERE company_id=? AND id=?',(a['company_id'],a['year_id'])).fetchone()
                if digest(a['data'])!=a['data_hash'] or not y or y['status']!='cerrado' or (p['year_id'],p['next_year_id'],p['preclose_number'])!=(a['year_id'],a['next_year_id'],a['preclose_number']):raise ValueError()
                es=[dict(e) for e in c.execute("""SELECT e.kind,j.id,j.year_id,j.number,j.entry_date,j.center_id,j.posted_hash
                    FROM accounting_year_closing_entries e JOIN journal_entries j ON j.id=e.entry_id WHERE e.closing_id=? ORDER BY j.id""",(a['id'],))]
                if es!=x['entries']:raise ValueError()
                for kind,stages in p['stages'].items():
                    ids=[e['id'] for e in es if e['kind']==kind]
                    if len(ids)!=len(stages):raise ValueError()
                    for eid,s in zip(ids,stages):
                        j=c.execute('SELECT draft,company_id,status FROM journal_entries WHERE id=?',(eid,)).fetchone()
                        if not j or j['company_id']!=a['company_id'] or j['status']!='contabilizado' or json.loads(j['draft'])!=s:raise ValueError()
            except (ValueError,TypeError,KeyError):
                results['invalid_year_closings'].append({'id':a['id']})
        from accounting_audit import structural
        results['accounting_beta_structural']=[]
        for co in c.execute('SELECT id FROM companies'):
            for key,ids in structural(c,co['id']).items():
                results['accounting_beta_structural'].extend({'company_id':co['id'],'check':key,'id':i} for i in ids)
        from treasury_maturities import terms_history,term_rows,plan_history
        from fastapi import HTTPException
        results['treasury_maturity_history']=[]
        for t in c.execute('SELECT DISTINCT company_id,contact_id FROM treasury_payment_terms'):
            try:
                for v in terms_history(c,t['company_id'],t['contact_id']):term_rows(v['terms'])
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_maturity_history'].append({'contact_id':t['contact_id']})
        for p in c.execute('SELECT p.*,d.issued FROM treasury_portfolio p JOIN accounting_external_documents d ON d.id=p.document_id'):
            try:plan_history(c,p['company_id'],p,p['issued'])
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_maturity_history'].append({'portfolio_id':p['id']})
        from treasury_receipts import saved as saved_receipt,settlements
        from treasury_maturities import current_installments
        results['treasury_receipt_integrity']=[]
        for r in c.execute('SELECT id,company_id FROM treasury_receipts'):
            try:saved_receipt(c,r['company_id'],r['id'])
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_receipt_integrity'].append({'receipt_id':r['id']})
        for p in c.execute('SELECT p.*,d.issued FROM treasury_portfolio p JOIN accounting_external_documents d ON d.id=p.document_id WHERE EXISTS(SELECT 1 FROM treasury_receipt_allocations a WHERE a.portfolio_id=p.id)'):
            try:
                parts,rev=current_installments(c,p['company_id'],p,p['issued'])
                settlements(c,p['company_id'],p,rev,parts,'2199-12-31')
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_receipt_integrity'].append({'portfolio_id':p['id']})
        from treasury_payments import saved as saved_payment,settlements
        from treasury_maturities import current_installments
        results['treasury_payment_integrity']=[]
        for r in c.execute('SELECT id,company_id FROM treasury_payments'):
            try:saved_payment(c,r['company_id'],r['id'])
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_payment_integrity'].append({'payment_id':r['id']})
        for p in c.execute('SELECT p.*,d.issued FROM treasury_portfolio p JOIN accounting_external_documents d ON d.id=p.document_id WHERE EXISTS(SELECT 1 FROM treasury_payment_allocations a WHERE a.portfolio_id=p.id)'):
            try:
                parts,rev=current_installments(c,p['company_id'],p,p['issued'])
                settlements(c,p['company_id'],p,rev,parts,'2199-12-31')
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_payment_integrity'].append({'portfolio_id':p['id']})
        results['treasury_shared_entries']=[dict(x) for x in c.execute('SELECT r.entry_id FROM treasury_receipts r JOIN treasury_payments p ON p.entry_id=r.entry_id')]
        from treasury_statements import saved as saved_statement
        results['treasury_bank_statements']=[]
        for r in c.execute('SELECT id,company_id FROM treasury_bank_statements'):
            try:saved_statement(c,r['company_id'],r['id'])
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_bank_statements'].append({'statement_id':r['id']})
        results['treasury_statement_overlap']=[dict(x) for x in c.execute("""SELECT a.id,b.id other_id FROM treasury_bank_statements a JOIN treasury_bank_statements b
          ON a.id<b.id AND a.company_id=b.company_id AND a.treasury_id=b.treasury_id
          AND a.start_date<=b.end_date AND b.start_date<=a.end_date""")]
        results['treasury_statement_continuity']=[dict(x) for x in c.execute("""SELECT a.id,b.id other_id FROM treasury_bank_statements a JOIN treasury_bank_statements b
          ON a.company_id=b.company_id AND a.treasury_id=b.treasury_id AND date(a.end_date,'+1 day')=b.start_date WHERE a.closing<>b.opening""")]
        from treasury_reconciliation import saved as saved_reconciliation
        results['treasury_reconciliation_integrity']=[]
        for r in c.execute('SELECT id,company_id FROM treasury_reconciliations'):
            try:saved_reconciliation(c,r['company_id'],r['id'])
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_reconciliation_integrity'].append({'reconciliation_id':r['id']})
        for tab,col in [('treasury_reconciliation_bank','movement_id'),('treasury_reconciliation_ledger','line_id')]:
            results['treasury_reconciliation_integrity'].extend({'table':tab,'id':x['id']} for x in c.execute(f"""SELECT a.{col} id FROM {tab} a
              WHERE NOT EXISTS(SELECT 1 FROM treasury_reconciliation_cancellations z WHERE z.reconciliation_id=a.reconciliation_id)
              GROUP BY a.{col} HAVING COUNT(*)>1"""))
        from treasury_sepa import saved as saved_batch,profile_history
        results['treasury_sepa_profiles']=[]
        for r in c.execute('SELECT DISTINCT company_id,contact_id FROM treasury_sepa_profiles'):
            try:profile_history(c,r['company_id'],r['contact_id'])
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_sepa_profiles'].append({'contact_id':r['contact_id'],'company_id':r['company_id']})
        results['treasury_sepa_integrity']=[]
        for r in c.execute('SELECT id,company_id FROM treasury_sepa_batches'):
            try:saved_batch(c,r['company_id'],r['id'])
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_sepa_integrity'].append({'batch_id':r['id']})
        results['treasury_sepa_integrity'].extend(dict(x) for x in c.execute("""SELECT portfolio_id,ordinal FROM treasury_sepa_items a
          WHERE NOT EXISTS(SELECT 1 FROM treasury_sepa_cancellations z WHERE z.batch_id=a.batch_id)
          GROUP BY portfolio_id,ordinal HAVING COUNT(*)>1"""))
        from treasury_forecast import history as forecast_history
        results['treasury_forecast_integrity']=[]
        for r in c.execute('SELECT id,company_id FROM treasury_plans'):
            try:forecast_history(c,r['company_id'],r['id'])
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_forecast_integrity'].append({'plan_id':r['id']})
        from treasury_forecast import saved_snapshot
        for r in c.execute('SELECT id,company_id FROM treasury_forecast_snapshots'):
            try:saved_snapshot(c,r['company_id'],r['id'])
            except (HTTPException,ValueError,TypeError,KeyError):results['treasury_forecast_integrity'].append({'snapshot_id':r['id']})
        results['hr_assignment_scope']=[dict(x) for x in c.execute("""SELECT w.id FROM hr_workers w
          LEFT JOIN centers z ON z.id=w.center_id AND z.company_id=w.company_id
          LEFT JOIN hr_positions p ON p.id=w.position_id AND p.company_id=w.company_id
          LEFT JOIN hr_departments d ON d.id=p.department_id AND d.company_id=p.company_id
          WHERE z.id IS NULL OR p.id IS NULL OR d.id IS NULL OR (w.active=1 AND (z.active<>1 OR p.active<>1 OR d.active<>1))""")]
        results['hr_active_positions']=[dict(x) for x in c.execute("""SELECT p.id FROM hr_positions p JOIN hr_departments d ON d.id=p.department_id AND d.company_id=p.company_id WHERE p.active=1 AND d.active<>1""")]
        results['hr_assignment_history']=[dict(x) for x in c.execute("""SELECT w.id FROM hr_workers w WHERE
          (SELECT COUNT(*) FROM hr_assignment_events e WHERE e.company_id=w.company_id AND e.worker_id=w.id)<>w.revision+1
          OR NOT EXISTS(SELECT 1 FROM hr_assignment_events e WHERE e.company_id=w.company_id AND e.worker_id=w.id AND e.revision=w.revision
            AND e.center_id=w.center_id AND e.position_id=w.position_id AND e.active=w.active)
          OR EXISTS(SELECT 1 FROM hr_assignment_events e WHERE e.worker_id=w.id AND (e.revision<0 OR e.revision>w.revision OR NOT EXISTS(SELECT 1 FROM centers z WHERE z.id=e.center_id AND z.company_id=e.company_id)))""")]
        results['hr_contract_history']=[dict(x) for x in c.execute("""SELECT h.id FROM hr_contracts h WHERE
          (SELECT COUNT(*) FROM hr_contract_events e WHERE e.company_id=h.company_id AND e.contract_id=h.id)<>h.revision+1
          OR NOT EXISTS(SELECT 1 FROM hr_contract_events e WHERE e.company_id=h.company_id AND e.contract_id=h.id
            AND e.revision=h.revision AND e.state=h.state)
          OR NOT EXISTS(SELECT 1 FROM hr_contract_events e WHERE e.company_id=h.company_id AND e.contract_id=h.id
            AND e.revision=0 AND e.state='draft')
          OR EXISTS(SELECT 1 FROM hr_contract_events e WHERE e.contract_id=h.id AND (e.revision<0 OR e.revision>h.revision))""")]
        results['hr_private_key_binding']=[dict(x) for x in c.execute("""SELECT COUNT(*) AS orphaned_records FROM hr_private_records
          WHERE NOT EXISTS(SELECT 1 FROM hr_private_key_check WHERE id=1) HAVING COUNT(*)>0""")]
        from hr_lifecycle import initial,apply
        from hr_contracts import iso
        results['hr_contract_lifecycle']=[]
        for h in c.execute('SELECT * FROM hr_contracts'):
            prev=initial(h)
            for change in c.execute('SELECT * FROM hr_contract_changes WHERE company_id=? AND contract_id=? ORDER BY ordinal',(h['company_id'],h['id'])):
                try:
                    if h['state']!='recorded':raise ValueError()
                    d=dict(change);y=apply(h,prev,d['kind'],iso(d['effective']),d)
                    if any(d[k]!=v for k,v in y.items()):raise ValueError()
                    prev=y
                except (HTTPException,ValueError,TypeError):
                    results['hr_contract_lifecycle'].append({'contract_id':h['id'],'ordinal':change['ordinal']})
                    break
        results['hr_leave_history']=[dict(x) for x in c.execute("""SELECT h.id FROM hr_leave_requests h WHERE
          (SELECT COUNT(*) FROM hr_leave_events e WHERE e.company_id=h.company_id AND e.request_id=h.id)<>h.revision+1
          OR NOT EXISTS(SELECT 1 FROM hr_leave_events e WHERE e.company_id=h.company_id AND e.request_id=h.id AND e.revision=h.revision AND e.state=h.state)
          OR NOT EXISTS(SELECT 1 FROM hr_leave_events e WHERE e.company_id=h.company_id AND e.request_id=h.id AND e.revision=0 AND e.state='pending')
          OR h.days<>CAST(julianday(h.end_date)-julianday(h.start_date)+1 AS INTEGER)
          OR h.year<>CAST(substr(h.start_date,1,4) AS INTEGER) OR h.year<>CAST(substr(h.end_date,1,4) AS INTEGER)""")]
        results['hr_leave_overlap']=[dict(x) for x in c.execute("""SELECT a.id,b.id conflicting_id FROM hr_leave_requests a JOIN hr_leave_requests b
          ON a.company_id=b.company_id AND a.worker_id=b.worker_id AND a.id<b.id
          WHERE a.state='approved' AND b.state='approved' AND a.start_date<=b.end_date AND b.start_date<=a.end_date""")]
        results['hr_leave_balance']=[dict(x) for x in c.execute("""SELECT h.company_id,h.worker_id,h.year FROM hr_leave_requests h
          LEFT JOIN hr_leave_allowances a ON a.company_id=h.company_id AND a.worker_id=h.worker_id AND a.year=h.year
          WHERE h.state='approved' AND h.kind='vacation' GROUP BY h.company_id,h.worker_id,h.year
          HAVING SUM(h.days)>COALESCE(MAX(a.days),0)""")]
        results['hr_shift_scope']=[dict(x) for x in c.execute("""SELECT s.id FROM hr_shifts s LEFT JOIN centers z ON z.company_id=s.company_id AND z.id=s.center_id
          WHERE z.id IS NULL OR (s.state='planned' AND (s.revision<>0 OR s.cancelled_by IS NOT NULL OR s.cancelled_at IS NOT NULL))
          OR (s.state='cancelled' AND (s.revision<>1 OR s.cancelled_by IS NULL OR s.cancelled_at IS NULL))""")]
        results['hr_calendar_scope']=[dict(x) for x in c.execute("""SELECT d.company_id,d.center_id,d.day FROM hr_calendar_days d LEFT JOIN centers z
          ON z.company_id=d.company_id AND z.id=d.center_id WHERE z.id IS NULL""")]
        results['hr_shift_overlap']=[dict(x) for x in c.execute("""SELECT a.id,b.id conflicting_id FROM hr_shifts a JOIN hr_shifts b
          ON a.company_id=b.company_id AND a.worker_id=b.worker_id AND a.day=b.day AND a.id<b.id
          WHERE a.state='planned' AND b.state='planned' AND a.start_min<b.end_min AND b.start_min<a.end_min""")]
        results['hr_shift_closed']=[dict(x) for x in c.execute("""SELECT s.id FROM hr_shifts s JOIN hr_calendar_days d
          ON d.company_id=s.company_id AND d.center_id=s.center_id AND d.day=s.day
          WHERE s.state='planned' AND d.closed=1""")]
        results['hr_shift_leave']=[dict(x) for x in c.execute("""SELECT s.id,h.id leave_id FROM hr_shifts s JOIN hr_leave_requests h
          ON h.company_id=s.company_id AND h.worker_id=s.worker_id AND s.day BETWEEN h.start_date AND h.end_date
          WHERE s.state='planned' AND h.state='approved'""")]
        from hr_attendance import NEXT
        from datetime import datetime,timezone
        results['hr_attendance_sequence']=[]
        prev={}
        for e in c.execute('SELECT * FROM hr_attendance_events ORDER BY company_id,worker_id,ordinal'):
            key=(e['company_id'],e['worker_id'])
            old=prev.get(key)
            try:
                stamp=datetime.fromisoformat(e['occurred'])
                if stamp.utcoffset()!=timezone.utc.utcoffset(None):raise ValueError()
                if e['ordinal']!=(old['ordinal']+1 if old else 1) or e['kind'] not in NEXT[old['kind'] if old else 'out']:raise ValueError()
                if old and (e['occurred']<old['occurred'] or (e['kind']!='in' and e['center_id']!=old['center_id'])):raise ValueError()
                if not c.execute('SELECT 1 FROM centers WHERE company_id=? AND id=?',(e['company_id'],e['center_id'])).fetchone():raise ValueError()
            except (ValueError,TypeError,KeyError):
                results['hr_attendance_sequence'].append({'event_id':e['id']})
            prev[key]=e
        results['hr_portal_identity']=[dict(x) for x in c.execute("""SELECT a.company_id,a.worker_id FROM hr_portal_accounts a JOIN users u ON u.id=a.actor_id
          WHERE u.platform<>0 OR EXISTS(SELECT 1 FROM memberships m WHERE m.user_id=a.actor_id) OR EXISTS(SELECT 1 FROM sessions s WHERE s.user_id=a.actor_id)""")]
        results['hr_portal_punch_scope']=[dict(x) for x in c.execute("""SELECT e.id FROM hr_attendance_events e
          WHERE e.source='worker' AND NOT EXISTS(SELECT 1 FROM hr_portal_accounts a WHERE a.company_id=e.company_id AND a.worker_id=e.worker_id AND a.actor_id=e.actor)""")]
        results['hr_correction_scope']=[dict(x) for x in c.execute("""SELECT r.id FROM hr_correction_requests r
          LEFT JOIN hr_attendance_events e ON e.id=r.event_id AND e.company_id=r.company_id AND e.worker_id=r.worker_id
          LEFT JOIN hr_portal_accounts a ON a.company_id=r.company_id AND a.worker_id=r.worker_id AND a.actor_id=r.created_by
          WHERE e.id IS NULL OR a.actor_id IS NULL
          OR (r.state='pending' AND (r.revision<>0 OR r.reviewed_by IS NOT NULL OR r.reviewed_at IS NOT NULL))
          OR (r.state<>'pending' AND (r.revision<>1 OR r.reviewed_by IS NULL OR r.reviewed_at IS NULL))""")]
        results['hr_applied_correction_scope']=[dict(x) for x in c.execute("""SELECT a.id FROM hr_applied_corrections a
          LEFT JOIN hr_correction_requests r ON r.id=a.request_id AND r.company_id=a.company_id AND r.worker_id=a.worker_id AND r.event_id=a.event_id
          LEFT JOIN hr_attendance_events e ON e.id=a.event_id AND e.company_id=a.company_id AND e.worker_id=a.worker_id
          WHERE r.id IS NULL OR e.id IS NULL OR r.state<>'accepted_for_review' OR r.proposed_at<>a.effective_at""")]
        results['hr_effective_chronology']=[dict(x) for x in c.execute("""SELECT id FROM (
          SELECT id,effective_at,LAG(effective_at) OVER(PARTITION BY company_id,worker_id ORDER BY ordinal) previous
          FROM hr_effective_attendance) WHERE effective_at<previous""")]
        results['hr_qr_scope']=[dict(x) for x in c.execute("""SELECT r.event_id FROM hr_qr_redemptions r
          JOIN hr_qr_challenges q ON q.id=r.challenge_id JOIN hr_qr_terminals t ON t.id=q.terminal_id
          JOIN hr_attendance_events e ON e.id=r.event_id WHERE e.company_id<>t.company_id OR e.center_id<>t.center_id
          OR e.worker_id<>r.worker_id OR e.source<>'worker'""")]
        results['hr_qr_terminal_scope']=[dict(x) for x in c.execute("""SELECT t.id FROM hr_qr_terminals t LEFT JOIN centers z
          ON z.id=t.center_id AND z.company_id=t.company_id WHERE z.id IS NULL""")]
        results['hr_document_structure']=[dict(x) for x in c.execute("""SELECT d.id FROM hr_documents d LEFT JOIN hr_document_versions v
          ON v.company_id=d.company_id AND v.worker_id=d.worker_id AND v.document_id=d.id GROUP BY d.id
          HAVING COUNT(v.version)=0 OR MIN(v.version)<>1 OR MAX(v.version)<>COUNT(v.version)""")]
        results['hr_document_publication_sequence']=[dict(x) for x in c.execute("""SELECT document_id FROM hr_document_publications
          GROUP BY company_id,worker_id,document_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        results['hr_document_key_marker']=[dict(x) for x in c.execute("""SELECT 1 missing FROM hr_document_versions
          WHERE NOT EXISTS(SELECT 1 FROM hr_private_key_check WHERE id=1) LIMIT 1""")]
        results['hr_mfa_key_marker']=[dict(x) for x in c.execute("""SELECT 1 missing FROM hr_portal_mfa
          WHERE NOT EXISTS(SELECT 1 FROM hr_private_key_check WHERE id=1) LIMIT 1""")]
        results['hr_mfa_state']=[dict(x) for x in c.execute("""SELECT company_id,worker_id FROM hr_portal_mfa
          WHERE (enabled=1 AND (last_step<0 OR pending_until<>0)) OR (enabled=0 AND (last_step<>-1 OR pending_until<=0))""")]
        import hashlib
        results['hr_period_digest']=[]
        for x in c.execute("SELECT company_id,month,revision,snapshot,digest FROM hr_period_events WHERE state='closed'"):
            if not x['snapshot'] or hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:
                results['hr_period_digest'].append({'company_id':x['company_id'],'month':x['month'],'revision':x['revision']})
        results['hr_period_sequence']=[dict(x) for x in c.execute("""SELECT company_id,month,revision FROM
          (SELECT company_id,month,revision,state,ROW_NUMBER() OVER(PARTITION BY company_id,month ORDER BY revision) expected,
          LAG(state) OVER(PARTITION BY company_id,month ORDER BY revision) previous FROM hr_period_events)
          WHERE revision<>expected OR state=COALESCE(previous,'reopened')""")]
        results['hr_period_zone']=[dict(x) for x in c.execute("""SELECT company_id FROM hr_period_events GROUP BY company_id HAVING COUNT(DISTINCT zone)>1""")]
        results['payroll_input_integrity']=[]
        for x in c.execute('SELECT * FROM payroll_drafts'):
            try:
                d=json.loads(x['input_snapshot'])
                p=c.execute('SELECT digest,state FROM hr_period_events WHERE company_id=? AND month=? AND revision=?',(x['company_id'],x['month'],x['period_revision'])).fetchone()
                h=c.execute('SELECT worker_id FROM hr_contracts WHERE company_id=? AND id=?',(x['company_id'],x['contract_id'])).fetchone()
                if hashlib.sha256(x['input_snapshot'].encode()).hexdigest()!=x['input_digest'] or not p or p['state']!='closed' or not h or h['worker_id']!=x['worker_id'] or d['worker']['id']!=x['worker_id'] or d['contract']['id']!=x['contract_id'] or d['month']!=x['month'] or d['period_revision']!=x['period_revision'] or d['period_digest']!=p['digest']:raise ValueError()
            except (ValueError,TypeError,KeyError):
                results['payroll_input_integrity'].append({'draft_id':x['id']})
        results['payroll_concept_inputs']=[]
        for x in c.execute('SELECT * FROM payroll_input_events'):
            try:
                lines=json.loads(x['snapshot'])
                d=c.execute('SELECT month FROM payroll_drafts WHERE company_id=? AND id=?',(x['company_id'],x['draft_id'])).fetchone()
                if not d or hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest'] or not isinstance(lines,list) or len(lines)>100:raise ValueError()
                seen=set()
                for v in lines:
                    p=c.execute('SELECT * FROM payroll_concepts WHERE company_id=? AND id=?',(x['company_id'],v['id'])).fetchone()
                    if not p or not p['active'] or p['effective']>d['month']+'-01' or any(v[k]!=p[k] for k in ('code','label','kind','effective')) or v['code'] in seen or type(v['amount_cents']) is not int or not 1<=v['amount_cents']<=100000000:raise ValueError()
                    seen.add(v['code'])
            except (ValueError,TypeError,KeyError):
                results['payroll_concept_inputs'].append({'draft_id':x['draft_id'],'revision':x['revision']})
        results['payroll_input_sequence']=[dict(x) for x in c.execute("""SELECT draft_id FROM payroll_input_events
          GROUP BY company_id,draft_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        results['payroll_agreement_assignment_scope']=[dict(x) for x in c.execute("""SELECT x.company_id,x.contract_id,x.effective
          FROM payroll_agreement_assignments x LEFT JOIN hr_contracts h ON h.company_id=x.company_id AND h.id=x.contract_id
          LEFT JOIN payroll_agreements a ON a.company_id=x.company_id AND a.id=x.agreement_id
          WHERE h.id IS NULL OR h.state<>'recorded' OR a.id IS NULL OR NOT EXISTS(
          SELECT 1 FROM payroll_salary_tables t WHERE t.company_id=x.company_id AND t.agreement_id=x.agreement_id
          AND t.group_code=x.group_code AND t.effective<=x.effective)""")]
        results['payroll_contribution_integrity']=[]
        for x in c.execute('SELECT * FROM payroll_contribution_simulations'):
            try:
                d=json.loads(x['snapshot'])
                inp=c.execute('SELECT digest FROM payroll_input_events WHERE company_id=? AND draft_id=? AND revision=?',(x['company_id'],x['draft_id'],x['input_revision'])).fetchone()
                h=c.execute('SELECT month FROM payroll_drafts WHERE company_id=? AND id=?',(x['company_id'],x['draft_id'])).fetchone()
                if not inp or not h or d['input_digest']!=inp['digest'] or d['input_revision']!=x['input_revision'] or d['month']!=h['month'] or d['legal_validated'] is not False or hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise ValueError()
                seen=set();bases={};worker=employer=0
                for v in d['lines']:
                    rule=c.execute('SELECT * FROM payroll_contribution_rules WHERE company_id=? AND id=?',(x['company_id'],v['id'])).fetchone()
                    if not rule or not rule['active'] or rule['profile']!=d['profile'] or rule['effective']>h['month']+'-01' or any(v[k]!=rule[k] for k in ('profile','code','label','effective','base_code','min_cents','max_cents','worker_ppm','employer_ppm','active','source')) or v['code'] in seen:raise ValueError()
                    b=v['base_cents']
                    if type(b) is not int or not rule['min_cents']<=b<=rule['max_cents'] or bases.setdefault(v['base_code'],b)!=b:raise ValueError()
                    w=(b*rule['worker_ppm']+500000)//1000000;e=(b*rule['employer_ppm']+500000)//1000000
                    if v['worker_cents']!=w or v['employer_cents']!=e:raise ValueError()
                    worker+=w;employer+=e;seen.add(v['code'])
                if not seen or len(seen)>100 or d['worker_cents']!=worker or d['employer_cents']!=employer:raise ValueError()
            except (ValueError,TypeError,KeyError):
                results['payroll_contribution_integrity'].append({'draft_id':x['draft_id'],'revision':x['revision']})
        results['payroll_contribution_sequence']=[dict(x) for x in c.execute("""SELECT draft_id FROM payroll_contribution_simulations
          GROUP BY company_id,draft_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        results['payroll_withholding_integrity']=[]
        from datetime import date
        for x in c.execute('SELECT * FROM payroll_withholding_simulations'):
            try:
                d=json.loads(x['snapshot'])
                inp=c.execute('SELECT digest FROM payroll_input_events WHERE company_id=? AND draft_id=? AND revision=?',(x['company_id'],x['draft_id'],x['input_revision'])).fetchone()
                h=c.execute('SELECT month FROM payroll_drafts WHERE company_id=? AND id=?',(x['company_id'],x['draft_id'])).fetchone()
                payment=date.fromisoformat(d['payment_date']);b=d['base_cents'];rate=d['rate_bp']
                if not inp or not h or d['input_digest']!=inp['digest'] or d['input_revision']!=x['input_revision'] or d['month']!=h['month'] or payment.isoformat()<h['month']+'-01' or payment.year!=d['tax_year'] or d['legal_validated'] is not False or d['method']!='manual_synthetic_half_up_v1' or type(b) is not int or not 0<=b<=1000000000 or type(rate) is not int or not 0<=rate<=10000 or d['withheld_cents']!=(b*rate+5000)//10000 or hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise ValueError()
            except (ValueError,TypeError,KeyError):
                results['payroll_withholding_integrity'].append({'draft_id':x['draft_id'],'revision':x['revision']})
        results['payroll_withholding_sequence']=[dict(x) for x in c.execute("""SELECT draft_id FROM payroll_withholding_simulations
          GROUP BY company_id,draft_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        from payroll_calculation import aggregate
        results['payroll_calculation_integrity']=[]
        for x in c.execute('SELECT * FROM payroll_calculations'):
            try:
                d=json.loads(x['snapshot']);args=(x['company_id'],x['draft_id'])
                h=c.execute('SELECT month,input_digest FROM payroll_drafts WHERE company_id=? AND id=?',args).fetchone()
                sources={}
                for name,table in [('input','payroll_input_events'),('contribution','payroll_contribution_simulations'),('withholding','payroll_withholding_simulations')]:
                    rev=x[name+'_revision']
                    r=c.execute('SELECT * FROM '+table+' WHERE company_id=? AND draft_id=? AND revision=?',(*args,rev)).fetchone()
                    if not r or d['sources'][name+'_revision']!=rev or d[name+'_digest']!=r['digest']:raise ValueError()
                    if name!='input' and r['input_revision']!=x['input_revision']:raise ValueError()
                    sources[name]=json.loads(r['snapshot'])
                if not h or d['month']!=h['month'] or d['draft_digest']!=h['input_digest'] or d['legal_validated'] is not False or d['confirm_no_double_count'] is not True or d['method']!='synthetic_aggregation_v1' or d['totals']!=aggregate(sources['input'],sources['contribution'],sources['withholding']) or hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise ValueError()
            except (ValueError,TypeError,KeyError):
                results['payroll_calculation_integrity'].append({'draft_id':x['draft_id'],'revision':x['revision']})
        results['payroll_calculation_sequence']=[dict(x) for x in c.execute("""SELECT draft_id FROM payroll_calculations GROUP BY company_id,draft_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        from payroll_adjustments import estimate
        results['payroll_adjustment_integrity']=[]
        for x in c.execute('SELECT * FROM payroll_adjustment_estimates'):
            try:
                d=json.loads(x['snapshot'])
                h=c.execute('SELECT month,input_digest FROM payroll_drafts WHERE company_id=? AND id=?',(x['company_id'],x['draft_id'])).fetchone()
                if not h or d['month']!=h['month'] or d['draft_digest']!=h['input_digest'] or d['legal_validated'] is not False or d['included_in_payroll'] is not False or d['method']!='manual_calendar_days_half_away_v1' or hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise ValueError()
                if not isinstance(d['items'],list) or len(d['items'])>60:raise ValueError()
                seen=set()
                for v in d['items']:
                    if estimate({k:z for k,z in v.items() if k not in ('period_days','amount_cents')},h['month'])!=v:raise ValueError()
                    k=(v['kind'],v['start'],v['end']) if v['kind']=='extra' else (v['kind'],v['origin_month'])
                    if k in seen:raise ValueError()
                    seen.add(k)
                if d['extra_cents']!=sum(v['amount_cents'] for v in d['items'] if v['kind']=='extra') or d['arrears_cents']!=sum(v['amount_cents'] for v in d['items'] if v['kind']=='arrears'):raise ValueError()
            except Exception:
                results['payroll_adjustment_integrity'].append({'draft_id':x['draft_id'],'revision':x['revision']})
        results['payroll_adjustment_sequence']=[dict(x) for x in c.execute("""SELECT draft_id FROM payroll_adjustment_estimates GROUP BY company_id,draft_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        from payroll_incidents import build
        results['payroll_incident_integrity']=[]
        for x in c.execute('SELECT * FROM payroll_incident_estimates'):
            try:
                d=json.loads(x['snapshot'])
                h=c.execute('SELECT month,input_digest FROM payroll_drafts WHERE company_id=? AND id=?',(x['company_id'],x['draft_id'])).fetchone()
                if not h or hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise ValueError()
                clean=[{**{k:v[k] for k in ('kind','start','end','daily_base_cents')},'bands':[{k:b[k] for k in ('first','last','benefit_bp','supplement_bp')} for b in v['bands']]} for v in d['items']]
                if d!=build(clean,h['month'],h['input_digest']):raise ValueError()
            except Exception:
                results['payroll_incident_integrity'].append({'draft_id':x['draft_id'],'revision':x['revision']})
        results['payroll_incident_sequence']=[dict(x) for x in c.execute("""SELECT draft_id FROM payroll_incident_estimates GROUP BY company_id,draft_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        from payroll_settlements import build as settlement_build
        results['payroll_settlement_integrity']=[]
        for x in c.execute('SELECT * FROM payroll_settlement_estimates'):
            try:
                d=json.loads(x['snapshot'])
                h=c.execute('SELECT month,input_digest,contract_id FROM payroll_drafts WHERE company_id=? AND id=?',(x['company_id'],x['draft_id'])).fetchone()
                z=c.execute("SELECT ordinal,effective FROM hr_contract_changes WHERE company_id=? AND contract_id=? AND ordinal=? AND kind='termination' AND terminated=1",(x['company_id'],x['contract_id'],x['termination_ordinal'])).fetchone()
                if not h or not z or h['contract_id']!=x['contract_id'] or z['effective'][:7]!=h['month'] or hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise ValueError()
                if d!=settlement_build(d['inputs'],h['month'],h['input_digest'],h['contract_id'],dict(z)):raise ValueError()
            except Exception:
                results['payroll_settlement_integrity'].append({'draft_id':x['draft_id'],'revision':x['revision']})
        results['payroll_settlement_sequence']=[dict(x) for x in c.execute("""SELECT draft_id FROM payroll_settlement_estimates GROUP BY company_id,draft_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        from payroll_accounting import build as payroll_accounting_build, build_detailed, historical_items
        results['payroll_accounting_integrity']=[]
        for x in c.execute('SELECT * FROM payroll_accounting_proposals'):
            try:
                d=json.loads(x['snapshot'])
                h=c.execute('SELECT month FROM payroll_drafts WHERE company_id=? AND id=?',(x['company_id'],x['draft_id'])).fetchone()
                calc=c.execute('SELECT * FROM payroll_calculations WHERE company_id=? AND draft_id=? AND revision=?',(x['company_id'],x['draft_id'],x['calculation_revision'])).fetchone()
                if not h or not calc or hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest'] or d['month']!=h['month'] or d['calculation_revision']!=x['calculation_revision'] or d['calculation_digest']!=calc['digest'] or d['posted'] is not False or d['legal_validated'] is not False or d['confirm_mapping'] is not True or d['method'] not in ('synthetic_accounting_v1','synthetic_accounting_v2'):raise ValueError()
                accounts={}
                for v in d['lines']:
                    a=c.execute('SELECT code,revision FROM accounting_accounts WHERE company_id=? AND id=?',(x['company_id'],v['account_id'])).fetchone()
                    if not a or a['code']!=v['account_code'] or not 0<=v['account_revision']<=a['revision'] or v['role'] in accounts:raise ValueError()
                    accounts[v['role']]={'id':v['account_id'],'code':v['account_code'],'name':v['account_name'],'revision':v['account_revision']}
                expected=(build_detailed(historical_items(c,x['company_id'],x['draft_id'],calc,json.loads(calc['snapshot'])),accounts) if d['method']=='synthetic_accounting_v2' else payroll_accounting_build(json.loads(calc['snapshot'])['totals'],accounts))
                if any(d[k]!=expected[k] for k in expected):raise ValueError()
            except Exception:
                results['payroll_accounting_integrity'].append({'draft_id':x['draft_id'],'revision':x['revision']})
        results['payroll_accounting_sequence']=[dict(x) for x in c.execute("""SELECT draft_id FROM payroll_accounting_proposals GROUP BY company_id,draft_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        results['payroll_approval_integrity']=[]
        from payroll_approval import verified as approval_verified
        for e in c.execute('SELECT * FROM payroll_approval_events ORDER BY company_id,draft_id,revision'):
            try:
                co,i,rev=e['company_id'],e['draft_id'],e['revision']
                data=approval_verified(e)
                h=c.execute('SELECT * FROM payroll_drafts WHERE company_id=? AND id=?',(co,i)).fetchone()
                calc=c.execute('SELECT * FROM payroll_calculations WHERE company_id=? AND draft_id=? AND revision=?',(co,i,e['calculation_revision'])).fetchone()
                proposal=c.execute('SELECT * FROM payroll_accounting_proposals WHERE company_id=? AND draft_id=? AND revision=?',(co,i,e['proposal_revision'])).fetchone()
                prev=c.execute('SELECT * FROM payroll_approval_events WHERE company_id=? AND draft_id=? AND revision=?',(co,i,rev-1)).fetchone()
                if not h or not calc or not proposal or not 1<=len(e['reason'].strip())<=500:raise ValueError()
                pd=json.loads(proposal['snapshot']);cd=json.loads(calc['snapshot'])
                expected={'calculation_revision':calc['revision'],'calculation_digest':calc['digest'],'calculation_actor':calc['actor'],
                    'proposal_revision':proposal['revision'],'proposal_digest':proposal['digest'],'proposal_actor':proposal['actor'],
                    'draft_digest':h['input_digest'],'period_revision':h['period_revision'],'month':h['month'],
                    'totals':cd['totals'],'legal_validated':False,'posted':False}
                if data!=expected or pd['method']!='synthetic_accounting_v2' or pd['calculation_digest']!=calc['digest'] or proposal['calculation_revision']!=calc['revision']:raise ValueError()
                if e['state']=='pending':
                    if e['actor']!=e['submitter'] or (rev>1 and (not prev or prev['state']!='returned')):raise ValueError()
                else:
                    if not prev or e['actor']==e['submitter'] or prev['submitter']!=e['submitter'] or prev['snapshot']!=e['snapshot']:raise ValueError()
                    if e['state'] not in {'pending':('approved','returned'),'approved':('closed','returned')}.get(prev['state'],()):raise ValueError()
                    if e['state'] in ('approved','closed') and e['actor'] in (calc['actor'],proposal['actor']):raise ValueError()
            except Exception:
                results['payroll_approval_integrity'].append({'draft_id':e['draft_id'],'revision':e['revision']})
        results['payroll_approval_sequence']=[dict(x) for x in c.execute("""SELECT draft_id FROM payroll_approval_events GROUP BY company_id,draft_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        from payroll_remittances import verify_batch
        results['payroll_remittance_integrity']=[]
        for b in c.execute('SELECT * FROM payroll_remittances'):
            try:
                d=verify_batch(c,b)
                for v in d['items']:
                    e=c.execute('SELECT * FROM payroll_approval_events WHERE company_id=? AND draft_id=? AND revision=?',(b['company_id'],v['draft_id'],v['approval_revision'])).fetchone()
                    if not e or e['state']!='closed' or e['digest']!=v['approval_digest'] or approval_verified(e)['totals']['net_cents']!=v['amount_cents']:raise ValueError()
                events=list(c.execute('SELECT * FROM payroll_remittance_events WHERE company_id=? AND batch_id=? ORDER BY revision',(b['company_id'],b['id'])))
                if [e['revision'] for e in events]!=list(range(1,len(events)+1)) or [e['state'] for e in events] not in ([],['authorized'],['cancelled'],['authorized','cancelled']):raise ValueError()
                if any(e['state']=='authorized' and e['actor']==b['actor'] for e in events):raise ValueError()
            except Exception:
                results['payroll_remittance_integrity'].append({'batch_id':b['id']})
        results['payroll_remittance_duplicates']=[dict(x) for x in c.execute("""SELECT company_id,draft_id FROM payroll_remittance_items i WHERE NOT EXISTS(SELECT 1 FROM payroll_remittance_events e WHERE e.batch_id=i.batch_id AND e.state='cancelled') GROUP BY company_id,draft_id HAVING COUNT(*)>1""")]
        from payroll_exchange import verified as exchange_verified
        results['payroll_exchange_integrity']=[]
        for b in c.execute('SELECT * FROM payroll_exchange_packages'):
            try:
                d=exchange_verified(b)
                for v in d['items']:
                    e=c.execute('SELECT * FROM payroll_approval_events WHERE company_id=? AND draft_id=? AND revision=?',(b['company_id'],v['draft_id'],v['approval_revision'])).fetchone()
                    if not e or e['state']!='closed' or e['digest']!=v['approval_digest'] or e['calculation_revision']!=v['calculation_revision']:raise ValueError()
                    if not d['start']<=v['month']<=d['end']:raise ValueError()
            except Exception:
                results['payroll_exchange_integrity'].append({'package_id':b['id']})
        from management_budgets import verified as budget_verified
        from management_budget_core import direction
        results['management_budget_integrity']=[]
        for b in c.execute('SELECT * FROM management_budgets'):
            prev=None
            try:
                co,year,i=b['company_id'],b['year_id'],b['id']
                events=c.execute('SELECT * FROM management_budget_revisions WHERE company_id=? AND budget_id=? ORDER BY revision',(co,i)).fetchall()
                if not events:raise ValueError()
                for rev,v in enumerate(events,1):
                    x=budget_verified(v)
                    if x['year_id']!=year or v['revision']!=rev or not 1<=len(x['items'])<=5000 or not 1<=len(v['reason'].strip())<=500:raise ValueError()
                    if v['state']=='approved' and (not prev or prev['state']!='draft' or prev['actor']==v['actor'] or prev['snapshot']!=v['snapshot']):raise ValueError()
                    seen=set()
                    for item in x['items']:
                        if set(item)!={'period_id','account_id','center_id','planned_cents'} or any(type(item[k]) is not int for k in ('period_id','account_id','planned_cents')) or not 0<=item['planned_cents']<=10**12:raise ValueError()
                        p,a,z=item['period_id'],item['account_id'],item['center_id']
                        if (p,a,z) in seen:raise ValueError()
                        seen.add((p,a,z))
                        if not c.execute('SELECT 1 FROM accounting_periods WHERE company_id=? AND year_id=? AND id=?',(co,year,p)).fetchone():raise ValueError()
                        acc=c.execute('SELECT code FROM accounting_accounts WHERE company_id=? AND id=?',(co,a)).fetchone()
                        if not acc:raise ValueError()
                        direction(acc['code'])
                        if z is not None and (type(z) is not int or not c.execute('SELECT 1 FROM centers WHERE company_id=? AND id=?',(co,z)).fetchone()):raise ValueError()
                    prev=v
            except Exception:
                results['management_budget_integrity'].append({'budget_id':b['id']})
        from management_analytics import verified as analytic_verified,source as analytic_source,get_dimension
        results['analytic_integrity']=[]
        for v in c.execute('SELECT * FROM analytic_allocations ORDER BY id'):
            try:
                get_dimension(c,v['company_id'],v['dimension_id'])
                l,j=analytic_source(c,v['company_id'],v['line_id'])
                analytic_verified(c,v,l,j)
            except Exception:
                results['analytic_integrity'].append({'event_id':v['id']})
        results['analytic_sequence']=[dict(x) for x in c.execute("""SELECT company_id,dimension_id,line_id FROM analytic_allocations
            GROUP BY company_id,dimension_id,line_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        from management_allocations import verified as rule_verified,verify_batch as rule_batch_verified
        results['analytic_rule_integrity']=[]
        for r in c.execute('SELECT * FROM analytic_rules'):
            try:
                rule_verified(c,r)
                a=c.execute('SELECT actor FROM analytic_rule_approvals WHERE company_id=? AND rule_id=?',(r['company_id'],r['id'])).fetchone()
                if a and a['actor']==r['actor']:raise ValueError()
            except Exception:
                results['analytic_rule_integrity'].append({'rule_id':r['id']})
        results['analytic_rule_sequence']=[dict(x) for x in c.execute("""SELECT company_id,dimension_id,code FROM analytic_rules
            GROUP BY company_id,dimension_id,code HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)""")]
        results['analytic_rule_batch_integrity']=[]
        for b in c.execute('SELECT * FROM analytic_rule_batches'):
            try:rule_batch_verified(c,b)
            except Exception:results['analytic_rule_batch_integrity'].append({'batch_id':b['id']})
        from management_projects import verified as project_verified
        results['project_budget_integrity']=[]
        prev={}
        for v in c.execute('SELECT * FROM project_budget_events ORDER BY company_id,year_id,dimension_id,value_id,revision'):
            key=tuple(v[k] for k in ('company_id','year_id','dimension_id','value_id'))
            p=prev.get(key)
            try:
                project_verified(c,v)
                if v['revision']!=(p['revision']+1 if p else 1):raise ValueError()
                if v['state']=='approved' and (not p or p['state']!='draft' or p['actor']==v['actor'] or p['snapshot']!=v['snapshot']):raise ValueError()
                if not 1<=len(v['reason'].strip())<=500:raise ValueError()
            except Exception:
                results['project_budget_integrity'].append({'scope':list(key),'revision':v['revision']})
            prev[key]=v
        from management_kpis import verified as kpi_verified
        results['management_kpi_integrity']=[]
        prev={}
        for v in c.execute('SELECT * FROM management_kpi_goals ORDER BY company_id,metric,start_date,end_date,revision'):
            key=tuple(v[k] for k in ('company_id','metric','start_date','end_date'))
            try:
                kpi_verified(v)
                if v['revision']!=prev.get(key,0)+1 or not 1<=len(v['reason'].strip())<=500:raise ValueError()
            except Exception:
                results['management_kpi_integrity'].append({'scope':list(key),'revision':v['revision']})
            prev[key]=v['revision']
        results['crm_prospect_integrity']=[]
        for p in c.execute('SELECT * FROM crm_prospects ORDER BY id'):
            try:
                events=c.execute('SELECT * FROM crm_prospect_events WHERE company_id=? AND prospect_id=? ORDER BY revision',(p['company_id'],p['id'])).fetchall()
                if not events or len(events)!=p['revision'] or events[-1]['state']!=p['state']:raise ValueError()
                if events[0]['action']!='create' or events[0]['state']!='nuevo' or events[0]['actor']!=p['created_by']:raise ValueError()
                from crm_prospects import TRANSITIONS
                for n,e in enumerate(events,1):
                    if e['revision']!=n:raise ValueError()
                    if n>1:
                        old=events[n-2]['state']
                        if e['action']=='edit':
                            if e['state'] not in TRANSITIONS.get(old,()):raise ValueError()
                        elif e['action'] in ('convert_new','convert_existing'):
                            if old!='cualificado' or e['state']!='convertido' or n!=len(events):raise ValueError()
                        else:raise ValueError()
                if p['state']=='convertido' and not c.execute("SELECT 1 FROM contacts WHERE company_id=? AND id=? AND kind='cliente'",(p['company_id'],p['contact_id'])).fetchone():raise ValueError()
            except Exception:
                results['crm_prospect_integrity'].append({'prospect_id':p['id']})
        from crm_opportunities import normalize as opportunity_normalize,FIELDS as opportunity_fields,OPEN as opportunity_open
        results['crm_opportunity_integrity']=[]
        for h in c.execute('SELECT * FROM crm_opportunities ORDER BY id'):
            try:
                co,i=h['company_id'],h['id']
                events=c.execute('SELECT * FROM crm_opportunity_events WHERE company_id=? AND opportunity_id=? ORDER BY revision',(co,i)).fetchall()
                if not events or events[0]['stage']!='deteccion' or events[0]['actor']!=h['created_by']:raise ValueError()
                if (h['prospect_id'] is None)==(h['contact_id'] is None):raise ValueError()
                if h['prospect_id'] is not None:
                    p=c.execute('SELECT contact_id,state FROM crm_prospects WHERE company_id=? AND id=?',(co,h['prospect_id'])).fetchone()
                    if not p:raise ValueError()
                    contact=p['contact_id']
                else:contact=h['contact_id']
                if contact is not None and not c.execute("SELECT 1 FROM contacts WHERE company_id=? AND id=? AND kind='cliente'",(co,contact)).fetchone():raise ValueError()
                for n,e in enumerate(events,1):
                    x={k:e[k] for k in opportunity_fields}
                    if e['revision']!=n or opportunity_normalize(x)!=x:raise ValueError()
                    if e['stage'] in opportunity_open:
                        if e['closed_date'] is not None:raise ValueError()
                    else:
                        from datetime import date
                        if n!=len(events) or not e['closed_date'] or date.fromisoformat(e['closed_date']).isoformat()!=e['closed_date']:raise ValueError()
                        if e['stage']=='ganada' and contact is None:raise ValueError()
            except Exception:
                results['crm_opportunity_integrity'].append({'opportunity_id':h['id']})
        from crm_integrity import checks as crm_checks
        results.update(crm_checks(c))
        return {'schema':c.execute('PRAGMA user_version').fetchone()[0],'ok':integrity==['ok'] and not fk and not any(results.values()),'integrity':integrity,'foreign_keys':fk,'checks':results}

if __name__=='__main__':
    p=argparse.ArgumentParser(description='Comprobación de integridad sin modificar datos');p.add_argument('database',type=Path);args=p.parse_args()
    if not args.database.is_file():p.error('Base de datos no encontrada')
    report=inspect(args.database);print(json.dumps(report,ensure_ascii=False,indent=2));raise SystemExit(0 if report['ok'] else 1)
