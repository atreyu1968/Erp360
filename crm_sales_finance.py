"""Read-only CRM trace of actual billing preparations, external invoices and treasury."""
import json
from datetime import date
from fastapi import HTTPException
from treasury_portfolio import record,unmatched
from accounting_documents import read_doc

def register_financial_trace(g):
    globals().update({k:g[k] for k in ('permit','rows')})

def readable(c,u,co,module):
    try:
        permit(c,u,co,module)
        return True
    except HTTPException as e:
        if e.status_code!=403:raise
        return False

def capabilities(c,u,co):
    return {k:readable(c,u,co,k) for k in ('facturacion','contabilidad','tesoreria')}

def trace_finance(c,co,docs,permissions,unknown):
    if not permissions['facturacion']:return None
    draft=next((x for x in docs if x['kind']=='factura_borrador'),None)
    out={'draft_id':draft['id'] if draft else None,'preparation':None,'external':None,'treasury':None,
         'state':'sin_borrador' if draft is None else 'sin_preparar'}
    if not draft:return out
    prep=c.execute("""SELECT p.id,p.revision,p.snapshot,p.created,s.code,s.year,s.kind
        FROM invoice_source_links l JOIN invoice_preparations p ON p.id=l.preparation_id
        JOIN invoice_series s ON s.id=p.series_id AND s.company_id=p.company_id
        WHERE l.source_id=? AND p.company_id=?""",(draft['id'],co)).fetchone()
    if not prep:return out
    snap=json.loads(prep['snapshot'])
    source_ids=[x['source_id'] for x in rows(c,"""SELECT l.source_id FROM invoice_source_links l
        JOIN documents d ON d.id=l.source_id AND d.company_id=?
        WHERE l.preparation_id=? ORDER BY l.source_id""",(co,prep['id']))]
    shared=len(source_ids)!=1
    out['preparation']={k:prep[k] for k in ('id','revision','created','code','year','kind')}
    out['preparation'].update(source_count=len(source_ids),shared=shared,warning_count=len(snap.get('warnings',[])),
        totals=None if shared else snap['totals'],status=snap.get('status'))
    out['state']='preparada_no_fiscal'
    # Never infer fiscal issuance from a synthetic laboratory record.
    if not permissions['contabilidad']:return out
    e=c.execute("""SELECT d.id,d.series,d.number,d.issued,d.data,d.contact_id,p.entry_id,j.status,j.entry_date
      FROM accounting_external_documents d LEFT JOIN accounting_document_postings p ON p.company_id=d.company_id AND p.document_id=d.id
      LEFT JOIN journal_entries j ON j.company_id=p.company_id AND j.id=p.entry_id
      WHERE d.company_id=? AND d.preparation_id=? AND d.direction='venta'""",(co,prep['id'])).fetchone()
    if not e:return out
    if e['contact_id']!=draft['contact_id']:
        out['state']='origen_incoherente';return out
    try:
        _,data=read_doc(c,co,e['id'])
    except HTTPException as exc:
        if exc.status_code not in (404,409):raise
        out['state']='origen_incoherente';return out
    out['external']={k:e[k] for k in ('id','series','number','issued','entry_id','entry_date')}
    out['external'].update(total_cents=None if shared else data['total'],base_cents=None if shared else data['base'],shared=shared)
    out['state']='externa_registrada'
    if e['entry_id'] is None:return out
    if e['status']!='contabilizado':
        out['state']='asiento_por_revisar';return out
    day=date.today().isoformat()
    reversal=c.execute("""SELECT id FROM journal_entries WHERE company_id=? AND source_id=? AND status='contabilizado' AND entry_date<=?""",(co,e['entry_id'],day)).fetchone()
    out['state']='asiento_revertido' if reversal else 'contabilizada'
    if not permissions['tesoreria']:return out
    if e['entry_date']>day:
        out['treasury']={'state':'fecha_posterior','paid_cents':None,'pending_cents':None};return out
    # Treasury owns the verification of posted journal integrity, allocation and rectifications.
    try:
        r=record(c,co,e['id'],day,unknown)
    except HTTPException as exc:
        if exc.status_code not in (404,409,422):raise
        out['treasury']={'state':'por_revisar','paid_cents':None,'pending_cents':None};return out
    confirmed=r['state']=='confirmado' and not shared
    out['treasury']={'state':r['state'],'settlement_status':r['settlement_status'] if confirmed else None,
      'portfolio_id':r['portfolio_id'],'paid_cents':r['paid'] if confirmed else None,'pending_cents':r['pending'] if confirmed else None,
      'due_date':r['due_date'] if confirmed else None,'shared':shared,'as_at':day}
    return out

def unknown_movements(c,co,permissions):
    return unmatched(c,co,date.today().isoformat()) if all(permissions.values()) else {}
