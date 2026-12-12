"""Invoice portfolio: explicit unpaid admission, no inferred settlements."""
import json
from datetime import date
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from accounting_bridge import digest
from accounting_journal import fingerprint
from fiscal_issuance_lab import canonical,key_of

def register_portfolio(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_portfolio(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          document_id INTEGER NOT NULL REFERENCES accounting_external_documents(id),
          entry_id INTEGER NOT NULL REFERENCES journal_entries(id),
          account_id INTEGER NOT NULL REFERENCES accounting_accounts(id),
          amount INTEGER NOT NULL CHECK(typeof(amount)='integer' AND amount>0),
          due_date TEXT,evidence TEXT NOT NULL,document_hash TEXT NOT NULL,journal_hash TEXT NOT NULL,
          request_key TEXT NOT NULL,request_data TEXT NOT NULL,created_by INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,document_id),UNIQUE(entry_id),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS portfolio_scope BEFORE INSERT ON treasury_portfolio
          WHEN NOT EXISTS(SELECT 1 FROM accounting_external_documents d JOIN accounting_document_postings p
          ON p.document_id=d.id AND p.company_id=d.company_id
          JOIN journal_entries j ON j.id=p.entry_id AND j.company_id=d.company_id
          JOIN accounting_contact_links m ON m.contact_id=d.contact_id AND m.company_id=d.company_id
          JOIN journal_lines l ON l.entry_id=j.id AND l.account_id=m.account_id
          WHERE d.id=NEW.document_id AND d.company_id=NEW.company_id AND j.id=NEW.entry_id
          AND j.status='contabilizado' AND m.account_id=NEW.account_id
          AND d.data_hash=NEW.document_hash AND j.posted_hash=NEW.journal_hash
          AND ((d.direction='venta' AND l.debit=NEW.amount AND l.credit=0) OR (d.direction='compra' AND l.credit=NEW.amount AND l.debit=0))
          AND NOT EXISTS(SELECT 1 FROM journal_entries r WHERE r.source_id=j.id AND r.status='contabilizado'))
          BEGIN SELECT RAISE(ABORT,'Origen de cartera inválido'); END""")
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS treasury_portfolio_no_{action.lower()} BEFORE {action} ON treasury_portfolio
              BEGIN SELECT RAISE(ABORT,'Admisión de cartera inmutable'); END""")
        c.execute('CREATE INDEX IF NOT EXISTS portfolio_account ON treasury_portfolio(company_id,account_id)')
        c.execute('PRAGMA user_version=50')
    g['migrate']=migrate
    for method,path,fn in [('GET','treasury/portfolio',listing),('GET','treasury/portfolio/documents/{i}',detail),
      ('POST','treasury/portfolio/documents/{i}/admit',admit)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'tesoreria',write);return u

def verified(c,co,i):
    d=one(c,"""SELECT d.*,p.entry_id,j.entry_date,j.year_id,j.number journal_number,j.center_id,j.posted_hash,j.status,
      t.name contact_name,m.account_id,a.code account_code,a.active account_active
      FROM accounting_external_documents d JOIN accounting_document_postings p ON p.company_id=d.company_id AND p.document_id=d.id
      JOIN journal_entries j ON j.id=p.entry_id AND j.company_id=d.company_id
      JOIN contacts t ON t.id=d.contact_id AND t.company_id=d.company_id
      JOIN accounting_contact_links m ON m.contact_id=d.contact_id AND m.company_id=d.company_id
      JOIN accounting_accounts a ON a.id=m.account_id AND a.company_id=d.company_id
      WHERE d.company_id=? AND d.id=?""",(co,i))
    j=one(c,'SELECT * FROM journal_entries WHERE company_id=? AND id=?',(co,d['entry_id']))
    ls=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))
    s=json.loads(d['data'])
    if digest(d['data'])!=d['data_hash'] or j['status']!='contabilizado' or fingerprint(j,ls,j['number'])!=j['posted_hash'] or json.loads(j['draft'])!=s['journal'] or any(s[k]!=d[k] for k in ('direction','contact_id','series','number','issued','issuer_nif','recipient_nif')):
        raise HTTPException(409,'Documento o asiento no íntegro')
    amount=s['total'];counter=[l for l in ls if l['account_id']==d['account_id']]
    if type(amount) is not int or amount<=0 or len(counter)!=1 or (counter[0]['debit'],counter[0]['credit'])!=((amount,0) if d['direction']=='venta' else (0,amount)):
        raise HTTPException(409,'Contrapartida comercial incoherente')
    p=c.execute('SELECT * FROM treasury_portfolio WHERE company_id=? AND document_id=?',(co,i)).fetchone()
    if p and (p['entry_id'],p['account_id'],p['amount'],p['document_hash'],p['journal_hash'])!=(j['id'],d['account_id'],amount,d['data_hash'],j['posted_hash']):
        raise HTTPException(409,'Admisión de cartera incoherente')
    return d,amount,p

def unmatched(c,co,day):
    # A net zero difference does not prove allocation: count every unlinked movement.
    # Exclude only the ERP's own documented annual closing/opening and posted invoices/reversals.
    return {x['account_id']:x for x in rows(c,"""SELECT l.account_id,COUNT(*) movement_count,SUM(l.debit-l.credit) net
      FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id
      JOIN accounting_contact_links m ON m.company_id=j.company_id AND m.account_id=l.account_id
      WHERE j.company_id=? AND j.status='contabilizado' AND j.entry_date<=?
      AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries e WHERE e.entry_id=j.id)
      AND NOT EXISTS(SELECT 1 FROM treasury_receipts r WHERE r.company_id=j.company_id AND r.entry_id=j.id)
      AND NOT EXISTS(SELECT 1 FROM treasury_payments r WHERE r.company_id=j.company_id AND r.entry_id=j.id)
      AND NOT EXISTS(SELECT 1 FROM accounting_document_postings p WHERE p.company_id=j.company_id AND (p.entry_id=j.id OR p.entry_id=j.source_id))
      GROUP BY l.account_id""",(co,day))}

def record(c,co,i,day,unknown):
    d,amount,p=verified(c,co,i)
    reversal=c.execute("""SELECT id,entry_date FROM journal_entries WHERE company_id=? AND source_id=? AND status='contabilizado' AND entry_date<=?""",(co,d['entry_id'],day)).fetchone()
    issue=unknown.get(d['account_id'])
    from treasury_maturities import current_installments
    parts,revision=current_installments(c,co,p,d['issued']) if p else ([],0)
    due=parts[0]['due_date'] if parts else None
    age=(parse_date(day)-parse_date(due)).days if due else None
    state='revertido' if reversal else 'por_revisar' if issue else 'confirmado' if p else 'sin_confirmar'
    if d['direction']=='venta':from treasury_receipts import settlements
    else:from treasury_payments import settlements
    paid=settlements(c,co,p,revision,parts,day) if p else []
    pending=amount-sum(paid) if state=='confirmado' else None
    bucket=None
    if pending is not None:
        bucket='sin_fecha' if age is None else 'no_vencido' if age<=0 else '1_30' if age<=30 else '31_60' if age<=60 else '61_90' if age<=90 else 'mas_90'
    from treasury_sepa import reserved
    for n,part in enumerate(parts,1):
        part['reserved']=reserved(c,p['id'],n)
        a=(parse_date(day)-parse_date(part['due_date'])).days if part['due_date'] else None
        part['bucket']='sin_fecha' if a is None else 'no_vencido' if a<=0 else '1_30' if a<=30 else '31_60' if a<=60 else '61_90' if a<=90 else 'mas_90'
        part['ordinal']=n
        part['paid']=paid[n-1]
        part['pending']=part['amount']-part['paid'] if state=='confirmado' else None
        part['days_overdue']=max(0,a) if a is not None else None
    return {'installments':parts,'maturity_revision':revision,'paid':sum(paid),'settlement_status':('liquidado' if pending==0 else 'parcial' if sum(paid)>0 else 'pendiente') if pending is not None else 'revision',**{k:d[k] for k in ('id','direction','contact_id','contact_name','series','number','issued','entry_id','entry_date','year_id','journal_number','center_id','account_id','account_code','account_active','data_hash','posted_hash')},
      'amount':amount,'portfolio_id':p['id'] if p else None,'admitted_at':p['created'] if p else None,'evidence':p['evidence'] if p else None,
      'due_date':due,'days_overdue':max(age,0) if age is not None else None,'bucket':bucket,'state':state,
      'pending':pending,'reversal':dict(reversal) if reversal else None,'unallocated_movements':issue['movement_count'] if issue else 0,
      'unallocated_net':issue['net'] if issue else 0}

def listing(co:int,r:Request,as_at:str|None=None,direction:str|None=None,contact_id:int|None=None,center_id:int|None=None):
    if direction not in (None,'venta','compra'):raise HTTPException(422,'Dirección inválida')
    day=parse_date(as_at or date.today().isoformat()).isoformat()
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        where="d.company_id=? AND j.status='contabilizado' AND j.entry_date<=?";args=[co,day]
        if direction is not None:where+=' AND d.direction=?';args.append(direction)
        if contact_id is not None:
            one(c,'SELECT id FROM contacts WHERE company_id=? AND id=?',(co,contact_id));where+=' AND d.contact_id=?';args.append(contact_id)
        if center_id==0:where+=' AND j.center_id IS NULL'
        elif center_id is not None:
            one(c,'SELECT id FROM centers WHERE company_id=? AND id=?',(co,center_id));where+=' AND j.center_id=?';args.append(center_id)
        ids=rows(c,"""SELECT d.id FROM accounting_external_documents d JOIN accounting_document_postings p ON p.company_id=d.company_id AND p.document_id=d.id
          JOIN journal_entries j ON j.id=p.entry_id AND j.company_id=d.company_id WHERE """+where+' ORDER BY j.entry_date,d.id LIMIT 2001',args)
        if len(ids)>2000:raise HTTPException(422,'Más de 2000 documentos; filtra por tercero, centro o dirección')
        unknown=unmatched(c,co,day);items=[record(c,co,x['id'],day,unknown) for x in ids]
        totals={}
        for k in ('venta','compra'):
            ls=[x for x in items if x['direction']==k]
            t={'documented':sum(x['amount'] for x in ls if x['state']!='revertido'),'confirmed_pending':sum(x['pending'] or 0 for x in ls),
               'unconfirmed_amount':sum(x['amount'] for x in ls if x['state'] in ('sin_confirmar','por_revisar')),
               'reversed_amount':sum(x['amount'] for x in ls if x['state']=='revertido'),
               'aging':{b:sum(p['pending'] or 0 for x in ls for p in x['installments'] if p['bucket']==b) for b in ('sin_fecha','no_vencido','1_30','31_60','61_90','mas_90')}}
            totals[k]=t
        contacts=rows(c,'SELECT id,kind,name FROM contacts WHERE company_id=? ORDER BY name',(co,))
        return {'as_at':day,'items':items,'totals':totals,'contacts':contacts,'currency':'EUR','settlements_enabled':True,'payments_enabled':True,'bank_execution_enabled':False,
          'warnings':['Cartera inicial: solo facturas externas contabilizadas. La admisión confirma el importe íntegro impagado; los cobros y pagos posteriores registrados en ERP360 reducen el pendiente. No asigna liquidaciones anteriores.',
          'Cualquier movimiento no asignado en la subcuenta impide afirmar un saldo pendiente individual. Las reversiones se señalan, no constituyen rectificativas fiscales.',
          'Fecha de referencia filtra asientos y calcula antigüedad; las admisiones y nombres son los actualmente registrados, no una reconstrucción histórica.',
          'Vencimientos actuales según evidencia documental; no se reconstruyen revisiones históricas a la fecha de referencia. No se presume vencimiento legal ni se ejecutan operaciones bancarias.']}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        day=date.today().isoformat();return record(c,co,i,day,unmatched(c,co,day))

def admit(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d)
        request=canonical({'document_id':i,'payload':{k:v for k,v in d.items() if k!='request_key'}})
        old=c.execute('SELECT * FROM treasury_portfolio WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['document_id']!=i or old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
            return {'id':old['id'],'replayed':True}
        x,amount,p=verified(c,co,i)
        if p:raise HTTPException(409,'Documento ya admitido')
        if d.get('confirm_unpaid') is not True or d.get('document_hash')!=x['data_hash'] or d.get('journal_hash')!=x['posted_hash']:raise HTTPException(422,'Confirma factura íntegramente pendiente y sus huellas')
        day=date.today().isoformat()
        if x['entry_date']>day:raise HTTPException(409,'Fecha contable futura')
        # Check all posted movements, including future-dated reversals already recorded.
        if x['account_id'] in unmatched(c,co,'2199-12-31') or c.execute('SELECT 1 FROM journal_entries WHERE company_id=? AND source_id=? AND status=?',(co,x['entry_id'],'contabilizado')).fetchone():raise HTTPException(409,'Existen movimientos sin asignar o reversión; conciliación individual pendiente')
        evidence=value(d,'evidence',250)
        due=parse_date(d['due_date']).isoformat() if d.get('due_date') else None
        if due and due<x['issued']:raise HTTPException(422,'Vencimiento anterior a expedición')
        pid=c.execute("""INSERT INTO treasury_portfolio(company_id,document_id,entry_id,account_id,amount,due_date,evidence,document_hash,journal_hash,request_key,request_data,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(co,i,x['entry_id'],x['account_id'],amount,due,evidence,x['data_hash'],x['posted_hash'],key,request,u['id'])).lastrowid
        audit(c,u,co,'treasury.portfolio.admit',pid);return {'id':pid,'replayed':False}
