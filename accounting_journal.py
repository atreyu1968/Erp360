"""Manual double-entry journal. No fiscal issuance or automatic draft-invoice posting."""
import json,hashlib
from fastapi import Request,HTTPException
from accounting_periods import open_period,parse_date,get_year
from fiscal_issuance_lab import canonical,key_of

def register_journal(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS journal_entries(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          year_id INTEGER NOT NULL,period_id INTEGER NOT NULL,entry_date TEXT NOT NULL,
          description TEXT NOT NULL,reference TEXT NOT NULL,center_id INTEGER REFERENCES centers(id),
          status TEXT NOT NULL DEFAULT 'borrador' CHECK(status IN ('borrador','contabilizado','descartado')),
          revision INTEGER NOT NULL DEFAULT 0,number INTEGER,source_id INTEGER REFERENCES journal_entries(id),
          draft TEXT NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,post_key TEXT,
          posted_hash TEXT,posted_at TEXT,posted_by INTEGER REFERENCES users(id),
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(company_id,year_id,period_id) REFERENCES accounting_periods(company_id,year_id,id),
          UNIQUE(company_id,request_key),UNIQUE(company_id,post_key),UNIQUE(company_id,year_id,number),
          UNIQUE(company_id,source_id),
          CHECK((status IN ('borrador','descartado') AND number IS NULL AND posted_hash IS NULL AND posted_at IS NULL AND posted_by IS NULL)
             OR (status='contabilizado' AND number>0 AND posted_hash IS NOT NULL AND posted_at IS NOT NULL AND posted_by IS NOT NULL)))""")
        c.execute("""CREATE TABLE IF NOT EXISTS journal_lines(
          id INTEGER PRIMARY KEY,entry_id INTEGER NOT NULL REFERENCES journal_entries(id),
          ordinal INTEGER NOT NULL,account_id INTEGER NOT NULL REFERENCES accounting_accounts(id),
          account_code TEXT NOT NULL,account_name TEXT NOT NULL,concept TEXT NOT NULL,
          debit INTEGER NOT NULL CHECK(debit>=0),credit INTEGER NOT NULL CHECK(credit>=0),
          CHECK((debit>0 AND credit=0) OR (credit>0 AND debit=0)),UNIQUE(entry_id,ordinal))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS journal_entry_insert BEFORE INSERT ON journal_entries
          WHEN NEW.status<>'borrador' OR NOT EXISTS(SELECT 1 FROM accounting_periods p JOIN accounting_years y ON y.id=p.year_id AND y.company_id=p.company_id
            WHERE p.id=NEW.period_id AND p.company_id=NEW.company_id AND p.year_id=NEW.year_id AND NEW.entry_date BETWEEN p.start_date AND p.end_date AND p.status='abierto' AND y.status='abierto')
          OR (NEW.center_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM centers z WHERE z.id=NEW.center_id AND z.company_id=NEW.company_id))
          OR (NEW.source_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM journal_entries j WHERE j.id=NEW.source_id AND j.company_id=NEW.company_id AND j.status='contabilizado' AND j.source_id IS NULL))
          BEGIN SELECT RAISE(ABORT,'Identidad o periodo del asiento inválido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS journal_entry_identity BEFORE UPDATE OF company_id,year_id,request_key,request_data,source_id,created_by,created ON journal_entries
          BEGIN SELECT RAISE(ABORT,'Identidad de asiento inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS journal_entry_posted BEFORE UPDATE ON journal_entries WHEN OLD.status<>'borrador'
          BEGIN SELECT RAISE(ABORT,'Asiento contabilizado inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS journal_entry_no_delete BEFORE DELETE ON journal_entries
          BEGIN SELECT RAISE(ABORT,'Asiento no eliminable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS journal_entry_validate BEFORE UPDATE ON journal_entries
          WHEN NOT EXISTS(SELECT 1 FROM accounting_periods p JOIN accounting_years y ON y.id=p.year_id AND y.company_id=p.company_id
            WHERE p.id=NEW.period_id AND p.company_id=NEW.company_id AND p.year_id=NEW.year_id AND NEW.entry_date BETWEEN p.start_date AND p.end_date AND p.status='abierto' AND y.status='abierto')
          OR (NEW.center_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM centers z WHERE z.id=NEW.center_id AND z.company_id=NEW.company_id))
          OR (NEW.status='contabilizado' AND ((SELECT COUNT(*) FROM journal_lines WHERE entry_id=NEW.id)<2
             OR (SELECT SUM(debit)-SUM(credit) FROM journal_lines WHERE entry_id=NEW.id)<>0
             OR NEW.number<>(SELECT COALESCE(MAX(number),0)+1 FROM journal_entries WHERE company_id=NEW.company_id AND year_id=NEW.year_id)))
          BEGIN SELECT RAISE(ABORT,'Periodo, centro, numeración o cuadre inválidos'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS journal_line_insert BEFORE INSERT ON journal_lines
          WHEN NOT EXISTS(SELECT 1 FROM journal_entries j JOIN accounting_accounts a ON a.id=NEW.account_id AND a.company_id=j.company_id
            WHERE j.id=NEW.entry_id AND j.status='borrador' AND a.code=NEW.account_code AND (a.active=1 OR j.source_id IS NOT NULL))
          BEGIN SELECT RAISE(ABORT,'Cuenta o asiento inválido'); END""")
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS journal_lines_no_{action.lower()} BEFORE {action} ON journal_lines
               BEGIN SELECT RAISE(ABORT,'Partidas definitivas inmutables'); END""")
        c.execute('CREATE INDEX IF NOT EXISTS journal_date ON journal_entries(company_id,year_id,entry_date,number)')
        c.execute('PRAGMA user_version=38')
    g['migrate']=migrate
    for method,path,fn in [('GET','accounting/journal/options',options),('GET','accounting/journal',listing),('POST','accounting/journal',create),
        ('GET','accounting/journal/{i}',detail),('PUT','accounting/journal/{i}',edit),('POST','accounting/journal/{i}/post',post),
        ('POST','accounting/journal/{i}/discard',discard),('POST','accounting/journal/{i}/reverse',reverse)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'contabilidad',write);return u

def get_entry(c,co,i):
    return one(c,'SELECT * FROM journal_entries WHERE company_id=? AND id=?',(co,i))

def money(v):
    if type(v) is not int or not 0<=v<=10**12:raise HTTPException(422,'Importe en céntimos inválido')
    return v

def normalize(c,co,d,year=None):
    day=parse_date(d.get('date')).isoformat();p=open_period(c,co,day)
    if year is not None and p['year_id']!=year:raise HTTPException(422,'No se puede cambiar de ejercicio')
    center=d.get('center_id')
    if center is not None:
        if type(center) is not int:raise HTTPException(422,'Centro inválido')
        one(c,'SELECT id FROM centers WHERE company_id=? AND id=? AND active=1',(co,center))
    raw=d.get('lines')
    if not isinstance(raw,list) or not 2<=len(raw)<=100:raise HTTPException(422,'Entre 2 y 100 partidas')
    lines=[]
    for l in raw:
        if not isinstance(l,dict) or type(l.get('account_id')) is not int:raise HTTPException(422,'Cuenta inválida')
        a=one(c,'SELECT id FROM accounting_accounts WHERE company_id=? AND id=? AND active=1',(co,l['account_id']))
        debit=money(l.get('debit',0));credit=money(l.get('credit',0))
        if bool(debit)==bool(credit):raise HTTPException(422,'Una partida debe tener importe en un único lado')
        lines.append({'account_id':a['id'],'concept':value(l,'concept',250,False),'debit':debit,'credit':credit})
    return {'date':day,'description':value(d,'description',250),'reference':value(d,'reference',150,False),
            'center_id':center,'year_id':p['year_id'],'period_id':p['id'],'lines':lines}

def insert(c,co,u,s,key,request,source=None):
    return c.execute("""INSERT INTO journal_entries(company_id,year_id,period_id,entry_date,description,reference,center_id,draft,request_key,request_data,source_id,created_by)
       VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(co,s['year_id'],s['period_id'],s['date'],s['description'],s['reference'],s['center_id'],canonical(s),key,request,source,u['id'])).lastrowid

def options(co:int,r:Request):
    with db() as c:
        access(c,r,co)
        return {'accounts':rows(c,'SELECT id,code,name FROM accounting_accounts WHERE company_id=? AND active=1 ORDER BY code',(co,)),
                'centers':rows(c,'SELECT id,code,name FROM centers WHERE company_id=? AND active=1 ORDER BY name',(co,))}

def listing(co:int,r:Request,year_id:int,limit:int=100,offset:int=0):
    if not 1<=limit<=200 or not 0<=offset<=10000000:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);get_year(c,co,year_id)
        return {'total':c.execute('SELECT COUNT(*) FROM journal_entries WHERE company_id=? AND year_id=?',(co,year_id)).fetchone()[0],
                'entries':rows(c,"""SELECT id,entry_date,description,reference,center_id,status,number,revision,source_id,
                (SELECT SUM(debit) FROM journal_lines WHERE entry_id=j.id) debit_total
                FROM journal_entries j WHERE company_id=? AND year_id=? ORDER BY entry_date DESC,number DESC,id DESC LIMIT ? OFFSET ?""",(co,year_id,limit,offset))}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);x=get_entry(c,co,i)
        s=json.loads(x['draft']);lines=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(i,)) if x['status']=='contabilizado' else s['lines']
        link=c.execute('SELECT document_id FROM accounting_document_postings WHERE company_id=? AND entry_id=?',(co,i)).fetchone()
        assets=rows(c,'SELECT a.id,a.code FROM fixed_assets a JOIN journal_lines l ON l.id=a.acquisition_line_id WHERE a.company_id=? AND l.entry_id=? UNION SELECT a.id,a.code FROM fixed_asset_events e JOIN fixed_assets a ON a.id=e.asset_id AND a.company_id=e.company_id WHERE e.company_id=? AND e.entry_id=?',(co,i,co,i))
        adjustments=rows(c,'SELECT p.id,p.code FROM accounting_adjustment_plans p JOIN journal_lines l ON l.id=p.source_line_id WHERE p.company_id=? AND l.entry_id=? UNION SELECT p.id,p.code FROM accounting_adjustment_events e JOIN accounting_adjustment_plans p ON p.id=e.plan_id AND p.company_id=e.company_id WHERE e.company_id=? AND e.entry_id=?',(co,i,co,i))
        closing=c.execute('SELECT c.year_id,e.kind FROM accounting_year_closing_entries e JOIN accounting_year_closings c ON c.id=e.closing_id WHERE c.company_id=? AND e.entry_id=?',(co,i)).fetchone()
        receipt=c.execute('SELECT id,kind FROM treasury_receipts WHERE company_id=? AND entry_id=?',(co,i)).fetchone()
        payment=c.execute('SELECT id,kind FROM treasury_payments WHERE company_id=? AND entry_id=?',(co,i)).fetchone()
        receipt_managed=bool(receipt or payment or c.execute('SELECT 1 FROM treasury_portfolio p JOIN treasury_payment_allocations a ON a.portfolio_id=p.id WHERE p.company_id=? AND p.entry_id=?',(co,i)).fetchone() or c.execute('SELECT 1 FROM treasury_portfolio p JOIN treasury_receipt_allocations a ON a.portfolio_id=p.id WHERE p.company_id=? AND p.entry_id=?',(co,i)).fetchone())
        return {**dict(x),'receipt_managed':receipt_managed,'payment':dict(payment) if payment else None,'receipt':dict(receipt) if receipt else None,'closing':dict(closing) if closing else None,'adjustments':adjustments,'assets':assets,'external_document_id':link[0] if link else None,'lines':lines,'debit_total':sum(l['debit'] for l in lines),'credit_total':sum(l['credit'] for l in lines),
                'reversed':bool(c.execute('SELECT 1 FROM journal_entries WHERE company_id=? AND source_id=?',(co,i)).fetchone())}

def replay(c,co,key,request):
    old=c.execute('SELECT id,request_data FROM journal_entries WHERE company_id=? AND request_key=?',(co,key)).fetchone()
    if old:
        if old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
        return {'id':old['id'],'replayed':True}
    return None

def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d)
        request=canonical({k:v for k,v in d.items() if k!='request_key'})
        old=replay(c,co,key,request)
        if old:return old
        s=normalize(c,co,d);i=insert(c,co,u,s,key,request)
        audit(c,u,co,'journal.create',i);return {'id':i,'revision':0,'replayed':False}

def edit(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=get_entry(c,co,i)
        if x['status']!='borrador' or type(d.get('revision')) is not int or x['revision']!=d['revision']:raise HTTPException(409,'Asiento contabilizado o revisión desactualizada')
        # A blocked original period must not be bypassed by changing the date.
        open_period(c,co,x['entry_date'])
        s=normalize(c,co,d,x['year_id'])
        c.execute('UPDATE journal_entries SET period_id=?,entry_date=?,description=?,reference=?,center_id=?,draft=?,revision=revision+1 WHERE id=?',(s['period_id'],s['date'],s['description'],s['reference'],s['center_id'],canonical(s),i))
        audit(c,u,co,'journal.edit',i);return {'id':i,'revision':x['revision']+1}

def fingerprint(x,lines,number):
    body={'company_id':x['company_id'],'year_id':x['year_id'],'period_id':x['period_id'],'entry_date':x['entry_date'],
          'description':x['description'],'reference':x['reference'],'center_id':x['center_id'],'source_id':x['source_id'],'number':number,
          'lines':[{k:l[k] for k in ('ordinal','account_id','account_code','account_name','concept','debit','credit')} for l in lines]}
    return hashlib.sha256(canonical(body).encode()).hexdigest().upper()

def finalize(c,co,u,x,key,reversal_lines=None):
    s=json.loads(x['draft']);p=open_period(c,co,s['date'])
    if (p['year_id'],p['id'])!=(x['year_id'],x['period_id']):raise HTTPException(409,'Calendario modificado')
    if reversal_lines is None:
        s=normalize(c,co,s,x['year_id'])
        ls=[]
        for n,l in enumerate(s['lines'],1):
            a=one(c,'SELECT code,name FROM accounting_accounts WHERE company_id=? AND id=? AND active=1',(co,l['account_id']))
            ls.append({**l,'ordinal':n,'account_code':a['code'],'account_name':a['name']})
    else:ls=reversal_lines
    if sum(l['debit'] for l in ls)!=sum(l['credit'] for l in ls):raise HTTPException(422,'El Debe y el Haber no coinciden')
    if c.execute('SELECT 1 FROM journal_entries WHERE company_id=? AND post_key=?',(co,key)).fetchone():raise HTTPException(409,'Identificador de contabilización reutilizado')
    number=c.execute('SELECT COALESCE(MAX(number),0)+1 FROM journal_entries WHERE company_id=? AND year_id=?',(co,x['year_id'])).fetchone()[0]
    c.executemany('INSERT INTO journal_lines(entry_id,ordinal,account_id,account_code,account_name,concept,debit,credit) VALUES(?,?,?,?,?,?,?,?)',
      [(x['id'],l['ordinal'],l['account_id'],l['account_code'],l['account_name'],l['concept'],l['debit'],l['credit']) for l in ls])
    h=fingerprint(x,ls,number)
    c.execute("UPDATE journal_entries SET status='contabilizado',number=?,post_key=?,posted_hash=?,posted_at=CURRENT_TIMESTAMP,posted_by=?,revision=revision+1 WHERE id=?",(number,key,h,u['id'],x['id']))
    audit(c,u,co,'journal.post',f"{x['id']}:{number}")
    return {'id':x['id'],'number':number,'posted_hash':h,'replayed':False}

def post(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d);x=get_entry(c,co,i)
        rev=d.get('revision')
        if type(rev) is not int:raise HTTPException(422,'Revisión obligatoria')
        if x['status']=='contabilizado' and x['post_key']==key and rev==x['revision']-1:return {'id':i,'number':x['number'],'replayed':True}
        if x['status']!='borrador' or rev!=x['revision']:raise HTTPException(409,'Asiento contabilizado o revisión desactualizada')
        return finalize(c,co,u,x,key)

def discard(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=get_entry(c,co,i)
        if x['status']!='borrador' or type(d.get('revision')) is not int or d['revision']!=x['revision']:raise HTTPException(409,'Asiento no provisional o revisión desactualizada')
        reason=value(d,'reason',300);open_period(c,co,x['entry_date'])
        c.execute("UPDATE journal_entries SET status='descartado',revision=revision+1 WHERE id=?",(i,))
        audit(c,u,co,'journal.discard',f'{i}: {reason}')
        return {'id':i,'status':'descartado','revision':x['revision']+1}

def reverse(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=get_entry(c,co,i);key=key_of(d)
        request=canonical({'original_id':i,'date':d.get('date'),'reason':d.get('reason')})
        old=replay(c,co,key,request)
        if old:return old
        if x['status']!='contabilizado' or x['source_id'] is not None or c.execute('SELECT 1 FROM journal_entries WHERE company_id=? AND source_id=?',(co,i)).fetchone():raise HTTPException(409,'Solo se revierte una vez un asiento original contabilizado')
        if c.execute('SELECT 1 FROM fixed_assets a JOIN journal_lines l ON l.id=a.acquisition_line_id WHERE a.company_id=? AND l.entry_id=? UNION SELECT 1 FROM fixed_asset_events WHERE company_id=? AND entry_id=?',(co,i,co,i)).fetchone():raise HTTPException(409,'Asiento gestionado por inmovilizado; rectificación específica pendiente')
        if c.execute('SELECT 1 FROM accounting_adjustment_plans p JOIN journal_lines l ON l.id=p.source_line_id WHERE p.company_id=? AND l.entry_id=? UNION SELECT 1 FROM accounting_adjustment_events WHERE company_id=? AND entry_id=?',(co,i,co,i)).fetchone():raise HTTPException(409,'Asiento gestionado por periodificaciones; rectificación específica pendiente')
        if c.execute('SELECT 1 FROM accounting_year_closing_entries WHERE entry_id=?',(i,)).fetchone():raise HTTPException(409,'Asiento de cierre o apertura protegido')
        if c.execute('SELECT 1 FROM treasury_receipts WHERE company_id=? AND entry_id=? UNION SELECT 1 FROM treasury_portfolio p JOIN treasury_receipt_allocations a ON a.portfolio_id=p.id WHERE p.company_id=? AND p.entry_id=?',(co,i,co,i)).fetchone():raise HTTPException(409,'Asiento gestionado por cobros; usa rectificación específica')
        if c.execute('SELECT 1 FROM treasury_payments WHERE company_id=? AND entry_id=? UNION SELECT 1 FROM treasury_portfolio p JOIN treasury_payment_allocations a ON a.portfolio_id=p.id WHERE p.company_id=? AND p.entry_id=?',(co,i,co,i)).fetchone():raise HTTPException(409,'Asiento gestionado por pagos; usa rectificación específica')
        if c.execute("""SELECT 1 FROM treasury_portfolio p JOIN treasury_sepa_items a ON a.portfolio_id=p.id
          WHERE p.company_id=? AND p.entry_id=? AND NOT EXISTS(SELECT 1 FROM treasury_sepa_cancellations z WHERE z.batch_id=a.batch_id)""",(co,i)).fetchone():raise HTTPException(409,'Factura reservada en remesa interna')
        reason=value(d,'reason',200);day=parse_date(d.get('date')).isoformat()
        if day<x['entry_date']:raise HTTPException(422,'Fecha anterior al asiento original')
        p=open_period(c,co,day)
        ls=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(i,))
        if fingerprint(x,ls,x['number'])!=x['posted_hash']:raise HTTPException(409,'Huella original alterada')
        ls=[{**l,'debit':l['credit'],'credit':l['debit']} for l in ls]
        s={'date':day,'description':'Contraasiento: '+reason,'reference':'Asiento #'+str(i),'center_id':x['center_id'],'year_id':p['year_id'],'period_id':p['id'],
           'lines':[{k:l[k] for k in ('account_id','concept','debit','credit')} for l in ls]}
        j=insert(c,co,u,s,key,request,i)
        return finalize(c,co,u,get_entry(c,co,j),key,ls)
