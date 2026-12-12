"""Non-posting accounting proposals for exact sales draft revisions."""
import hashlib,json
from fastapi import Request,HTTPException
from fiscal_issuance_lab import canonical,key_of

ACCOUNTS={'700':'Ventas de mercaderías','705':'Prestaciones de servicios'}
ENV='DRAFT_ACCOUNTING_ONLY'

def register_accounting_bridge(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_proposals(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          preparation_id INTEGER NOT NULL REFERENCES invoice_preparations(id),
          revision INTEGER NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          snapshot_hash TEXT NOT NULL,proposal TEXT NOT NULL,proposal_hash TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,preparation_id,revision),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS accounting_proposal_tenant BEFORE INSERT ON accounting_proposals
          WHEN NOT EXISTS(SELECT 1 FROM invoice_preparations p WHERE p.id=NEW.preparation_id AND p.company_id=NEW.company_id AND p.revision=NEW.revision)
          BEGIN SELECT RAISE(ABORT,'Borrador o revisión no válidos'); END""")
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS accounting_proposal_no_{action.lower()} BEFORE {action} ON accounting_proposals
              BEGIN SELECT RAISE(ABORT,'Propuesta contable inmutable'); END""")
        c.execute('PRAGMA user_version=34')
    g['migrate']=migrate
    path='/api/c/{co}/billing/preparations/{i}/accounting'
    app.add_api_route(path,report,methods=['GET'])
    app.add_api_route(path,save,methods=['POST'])

def digest(s):return hashlib.sha256(s.encode('utf-8')).hexdigest().upper()

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'facturacion',write);return u

def get_draft(c,co,i):
    x=one(c,"SELECT * FROM invoice_preparations WHERE company_id=? AND id=?",(co,i))
    s=json.loads(x['snapshot'])
    if s.get('status')!='borrador_no_fiscal' or s.get('number') is not None:raise HTTPException(409,'Solo borradores no fiscales')
    return x,s

def checked_amount(v):
    if type(v) is not int or abs(v)>10**16:raise ValueError('Importe inválido')
    return v

def build(s,accounts):
    """Produce positive debit/credit legs. Never post or assert tax treatment."""
    ls=s['lines'];t=s['totals'];region=s['issuer']['region']
    if region not in ('IVA','IGIC') or not ls or len(accounts)!=len(ls) or any(a not in ACCOUNTS for a in accounts):raise ValueError('Clasifica cada línea como mercancía o servicio')
    if s.get('correction'):raise ValueError('La reversión requiere una propuesta original')
    base=checked_amount(t['base']);tax=checked_amount(t['tax'])
    surcharge=checked_amount(t.get('surcharge',0));retained=checked_amount(t.get('withholding',0));payable=checked_amount(t.get('payable',t['total']))
    if min(base,tax,surcharge,retained,payable)<0 or checked_amount(t['total'])!=base+tax+surcharge or payable!=base+tax+surcharge-retained:raise ValueError('Totales inconsistentes')
    if base!=sum(checked_amount(l['base']) for l in ls) or tax!=sum(checked_amount(l['tax_amount']) for l in ls) or surcharge!=sum(checked_amount(l.get('surcharge_amount',0)) for l in ls):raise ValueError('Desglose inconsistente')
    if any(min(l['base'],l['tax_amount'],l.get('surcharge_amount',0))<0 for l in ls):raise ValueError('Líneas negativas no admitidas')
    if retained and (retained>base or t.get('withholding_base',0)>base):raise ValueError('Retención inconsistente')
    result=[]
    def leg(code,label,n,debit):
        if n:result.append({'account':code,'label':label,'debit':n if debit else 0,'credit':0 if debit else n})
    leg('430','Clientes',payable,True);leg('473','Hacienda Pública, retenciones y pagos a cuenta',retained,True)
    for a in ACCOUNTS:leg(a,ACCOUNTS[a],sum(l['base'] for l,k in zip(ls,accounts) if a==k),False)
    # Local illustrative subaccounts, not an installed chart of accounts.
    leg('477000' if region=='IVA' else '477100',region+' repercutido',tax,False)
    leg('477200','Recargo de equivalencia repercutido',surcharge,False)
    if not result or sum(l['debit'] for l in result)!=sum(l['credit'] for l in result):raise ValueError('Propuesta vacía o descuadrada')
    return result

def verify_saved(row):
    if digest(row['proposal'])!=row['proposal_hash']:raise HTTPException(409,'Huella de propuesta inconsistente')
    p=json.loads(row['proposal'])
    if p.get('environment')!=ENV or p.get('posted') is not False or p.get('snapshot_hash')!=row['snapshot_hash'] or p.get('preparation_id')!=row['preparation_id'] or p.get('revision')!=row['revision']:raise HTTPException(409,'Propuesta inconsistente')
    return p

def proposal(c,co,x,s,accounts):
    correction=s.get('correction')
    if correction:
        original=one(c,"""SELECT p.* FROM accounting_proposals p JOIN draft_reversals r ON r.original_id=p.preparation_id AND r.original_revision=p.revision
            WHERE p.company_id=? AND r.reversal_id=? AND p.preparation_id=? AND p.revision=?""",(co,x['id'],correction['original_id'],correction['original_revision']))
        if accounts:raise ValueError('La reversión hereda la clasificación original')
        original_p=verify_saved(original)
        # Compare actual reversal amounts to frozen original, including retained and surcharge.
        for k in ('base','tax','surcharge','withholding','payable','total'):
            def val(t):return t.get(k,t['total'] if k=='payable' else 0)
            if val(s['totals'])!=-val(original_p['totals']):raise ValueError('La reversión no coincide con la propuesta original')
        lines=[{**l,'debit':l['credit'],'credit':l['debit']} for l in original_p['lines']]
        original_id=original['id']
    else:
        lines=build(s,accounts);original_id=None
    return {'environment':ENV,'posted':False,'fiscal_issuance':False,'preparation_id':x['id'],'revision':x['revision'],
            'snapshot_hash':digest(x['snapshot']),'region':s['issuer']['region'],'document_date':s['document_date'],
            'totals':s['totals'],'accounts':accounts,'lines':lines,'original_proposal_id':original_id,
            'debit_total':sum(l['debit'] for l in lines),'credit_total':sum(l['credit'] for l in lines),
            'warnings':s['warnings']+['Propuesta no contabilizada. Revisar devengo, cuentas y clasificación fiscal.']}

def report(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);x,s=get_draft(c,co,i)
        history=[]
        for row in c.execute('SELECT * FROM accounting_proposals WHERE company_id=? AND preparation_id=? ORDER BY revision DESC',(co,i)):
            p=verify_saved(row)
            current=row['revision']==x['revision']
            if current and row['snapshot_hash']!=digest(x['snapshot']):raise HTTPException(409,'Huella del borrador inconsistente')
            history.append({**p,'id':row['id'],'current':current,'created':row['created'],'created_by':row['created_by'],'proposal_hash':row['proposal_hash']})
        return {'environment':ENV,'revision':x['revision'],'correction':bool(s.get('correction')),'history':history,'posted':False}

def save(co:int,i:int,r:Request,d:dict):
    key=key_of(d);rev=d.get('revision');accounts=d.get('accounts')
    if type(rev) is not int or rev<0 or not isinstance(accounts,list) or len(accounts)>100 or any(type(a) is not str or a not in ACCOUNTS for a in accounts):raise HTTPException(422,'Revisión o clasificación inválida')
    request=canonical({'preparation_id':i,'revision':rev,'accounts':accounts})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x,s=get_draft(c,co,i)
        if rev!=x['revision']:raise HTTPException(409,'El borrador ha cambiado')
        old=c.execute('SELECT * FROM accounting_proposals WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
            return {'id':old['id'],'replayed':True,'proposal':verify_saved(old)}
        old=c.execute('SELECT * FROM accounting_proposals WHERE company_id=? AND preparation_id=? AND revision=?',(co,i,rev)).fetchone()
        if old:
            if old['request_data']!=request:raise HTTPException(409,'Ya existe una propuesta para esta revisión')
            return {'id':old['id'],'replayed':True,'proposal':verify_saved(old)}
        try:p=proposal(c,co,x,s,accounts)
        except (ValueError,TypeError,KeyError) as ex:raise HTTPException(422,str(ex))
        raw=canonical(p)
        n=c.execute("""INSERT INTO accounting_proposals(company_id,preparation_id,revision,request_key,request_data,snapshot_hash,proposal,proposal_hash,created_by)
            VALUES(?,?,?,?,?,?,?,?,?)""",(co,i,rev,key,request,p['snapshot_hash'],raw,digest(raw),u['id'])).lastrowid
        audit(c,u,co,'accounting.proposal',n)
        return {'id':n,'replayed':False,'proposal':p}
