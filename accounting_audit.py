"""Accounting beta audit: tenant-scoped structural checks and operational readiness."""
import json,re,time
from fastapi import Request,HTTPException
from accounting_journal import fingerprint
from accounting_bridge import digest
from accounting_assets import schedule
from accounting_adjustments import plan_schedule

def register_accounting_audit(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        # SQL NULL is not false in a CHECK or a WHEN. Require every posting field explicitly.
        c.execute("""CREATE TRIGGER IF NOT EXISTS journal_beta_post_guard BEFORE UPDATE ON journal_entries
          WHEN NEW.status='contabilizado' AND (NEW.number IS NULL OR typeof(NEW.number)<>'integer' OR NEW.number<1
          OR NEW.post_key IS NULL OR length(NEW.post_key)<1 OR NEW.posted_hash IS NULL OR length(NEW.posted_hash)<>64
          OR NEW.posted_hash GLOB '*[^0-9A-F]*' OR NEW.posted_at IS NULL OR NEW.posted_by IS NULL
          OR (SELECT COUNT(*) FROM journal_lines WHERE entry_id=NEW.id)>100
          OR (SELECT MIN(ordinal) FROM journal_lines WHERE entry_id=NEW.id)<>1
          OR (SELECT MAX(ordinal) FROM journal_lines WHERE entry_id=NEW.id)<>(SELECT COUNT(*) FROM journal_lines WHERE entry_id=NEW.id))
          BEGIN SELECT RAISE(ABORT,'Metadatos o partidas de contabilización inválidos'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS journal_beta_draft_guard BEFORE UPDATE ON journal_entries
          WHEN NEW.status<>'contabilizado' AND (NEW.post_key IS NOT NULL OR EXISTS(SELECT 1 FROM journal_lines WHERE entry_id=NEW.id))
          BEGIN SELECT RAISE(ABORT,'Un borrador o descarte no puede contener partidas definitivas'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS journal_beta_integer_line BEFORE INSERT ON journal_lines
          WHEN typeof(NEW.debit)<>'integer' OR typeof(NEW.credit)<>'integer' OR NEW.debit>1000000000000 OR NEW.credit>1000000000000
          OR typeof(NEW.ordinal)<>'integer' OR NEW.ordinal NOT BETWEEN 1 AND 100
          BEGIN SELECT RAISE(ABORT,'Importes en céntimos enteros y ordinal válido obligatorios'); END""")
        for action in ('INSERT','UPDATE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS product_account_beta_{action.lower()} BEFORE {action} ON accounting_product_links
              WHEN NOT EXISTS(SELECT 1 FROM products p WHERE p.id=NEW.product_id AND p.company_id=NEW.company_id)
              OR (NEW.sale_account_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM accounting_accounts a WHERE a.id=NEW.sale_account_id AND a.company_id=NEW.company_id AND substr(a.code,1,2)='70'))
              OR (NEW.purchase_account_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM accounting_accounts a WHERE a.id=NEW.purchase_account_id AND a.company_id=NEW.company_id AND (substr(a.code,1,2) IN ('60','62') OR substr(a.code,1,1)='2')))
              BEGIN SELECT RAISE(ABORT,'Asignación contable de artículo inválida'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS external_doc_beta_origin BEFORE INSERT ON accounting_external_documents
          WHEN (NEW.preparation_id IS NOT NULL AND (NEW.direction<>'venta' OR NOT EXISTS(SELECT 1 FROM invoice_preparations p WHERE p.id=NEW.preparation_id AND p.company_id=NEW.company_id)))
          OR (NEW.purchase_order_id IS NOT NULL AND (NEW.direction<>'compra' OR NOT EXISTS(SELECT 1 FROM purchase_orders p WHERE p.id=NEW.purchase_order_id AND p.company_id=NEW.company_id)))
          BEGIN SELECT RAISE(ABORT,'Origen comercial de otra empresa o dirección inválida'); END""")
        c.execute('PRAGMA user_version=48')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/accounting/audit',report,methods=['GET'])

CHECKS={
 'asientos_metadatos':"""SELECT j.id FROM journal_entries j WHERE j.company_id=? AND
  ((j.status='contabilizado' AND (j.number IS NULL OR typeof(j.number)<>'integer' OR j.number<1 OR j.post_key IS NULL OR length(j.post_key)<1 OR j.posted_hash IS NULL OR length(j.posted_hash)<>64 OR j.posted_hash GLOB '*[^0-9A-F]*' OR j.posted_at IS NULL OR j.posted_by IS NULL))
  OR (j.status<>'contabilizado' AND (j.number IS NOT NULL OR j.post_key IS NOT NULL OR j.posted_hash IS NOT NULL OR j.posted_at IS NOT NULL OR j.posted_by IS NOT NULL OR EXISTS(SELECT 1 FROM journal_lines l WHERE l.entry_id=j.id))))""",
 'partidas_importes':"""SELECT l.id FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE j.company_id=? AND (typeof(l.debit)<>'integer' OR typeof(l.credit)<>'integer' OR l.debit>1000000000000 OR l.credit>1000000000000 OR typeof(l.ordinal)<>'integer' OR l.ordinal NOT BETWEEN 1 AND 100)""",
 'cuentas_jerarquia':"""SELECT a.id FROM accounting_accounts a LEFT JOIN accounting_accounts p ON p.id=a.parent_id WHERE a.company_id=? AND ((length(a.code)=3 AND a.parent_id IS NOT NULL) OR (length(a.code)>3 AND (p.id IS NULL OR p.company_id<>a.company_id OR p.code<>substr(a.code,1,3) OR p.parent_id IS NOT NULL OR (a.active=1 AND p.active=0))))""",
 'numeracion':"""SELECT year_id id FROM journal_entries WHERE company_id=? AND status='contabilizado' GROUP BY year_id HAVING COUNT(number)<>COUNT(*) OR MIN(number)<>1 OR MAX(number)<>COUNT(*)""",
 'asiento_centro':"""SELECT j.id FROM journal_entries j LEFT JOIN centers z ON z.id=j.center_id WHERE j.company_id=? AND j.center_id IS NOT NULL AND (z.id IS NULL OR z.company_id<>j.company_id)""",
 'partidas_cuenta':"""SELECT l.id FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id LEFT JOIN accounting_accounts a ON a.id=l.account_id WHERE j.company_id=? AND (a.id IS NULL OR a.company_id<>j.company_id OR a.code<>l.account_code OR j.status<>'contabilizado')""",
 'asiento_periodo':"""SELECT j.id FROM journal_entries j LEFT JOIN accounting_periods p ON p.id=j.period_id WHERE j.company_id=? AND (p.id IS NULL OR p.company_id<>j.company_id OR p.year_id<>j.year_id OR j.entry_date NOT BETWEEN p.start_date AND p.end_date OR (j.status='borrador' AND p.status<>'abierto'))""",
 'terceros_cuenta':"""SELECT m.contact_id id FROM accounting_contact_links m LEFT JOIN contacts t ON t.id=m.contact_id LEFT JOIN accounting_accounts a ON a.id=m.account_id WHERE m.company_id=? AND (t.id IS NULL OR a.id IS NULL OR t.company_id<>m.company_id OR a.company_id<>m.company_id OR length(a.code)<=3 OR NOT ((t.kind='cliente' AND substr(a.code,1,3)='430') OR (t.kind='proveedor' AND substr(a.code,1,3) IN ('400','410'))))""",
 'articulos_cuenta':"""SELECT m.product_id id FROM accounting_product_links m LEFT JOIN products p ON p.id=m.product_id LEFT JOIN accounting_accounts a ON a.id=m.sale_account_id LEFT JOIN accounting_accounts b ON b.id=m.purchase_account_id WHERE m.company_id=? AND (p.id IS NULL OR p.company_id<>m.company_id OR (m.sale_account_id IS NOT NULL AND (a.id IS NULL OR a.company_id<>m.company_id OR substr(a.code,1,2)<>'70')) OR (m.purchase_account_id IS NOT NULL AND (b.id IS NULL OR b.company_id<>m.company_id OR NOT (substr(b.code,1,2) IN ('60','62') OR substr(b.code,1,1)='2'))))""",
 'documentos_vinculos':"""SELECT d.id FROM accounting_external_documents d LEFT JOIN contacts t ON t.id=d.contact_id LEFT JOIN invoice_preparations p ON p.id=d.preparation_id LEFT JOIN purchase_orders o ON o.id=d.purchase_order_id WHERE d.company_id=? AND (t.id IS NULL OR t.company_id<>d.company_id OR (d.preparation_id IS NOT NULL AND (p.id IS NULL OR p.company_id<>d.company_id OR d.direction<>'venta')) OR (d.purchase_order_id IS NOT NULL AND (o.id IS NULL OR o.company_id<>d.company_id OR d.direction<>'compra')))""",
 'documentos_asiento':"""SELECT p.document_id id FROM accounting_document_postings p LEFT JOIN accounting_external_documents d ON d.id=p.document_id LEFT JOIN journal_entries j ON j.id=p.entry_id WHERE p.company_id=? AND (d.id IS NULL OR j.id IS NULL OR d.company_id<>p.company_id OR j.company_id<>p.company_id OR j.status<>'contabilizado')""",
 'fiscal_vinculos':"""SELECT r.id FROM accounting_tax_reviews r LEFT JOIN accounting_external_documents d ON d.id=r.document_id LEFT JOIN accounting_document_postings p ON p.document_id=r.document_id AND p.company_id=r.company_id WHERE r.company_id=? AND (d.id IS NULL OR d.company_id<>r.company_id OR p.entry_id IS NULL)""",
 'fiscal_secuencia':"""SELECT document_id id FROM accounting_tax_reviews WHERE company_id=? GROUP BY document_id HAVING MIN(revision)<>1 OR MAX(revision)<>COUNT(*)"""
}

def structural(c,co):
    result={k:[x['id'] for x in c.execute(sql,(co,))] for k,sql in CHECKS.items()}
    result['asientos_contenido']=[];result['contraasientos_contenido']=[]
    for j in c.execute("SELECT * FROM journal_entries WHERE company_id=? AND status='contabilizado'",(co,)):
        ls=[dict(x) for x in c.execute('SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))]
        try:
            s=json.loads(j['draft'])
            if len(ls)<2 or len(ls)>100 or [l['ordinal'] for l in ls]!=list(range(1,len(ls)+1)) or sum(l['debit']-l['credit'] for l in ls) or fingerprint(j,ls,j['number'])!=j['posted_hash'] or any(s[k]!=j[col] for k,col in [('date','entry_date'),('year_id','year_id'),('period_id','period_id'),('description','description'),('reference','reference'),('center_id','center_id')]) or s['lines']!=[{k:l[k] for k in ('account_id','concept','debit','credit')} for l in ls]:raise ValueError()
        except (ValueError,TypeError,KeyError):
            result['asientos_contenido'].append(j['id'])
        if j['source_id'] is not None:
            original=c.execute("SELECT * FROM journal_entries WHERE id=? AND company_id=? AND status='contabilizado' AND source_id IS NULL",(j['source_id'],co)).fetchone()
            prior=[dict(l) for l in c.execute('SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['source_id'],))]
            if not original or original['center_id']!=j['center_id'] or original['entry_date']>j['entry_date'] or len(prior)!=len(ls) or any((a['account_id'],a['concept'],a['debit'],a['credit'])!=(b['account_id'],b['concept'],b['credit'],b['debit']) for a,b in zip(prior,ls)):result['contraasientos_contenido'].append(j['id'])
    result['documentos_huella']=[];result['fiscal_huella']=[];result['cierre_huella']=[]
    for d in c.execute('SELECT * FROM accounting_external_documents WHERE company_id=?',(co,)):
        try:
            s=json.loads(d['data'])
            if digest(d['data'])!=d['data_hash'] or any(s[k]!=d[k] for k in ('direction','contact_id','issuer_nif','recipient_nif','series','number','issued')):raise ValueError()
            p=c.execute('SELECT j.draft,j.company_id,j.status FROM accounting_document_postings p JOIN journal_entries j ON j.id=p.entry_id WHERE p.company_id=? AND p.document_id=?',(co,d['id'])).fetchone()
            if p and (p['company_id']!=co or p['status']!='contabilizado' or json.loads(p['draft'])!=s['journal']):raise ValueError()
        except (ValueError,TypeError,KeyError):result['documentos_huella'].append(d['id'])
    for a in c.execute('SELECT r.*,d.data_hash document_hash,j.posted_hash journal_hash FROM accounting_tax_reviews r JOIN accounting_external_documents d ON d.id=r.document_id JOIN accounting_document_postings p ON p.document_id=d.id AND p.company_id=r.company_id JOIN journal_entries j ON j.id=p.entry_id WHERE r.company_id=?',(co,)):
        try:
            s=json.loads(a['data'])
            if digest(a['data'])!=a['data_hash'] or any(s[k]!=a[k] for k in ('revision','fiscal_date','document_hash','journal_hash')):raise ValueError()
        except (ValueError,TypeError,KeyError):result['fiscal_huella'].append(a['id'])
    for a in c.execute('SELECT * FROM accounting_year_closings WHERE company_id=?',(co,)):
        try:
            s=json.loads(a['data']);p=s['proposal']
            es=[dict(e) for e in c.execute('SELECT e.kind,j.id,j.year_id,j.number,j.entry_date,j.center_id,j.posted_hash FROM accounting_year_closing_entries e JOIN journal_entries j ON j.id=e.entry_id WHERE e.closing_id=? ORDER BY j.id',(a['id'],))]
            if digest(a['data'])!=a['data_hash'] or es!=s['entries'] or (p['year_id'],p['next_year_id'],p['preclose_number'])!=(a['year_id'],a['next_year_id'],a['preclose_number']):raise ValueError()
            if not c.execute("SELECT 1 FROM accounting_years WHERE company_id=? AND id=? AND status='cerrado'",(co,a['year_id'])).fetchone():raise ValueError()
            for k,stages in p['stages'].items():
                entries=[e for e in es if e['kind']==k]
                if len(entries)!=len(stages):raise ValueError()
                for e,v in zip(entries,stages):
                    j=c.execute('SELECT draft,company_id,status FROM journal_entries WHERE id=?',(e['id'],)).fetchone()
                    if j['company_id']!=co or j['status']!='contabilizado' or json.loads(j['draft'])!=v:raise ValueError()
        except (ValueError,TypeError,KeyError):result['cierre_huella'].append(a['id'])
    result['inmovilizado_contenido']=[];result['ajustes_contenido']=[]
    for a in c.execute('SELECT * FROM fixed_assets WHERE company_id=?',(co,)):
        try:
            l=c.execute("""SELECT l.*,j.company_id,j.center_id,j.entry_date,j.posted_hash,j.status
              FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE l.id=?""",(a['acquisition_line_id'],)).fetchone()
            if not l or l['company_id']!=co or l['status']!='contabilizado' or (l['account_id'],l['debit'],l['center_id'],l['entry_date'],l['posted_hash'])!=(a['asset_account_id'],a['cost'],a['center_id'],a['acquired'],a['acquisition_hash']):raise ValueError()
            plan=schedule(a['in_service'],a['life_months'],a['cost']-a['residual']);count=0;retired=False;accumulated=0
            for n,e in enumerate(c.execute('SELECT * FROM fixed_asset_events WHERE asset_id=? ORDER BY sequence',(a['id'],)),1):
                p=json.loads(e['data']);j=c.execute('SELECT * FROM journal_entries WHERE id=?',(e['entry_id'],)).fetchone()
                if retired or e['company_id']!=co or e['sequence']!=n or digest(e['data'])!=e['data_hash'] or not j or j['company_id']!=co or j['status']!='contabilizado' or json.loads(j['draft'])!=p['journal'] or (p['asset_id'],p['sequence'],p['kind'],p['date'],p['amount'])!=(a['id'],n,e['kind'],e['event_date'],e['amount']):raise ValueError()
                if e['kind']=='amortizacion':
                    if count>=len(plan) or (e['event_date'],e['amount'])!=(plan[count]['date'],plan[count]['amount']):raise ValueError()
                    count+=1;accumulated+=e['amount']
                else:
                    if e['amount']!=a['cost']-accumulated:raise ValueError()
                    retired=True
        except (ValueError,TypeError,KeyError,IndexError,HTTPException):result['inmovilizado_contenido'].append(a['id'])
    for a in c.execute('SELECT * FROM accounting_adjustment_plans WHERE company_id=?',(co,)):
        try:
            p=json.loads(a['data'])
            if digest(a['data'])!=a['data_hash'] or any(p[k]!=a[k] for k in ('kind','code','amount','source_line_id')):raise ValueError()
            if p['deferred']:
                l=c.execute('SELECT j.id,j.company_id,j.posted_hash FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE l.id=?',(a['source_line_id'],)).fetchone()
                if not l or l['company_id']!=co or (l['id'],l['posted_hash'])!=(p['source_entry_id'],p['source_hash']):raise ValueError()
            plan=plan_schedule(p)
            for n,e in enumerate(c.execute('SELECT * FROM accounting_adjustment_events WHERE plan_id=? ORDER BY sequence',(a['id'],)),1):
                v=json.loads(e['data']);j=c.execute('SELECT * FROM journal_entries WHERE id=?',(e['entry_id'],)).fetchone()
                if n>len(plan) or e['company_id']!=co or e['sequence']!=n or digest(e['data'])!=e['data_hash'] or not j or j['company_id']!=co or j['status']!='contabilizado' or json.loads(j['draft'])!=v['journal'] or (e['event_date'],e['amount'])!=(plan[n-1]['date'],plan[n-1]['amount']):raise ValueError()
        except (ValueError,TypeError,KeyError,IndexError,HTTPException):result['ajustes_contenido'].append(a['id'])
    return result

def report(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');permit(c,auth(c,r),co,'contabilidad')
        started=time.perf_counter();checks=structural(c,co)
        pending={
         'borradores':c.execute("SELECT COUNT(*) FROM journal_entries WHERE company_id=? AND status='borrador'",(co,)).fetchone()[0],
         'facturas_sin_contabilizar':c.execute('SELECT COUNT(*) FROM accounting_external_documents d WHERE d.company_id=? AND NOT EXISTS(SELECT 1 FROM accounting_document_postings p WHERE p.document_id=d.id AND p.company_id=d.company_id)',(co,)).fetchone()[0],
         'facturas_sin_clasificar':c.execute('SELECT COUNT(*) FROM accounting_document_postings p WHERE p.company_id=? AND NOT EXISTS(SELECT 1 FROM accounting_tax_reviews r WHERE r.document_id=p.document_id AND r.company_id=p.company_id)',(co,)).fetchone()[0],
         'contraasientos_documentales':c.execute("SELECT COUNT(*) FROM accounting_document_postings p JOIN journal_entries j ON j.source_id=p.entry_id AND j.company_id=p.company_id WHERE p.company_id=? AND j.status='contabilizado'",(co,)).fetchone()[0],
         'ejercicios_cerrados_sin_apertura':c.execute("SELECT COUNT(*) FROM accounting_years y WHERE y.company_id=? AND y.status='cerrado' AND EXISTS(SELECT 1 FROM journal_entries j WHERE j.year_id=y.id AND j.status='contabilizado') AND NOT EXISTS(SELECT 1 FROM accounting_year_closings x WHERE x.year_id=y.id AND x.company_id=y.company_id)",(co,)).fetchone()[0],
         'cuotas_pendientes':0,'ajustes_pendientes':0}
        for a in c.execute("""SELECT a.*,(SELECT COUNT(*) FROM fixed_asset_events e WHERE e.asset_id=a.id AND e.kind='amortizacion') done FROM fixed_assets a
          WHERE a.company_id=? AND NOT EXISTS(SELECT 1 FROM fixed_asset_events e WHERE e.asset_id=a.id AND e.kind='baja')""",(co,)):
            if a['id'] not in checks['inmovilizado_contenido']:pending['cuotas_pendientes']+=max(0,len(schedule(a['in_service'],a['life_months'],a['cost']-a['residual']))-a['done'])
        for a in c.execute('SELECT p.id,p.data,(SELECT COUNT(*) FROM accounting_adjustment_events e WHERE e.plan_id=p.id) done FROM accounting_adjustment_plans p WHERE p.company_id=?',(co,)):
            if a['id'] not in checks['ajustes_contenido']:pending['ajustes_pendientes']+=max(0,len(plan_schedule(json.loads(a['data'])))-a['done'])
        return {'structural_ok':not any(checks.values()),'checks':[{ 'key':k,'count':len(v),'sample_ids':v[:20]} for k,v in checks.items()],
          'pending':pending,'elapsed_ms':round((time.perf_counter()-started)*1000,1),'production_ready':False,
          'warnings':['Control interno de solo lectura; no certificación legal ni auditoría externa.','Cuotas y ajustes pendientes incluyen fechas futuras.','Los informes fiscales no son declaraciones oficiales.']}
