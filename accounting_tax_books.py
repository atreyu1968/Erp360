"""Internal VAT/IGIC register, explicit tax review and reconciliation.
Not statutory books, a tax return, or a submission interface.
"""
import csv,io,json
from fastapi import Request,HTTPException,Response
from accounting_periods import parse_date
from accounting_bridge import digest
from accounting_journal import fingerprint
from fiscal_issuance_lab import canonical,key_of

def register_tax_books(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_tax_reviews(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          document_id INTEGER NOT NULL REFERENCES accounting_external_documents(id),
          revision INTEGER NOT NULL CHECK(revision>0),fiscal_date TEXT NOT NULL,
          data TEXT NOT NULL,data_hash TEXT NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,document_id,revision),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS tax_review_tenant BEFORE INSERT ON accounting_tax_reviews
          WHEN NOT EXISTS(SELECT 1 FROM accounting_document_postings p JOIN accounting_external_documents d ON d.id=p.document_id AND d.company_id=p.company_id
              JOIN journal_entries j ON j.id=p.entry_id AND j.company_id=p.company_id
              WHERE p.company_id=NEW.company_id AND d.id=NEW.document_id AND j.status='contabilizado')
          OR NEW.revision<>(SELECT COALESCE(MAX(revision),0)+1 FROM accounting_tax_reviews WHERE company_id=NEW.company_id AND document_id=NEW.document_id)
          BEGIN SELECT RAISE(ABORT,'Revisión fiscal inválida'); END""")
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS tax_review_no_{action.lower()} BEFORE {action} ON accounting_tax_reviews
              BEGIN SELECT RAISE(ABORT,'Historial fiscal inmutable'); END""")
        c.execute('CREATE INDEX IF NOT EXISTS tax_review_date ON accounting_tax_reviews(company_id,fiscal_date)')
        c.execute('PRAGMA user_version=41')
    g['migrate']=migrate
    for method,path,fn in [('GET','accounting/tax-books',report),('GET','accounting/tax-books/export',export),
      ('GET','accounting/tax-books/documents/{i}',detail),('POST','accounting/tax-books/documents/{i}',review)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'contabilidad',write);return u

def load_document(c,co,i):
    x=one(c,"""SELECT d.*,p.entry_id FROM accounting_external_documents d JOIN accounting_document_postings p
      ON p.document_id=d.id AND p.company_id=d.company_id WHERE d.company_id=? AND d.id=?""",(co,i))
    if digest(x['data'])!=x['data_hash']:raise HTTPException(409,'Documento alterado')
    s=json.loads(x['data'])
    if any(s[k]!=x[k] for k in ('direction','contact_id','issuer_nif','recipient_nif','series','number','issued')):raise HTTPException(409,'Identidad documental incoherente')
    j=one(c,"SELECT * FROM journal_entries WHERE company_id=? AND id=? AND status='contabilizado'",(co,x['entry_id']))
    ls=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))
    if fingerprint(j,ls,j['number'])!=j['posted_hash'] or json.loads(j['draft'])!=s['journal'] or [{k:l[k] for k in ('account_id','concept','debit','credit')} for l in ls]!=s['journal']['lines']:raise HTTPException(409,'Asiento documental incoherente')
    return x,s,j,ls

def checked_review(row,x,j):
    if digest(row['data'])!=row['data_hash']:raise HTTPException(409,'Revisión fiscal alterada')
    a=json.loads(row['data'])
    if a['document_hash']!=x['data_hash'] or a['journal_hash']!=j['posted_hash'] or a['fiscal_date']!=row['fiscal_date'] or a['revision']!=row['revision']:raise HTTPException(409,'Vínculo fiscal incoherente')
    return a

def normalize(s,d):
    op=parse_date(d.get('operation_date')).isoformat()
    fiscal=parse_date(d.get('fiscal_date')).isoformat()
    if op>s['issued']:raise HTTPException(422,'Operaciones posteriores a expedición no admitidas')
    sale=s['direction']=='venta'
    received=None
    if sale:
        if fiscal!=op or d.get('received_date') not in (None,''):raise HTTPException(422,'En ventas ordinarias usa fecha de operación como fecha fiscal')
    else:
        received=parse_date(d.get('received_date')).isoformat()
        if received<s['issued'] or fiscal<received:raise HTTPException(422,'Deducción anterior a recepción no admitida')
    raw=d.get('lines')
    if not isinstance(raw,list) or len(raw)!=len(s['lines']):raise HTTPException(422,'Clasifica todas las líneas del documento')
    lines=[];surcharge=0
    for n,(l,t) in enumerate(zip(s['lines'],raw),1):
        if not isinstance(t,dict):raise HTTPException(422,'Clasificación inválida')
        kind=t.get('treatment');rate=t.get('rate_bp');sr=t.get('surcharge_rate_bp',0);sa=t.get('surcharge_amount',0)
        if kind not in ('sujeta','tipo_cero','exenta','no_sujeta') or any(type(v) is not int or not 0<=v<=10000 for v in (rate,sr)) or type(sa) is not int or sa<0:raise HTTPException(422,'Tipo o cuota inválidos')
        reason=value(t,'reason',250,kind!='sujeta')
        if kind=='sujeta':
            if rate<=0 or (l['base']*rate+5000)//10000!=l['tax_amount']:raise HTTPException(422,'Tipo y cuota no coinciden en línea '+str(n))
        elif rate or l['tax_amount'] or sr or sa:raise HTTPException(422,'Tratamiento sin cuota incompatible')
        if sr or sa:
            if not sale or s['tax']!='IVA' or not sr or not sa or (l['base']*sr+5000)//10000!=sa:raise HTTPException(422,'Recargo incoherente')
        surcharge+=sa
        lines.append({'ordinal':n,'treatment':kind,'rate_bp':rate,'reason':reason,'base':l['base'],'tax_amount':l['tax_amount'],
          'deductible':0 if sale else l['tax_amount'],'surcharge_rate_bp':sr,'surcharge_amount':sa})
    if surcharge!=s['surcharge']:raise HTTPException(422,'Desglose de recargo no coincide con factura')
    return {'operation_date':op,'received_date':received,'fiscal_date':fiscal,'lines':lines}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);x,s,j,ls=load_document(c,co,i)
        history=[]
        for a in c.execute('SELECT * FROM accounting_tax_reviews WHERE company_id=? AND document_id=? ORDER BY revision DESC',(co,i)):
            history.append({**checked_review(a,x,j),'data_hash':a['data_hash'],'created':a['created'],'created_by':a['created_by']})
        return {'id':i,'document':s,'document_hash':x['data_hash'],'entry_id':j['id'],'history':history}

def review(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x,s,j,ls=load_document(c,co,i)
        key=key_of(d);request=canonical({**{k:v for k,v in d.items() if k not in ('request_key','document_id')},'document_id':i})
        old=c.execute('SELECT * FROM accounting_tax_reviews WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['document_id']!=i or old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
            return {'revision':old['revision'],'replayed':True}
        latest=c.execute('SELECT COALESCE(MAX(revision),0) FROM accounting_tax_reviews WHERE company_id=? AND document_id=?',(co,i)).fetchone()[0]
        if d.get('confirm') is not True or d.get('document_hash')!=x['data_hash'] or type(d.get('revision')) is not int:raise HTTPException(422,'Confirma el documento y su clasificación')
        if d['revision']!=latest:raise HTTPException(409,'Revisión fiscal desactualizada')
        a=normalize(s,d)
        reason=value(d,'reason',300,latest>0)
        # Freeze the reviewed third-party name, not a mutable live catalogue label.
        name=value(d,'contact_name',180)
        a.update(revision=latest+1,document_hash=x['data_hash'],journal_hash=j['posted_hash'],contact_name=name,reason=reason)
        raw=canonical(a)
        c.execute("""INSERT INTO accounting_tax_reviews(company_id,document_id,revision,fiscal_date,data,data_hash,request_key,request_data,created_by)
            VALUES(?,?,?,?,?,?,?,?,?)""",(co,i,latest+1,a['fiscal_date'],raw,digest(raw),key,request,u['id']))
        audit(c,u,co,'accounting.tax.review',f'{i}:{latest+1}')
        return {'revision':latest+1,'replayed':False}

def calculate(c,co,start,end):
    start=parse_date(start).isoformat();end=parse_date(end).isoformat()
    if end<start or start[:4]!=end[:4]:raise HTTPException(422,'Selecciona un intervalo dentro de un año natural')
    registers=[];pending=[];issues=[];groups={};by_tax={}
    all_docs=rows(c,"""SELECT d.id,d.issued,d.direction,d.series,d.number,d.data,p.entry_id
      FROM accounting_external_documents d LEFT JOIN accounting_document_postings p ON p.company_id=d.company_id AND p.document_id=d.id
      WHERE d.company_id=? ORDER BY d.id""",(co,))
    linked={}
    for d in all_docs:
        if d['entry_id'] is None:
            if start<=d['issued']<=end:pending.append({'id':d['id'],'document':d['series']+' '+d['number'],'status':'pendiente_contabilizacion'})
            continue
        x,s,j,ls=load_document(c,co,d['id'])
        linked[j['id']]={'document_id':d['id'],'expected_input':s['tax_amount'] if s['direction']=='compra' else 0,
            'expected_output':s['tax_amount']+s['surcharge'] if s['direction']=='venta' else 0}
        arow=c.execute('SELECT * FROM accounting_tax_reviews WHERE company_id=? AND document_id=? ORDER BY revision DESC LIMIT 1',(co,d['id'])).fetchone()
        if not arow:
            # Unknown tax dates: show globally, to avoid hiding unreviewed documents.
            pending.append({'id':d['id'],'document':d['series']+' '+d['number'],'status':'pendiente_clasificacion','accounting_date':j['entry_date']})
            continue
        a=checked_review(arow,x,j)
        if not start<=a['fiscal_date']<=end:continue
        reversed_id=c.execute("SELECT id FROM journal_entries WHERE company_id=? AND source_id=? AND status='contabilizado'",(co,j['id'])).fetchone()
        if reversed_id:issues.append({'type':'contraasiento_sin_rectificacion_fiscal','document_id':d['id'],'entry_id':reversed_id[0]})
        registers.append({'id':d['id'],'entry_id':j['id'],'direction':s['direction'],'tax':s['tax'],'series':s['series'],'number':s['number'],
          'issued':s['issued'],'operation_date':a['operation_date'],'received_date':a['received_date'],'fiscal_date':a['fiscal_date'],'accounting_date':j['entry_date'],
          'issuer_nif':s['issuer_nif'],'recipient_nif':s['recipient_nif'],'contact_name':a['contact_name'],'base':s['base'],'tax_amount':s['tax_amount'],
          'surcharge':s['surcharge'],'withholding':s['withholding'],'total':s['total'],'lines':a['lines'],'revision':a['revision'],'reversed':bool(reversed_id)})
        t=by_tax.setdefault(s['tax'],dict(output=0,input=0,deductible=0,surcharge=0,withholding_sales=0,withholding_purchases=0))
        sale=s['direction']=='venta'
        t['output' if sale else 'input']+=s['tax_amount'];t['deductible']+=0 if sale else s['tax_amount'];t['surcharge']+=s['surcharge']
        t['withholding_sales' if sale else 'withholding_purchases']+=s['withholding']
        for l in a['lines']:
            k=(s['tax'],s['direction'],l['treatment'],l['rate_bp'],l['surcharge_rate_bp'])
            v=groups.setdefault(k,dict(base=0,tax_amount=0,deductible=0,surcharge=0))
            v['base']+=l['base'];v['tax_amount']+=l['tax_amount'];v['deductible']+=l['deductible'];v['surcharge']+=l['surcharge_amount']
    for t in by_tax.values():t['indicative_net']=t['output']+t['surcharge']-t['deductible']
    actual=rows(c,"""SELECT j.id,j.source_id,j.entry_date,
       COALESCE(SUM(CASE WHEN substr(l.account_code,1,3)='472' THEN l.debit-l.credit ELSE 0 END),0) input,
       COALESCE(SUM(CASE WHEN substr(l.account_code,1,3)='477' THEN l.credit-l.debit ELSE 0 END),0) output
       FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id
       WHERE j.company_id=? AND j.status='contabilizado' AND j.entry_date BETWEEN ? AND ?
       AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries e WHERE e.entry_id=j.id)
       GROUP BY j.id ORDER BY j.entry_date,j.number""",(co,start,end))
    reconciliation=dict(input=0,output=0,expected_input=0,expected_output=0)
    for v in actual:
        expected=linked.get(v['id'],{'expected_input':0,'expected_output':0})
        for k in reconciliation:reconciliation[k]+=v[k] if k in ('input','output') else expected[k]
        if v['input']!=expected['expected_input'] or v['output']!=expected['expected_output']:
            issues.append({'type':'movimiento_fiscal_no_conciliado','entry_id':v['id'],'document_id':expected.get('document_id'),
              'input_difference':v['input']-expected['expected_input'],'output_difference':v['output']-expected['expected_output']})
    registers.sort(key=lambda x:(x['fiscal_date'],x['direction'],x['id']))
    return {'start':start,'end':end,'registers':registers,'pending':pending,'issues':issues,'by_tax':by_tax,
      'groups':[dict(zip(('tax','direction','treatment','rate_bp','surcharge_rate_bp'),k),**v) for k,v in sorted(groups.items())],
      'reconciliation':reconciliation,'official_ready':False,'submission_enabled':False,
      'warnings':['Resumen interno de operaciones revisadas; no es una autoliquidación.','Conciliación por fecha contable; el registro fiscal usa fecha fiscal.','No incorpora compensaciones, prorrata, inversión, rectificativas, importaciones ni otros ajustes. No presupone deducibilidad legal.']}

def report(co:int,r:Request,start:str,end:str):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return calculate(c,co,start,end)

def safe_csv(v):
    if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')):return "'"+v
    return v

def export(co:int,r:Request,start:str,end:str):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=calculate(c,co,start,end)
    b=io.StringIO();w=csv.writer(b,delimiter=';')
    w.writerow(['ERP360 REGISTRO INTERNO NO OFICIAL','Pendientes',len(d['pending']),'Incidencias',len(d['issues'])])
    w.writerow(['Documento ID','Asiento ID','Tipo','Impuesto','Serie','Numero','Fecha expedicion','Fecha operacion','Fecha recepcion','Fecha fiscal','Fecha contable','NIF emisor','NIF destinatario','Tercero','Revision','Linea','Tratamiento','Tipo %','Base EUR','Cuota EUR','Deducible EUR','Recargo %','Recargo EUR','Contraasiento'])
    def eur(n):return ('%d.%02d'%(n//100,n%100)).replace('.',',')
    for x in d['registers']:
        for l in x['lines']:
            w.writerow([safe_csv(v) for v in [x['id'],x['entry_id'],x['direction'],x['tax'],x['series'],x['number'],x['issued'],x['operation_date'],x['received_date'] or '',x['fiscal_date'],x['accounting_date'],x['issuer_nif'],x['recipient_nif'],x['contact_name'],x['revision'],l['ordinal'],l['treatment'],eur(l['rate_bp']),eur(l['base']),eur(l['tax_amount']),eur(l['deductible']),eur(l['surcharge_rate_bp']),eur(l['surcharge_amount']),str(x['reversed'])]])
    return Response('\ufeff'+b.getvalue(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="ERP360-registro-interno-NO-OFICIAL.csv"','Cache-Control':'private, no-store'})
