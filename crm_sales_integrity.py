"""Read-only integrity checks of CRM sales links and their financial origins."""
import re
from crm_sales import KINDS

def valid_revision(old,new):
    if new['revision']!=(old['revision']+1 if old else 1):return False
    if not 1<=len(new['reason'].strip())<=500:return False
    if new['state']=='linked':return old is None or old['state']=='revoked'
    return bool(new['state']=='revoked' and old and old['state']=='linked' and new['opportunity_id']==old['opportunity_id'])

def chain(c,co,root):
    doc=c.execute('SELECT * FROM documents WHERE company_id=? AND id=?',(co,root)).fetchone()
    if not doc or doc['source_id'] is not None:return None
    customer,center=doc['contact_id'],doc['center_id']
    if not c.execute("SELECT 1 FROM contacts WHERE company_id=? AND id=? AND kind='cliente'",(co,customer)).fetchone():return None
    if center is not None and not c.execute('SELECT 1 FROM centers WHERE company_id=? AND id=?',(co,center)).fetchone():return None
    items=[]
    for kind in KINDS:
        if doc['kind']!=kind or doc['contact_id']!=customer or doc['center_id']!=center:return None
        items.append(doc)
        children=c.execute('SELECT * FROM documents WHERE source_id=?',(doc['id'],)).fetchall()
        if not children:return items
        if len(children)!=1 or children[0]['company_id']!=co or kind==KINDS[-1]:return None
        doc=children[0]
    return None

def opportunity_contact(c,co,i):
    v=c.execute("""SELECT COALESCE(o.contact_id,p.contact_id) contact_id FROM crm_opportunities o
        LEFT JOIN crm_prospects p ON p.company_id=o.company_id AND p.id=o.prospect_id
        WHERE o.company_id=? AND o.id=?""",(co,i)).fetchone()
    return v['contact_id'] if v else None

def financial_checks(c,co,draft):
    # Shared preparations are valid; no invoice total is allocated here.
    prep=c.execute("""SELECT p.* FROM invoice_source_links l
        JOIN invoice_preparations p ON p.id=l.preparation_id WHERE l.source_id=?""",(draft['id'],)).fetchall()
    if not prep:return True
    if len(prep)!=1:return False
    p=prep[0]
    if p['company_id']!=co:return False
    if not c.execute('SELECT 1 FROM invoice_series WHERE company_id=? AND id=?',(co,p['series_id'])).fetchone():return False
    sources=c.execute("""SELECT d.* FROM invoice_source_links l JOIN documents d ON d.id=l.source_id
        WHERE l.preparation_id=?""",(p['id'],)).fetchall()
    if not sources or p['source_id'] not in {s['id'] for s in sources}:return False
    if any(s['company_id']!=co or s['kind']!='factura_borrador' or s['contact_id']!=draft['contact_id'] for s in sources):return False
    for e in c.execute('SELECT * FROM accounting_external_documents WHERE preparation_id=?',(p['id'],)):
        if e['company_id']!=co or e['direction']!='venta' or e['contact_id']!=draft['contact_id']:return False
        for j in c.execute("""SELECT p.company_id,j.company_id entry_company,j.status FROM accounting_document_postings p
            LEFT JOIN journal_entries j ON j.id=p.entry_id WHERE p.document_id=?""",(e['id'],)):
            if j['company_id']!=co or j['entry_company']!=co or j['status']!='contabilizado':return False
    return True

def checks(c):
    result={k:[] for k in ('crm_sales_link_history','crm_sales_chain_integrity','crm_sales_financial_origin','crm_quote_request_integrity')}
    previous={};cache={}
    for e in c.execute('SELECT * FROM crm_sales_links ORDER BY company_id,quotation_id,revision'):
        co,j=e['company_id'],e['quotation_id'];key=(co,j)
        if key not in cache:cache[key]=chain(c,co,j)
        items=cache[key]
        if not valid_revision(previous.get(key),e) or not items or opportunity_contact(c,co,e['opportunity_id'])!=items[0]['contact_id']:
            result['crm_sales_link_history'].append({'company_id':co,'quotation_id':j,'revision':e['revision']})
        previous[key]=e
    for (co,j),items in cache.items():
        if items is None:result['crm_sales_chain_integrity'].append({'company_id':co,'quotation_id':j})
        elif items[-1]['kind']=='factura_borrador' and not financial_checks(c,co,items[-1]):
            result['crm_sales_financial_origin'].append({'company_id':co,'quotation_id':j})
    for e in c.execute('SELECT * FROM crm_quote_requests ORDER BY company_id,quotation_id'):
        co,j=e['company_id'],e['quotation_id']
        first=c.execute('SELECT * FROM crm_sales_links WHERE company_id=? AND quotation_id=? AND revision=1',(co,j)).fetchone()
        if (not first or first['state']!='linked' or first['opportunity_id']!=e['opportunity_id'] or first['actor']!=e['actor'] or
            not re.fullmatch(r'[0-9a-f]{64}',e['payload_hash']) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',e['request_key'])):
            result['crm_quote_request_integrity'].append({'company_id':co,'quotation_id':j})
    return result
