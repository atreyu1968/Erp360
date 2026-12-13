"""Treasury master data. Balances derive exclusively from the posted accounting journal."""
import re
from fastapi import Request,HTTPException
from accounting_ledger import scope
from accounting_periods import get_year
from accounting_year_end import get_saved

KINDS={'banco':('572','574'),'caja':('570',)}
METHODS=('transferencia','domiciliacion','efectivo','tarjeta','cheque','otros')

def register_treasury(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_accounts(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,name TEXT NOT NULL,
          kind TEXT NOT NULL CHECK(kind IN ('banco','caja')),account_id INTEGER NOT NULL REFERENCES accounting_accounts(id),
          center_id INTEGER REFERENCES centers(id),iban TEXT,bic TEXT,bank_name TEXT NOT NULL DEFAULT '',
          active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,code),UNIQUE(company_id,account_id),UNIQUE(company_id,iban),
          CHECK((kind='caja' AND iban IS NULL AND bic IS NULL AND bank_name='') OR (kind='banco' AND iban IS NOT NULL)))""")
        c.execute("""CREATE TABLE IF NOT EXISTS treasury_methods(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,name TEXT NOT NULL,
          kind TEXT NOT NULL CHECK(kind IN ('transferencia','domiciliacion','efectivo','tarjeta','cheque','otros')),
          treasury_id INTEGER REFERENCES treasury_accounts(id),
          active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,code))""")
        for action in ('INSERT','UPDATE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS treasury_account_scope_{action.lower()} BEFORE {action} ON treasury_accounts
              WHEN NOT EXISTS(SELECT 1 FROM accounting_accounts a WHERE a.id=NEW.account_id AND a.company_id=NEW.company_id
              AND length(a.code)>3 AND ((NEW.kind='caja' AND substr(a.code,1,3)='570') OR (NEW.kind='banco' AND substr(a.code,1,3) IN ('572','574'))))
              OR (NEW.center_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM centers z WHERE z.id=NEW.center_id AND z.company_id=NEW.company_id))
              BEGIN SELECT RAISE(ABORT,'Cuenta de tesorería o centro incompatible'); END""")
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS treasury_method_scope_{action.lower()} BEFORE {action} ON treasury_methods
              WHEN (NEW.kind IN ('transferencia','domiciliacion','efectivo','cheque') AND NEW.treasury_id IS NULL)
              OR (NEW.treasury_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM treasury_accounts t WHERE t.id=NEW.treasury_id AND t.company_id=NEW.company_id
              AND ((NEW.kind='efectivo' AND t.kind='caja') OR (NEW.kind IN ('transferencia','domiciliacion','cheque','tarjeta') AND t.kind='banco') OR NEW.kind='otros')
              AND (NEW.active=0 OR t.active=1)))
              BEGIN SELECT RAISE(ABORT,'Medio de pago incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS treasury_account_identity BEFORE UPDATE OF company_id,code,kind,account_id,iban,created_by,created ON treasury_accounts
          BEGIN SELECT RAISE(ABORT,'Identidad de cuenta de tesorería inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS treasury_method_identity BEFORE UPDATE OF company_id,code,kind,created_by,created ON treasury_methods
          BEGIN SELECT RAISE(ABORT,'Identidad de medio de pago inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS treasury_account_disable BEFORE UPDATE OF active ON treasury_accounts
          WHEN NEW.active=0 AND EXISTS(SELECT 1 FROM treasury_methods m WHERE m.treasury_id=NEW.id AND m.company_id=NEW.company_id AND m.active=1)
          BEGIN SELECT RAISE(ABORT,'Desactiva primero los medios de pago asociados'); END""")
        for table in ('treasury_accounts','treasury_methods'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table}
              BEGIN SELECT RAISE(ABORT,'Registro histórico no eliminable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS treasury_chart_disable BEFORE UPDATE OF active ON accounting_accounts
          WHEN NEW.active=0 AND EXISTS(SELECT 1 FROM treasury_accounts t WHERE t.company_id=NEW.company_id AND t.account_id=NEW.id AND t.active=1)
          BEGIN SELECT RAISE(ABORT,'Desactiva primero la ficha de tesorería'); END""")
        c.execute('PRAGMA user_version=49')
    g['migrate']=migrate
    for method,path,fn in [('GET','treasury/options',options),('GET','treasury/accounts',listing),('POST','treasury/accounts',create),
      ('PUT','treasury/accounts/{i}',update),('GET','treasury/methods',methods),('POST','treasury/methods',create_method),
      ('PUT','treasury/methods/{i}',update_method),('GET','treasury/balances',balances)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'tesoreria',write);return u

def iban_of(v):
    # Supports Spanish IBAN only in this initial EUR treasury release.
    if not isinstance(v,str):raise HTTPException(422,'IBAN español obligatorio')
    v=re.sub(r'\s+','',v).upper()
    if not re.fullmatch(r'ES[0-9]{22}',v):raise HTTPException(422,'IBAN español de 24 caracteres obligatorio')
    moved=v[4:]+v[:4]
    digits=''.join(str(ord(k)-55) if k.isalpha() else k for k in moved)
    if int(digits)%97!=1:raise HTTPException(422,'Dígitos de control IBAN inválidos')
    return v

def bic_of(v):
    if v in (None,''):return None
    if not isinstance(v,str):raise HTTPException(422,'BIC inválido')
    v=re.sub(r'\s+','',v).upper()
    if not re.fullmatch(r'[A-Z]{4}ES[A-Z0-9]{2}([A-Z0-9]{3})?',v):raise HTTPException(422,'BIC español inválido')
    return v

def code_of(d):
    code=value(d,'code',40).upper()
    if not re.fullmatch(r'[A-Z0-9_-]+',code):raise HTTPException(422,'Código alfanumérico, guion o guion bajo')
    return code

def center_of(c,co,d):
    i=d.get('center_id')
    if i is not None:
        if type(i) is not int:raise HTTPException(422,'Centro inválido')
        one(c,'SELECT id FROM centers WHERE company_id=? AND id=? AND active=1',(co,i))
    return i

def linked_account(c,co,i,kind,active=True):
    if type(i) is not int:raise HTTPException(422,'Subcuenta contable obligatoria')
    a=one(c,'SELECT * FROM accounting_accounts WHERE company_id=? AND id=?',(co,i))
    if len(a['code'])<=3 or not a['code'].startswith(KINDS[kind]) or (active and not a['active']):raise HTTPException(422,'Subcuenta contable incompatible o inactiva')
    return a

def metadata(c,co,d,kind):
    name=value(d,'name',150);center=center_of(c,co,d)
    if kind=='caja':
        if any(d.get(k) not in (None,'') for k in ('iban','bic','bank_name')):raise HTTPException(422,'Una caja no tiene datos bancarios')
        return name,center,None,''
    return name,center,bic_of(d.get('bic')),value(d,'bank_name',150,False)

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'accounts':rows(c,"""SELECT id,code,name FROM accounting_accounts a WHERE company_id=? AND active=1 AND length(code)>3 AND substr(code,1,3) IN ('570','572','574')
          AND NOT EXISTS(SELECT 1 FROM treasury_accounts t WHERE t.company_id=a.company_id AND t.account_id=a.id) ORDER BY code""",(co,)),
          'centers':rows(c,'SELECT id,code,name FROM centers WHERE company_id=? AND active=1 ORDER BY code',(co,)),
          'years':rows(c,'SELECT id,label,start_date,end_date,status FROM accounting_years WHERE company_id=? ORDER BY start_date DESC',(co,))}

def listing(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return rows(c,"""SELECT t.*,a.code account_code,a.name account_name,a.active account_active,z.name center_name FROM treasury_accounts t
          JOIN accounting_accounts a ON a.id=t.account_id AND a.company_id=t.company_id
          LEFT JOIN centers z ON z.id=t.center_id AND z.company_id=t.company_id WHERE t.company_id=? ORDER BY t.code""",(co,))

def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);kind=d.get('kind')
        if not isinstance(kind,str) or kind not in KINDS:raise HTTPException(422,'Tipo de cuenta inválido')
        code=code_of(d);a=linked_account(c,co,d.get('account_id'),kind)
        name,center,bic,bank=metadata(c,co,d,kind)
        iban=iban_of(d.get('iban')) if kind=='banco' else None
        if c.execute('SELECT 1 FROM treasury_accounts WHERE company_id=? AND (code=? OR account_id=? OR iban=?)',(co,code,a['id'],iban)).fetchone():raise HTTPException(409,'Código, subcuenta o IBAN ya registrados')
        i=c.execute("""INSERT INTO treasury_accounts(company_id,code,name,kind,account_id,center_id,iban,bic,bank_name,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?)""",(co,code,name,kind,a['id'],center,iban,bic,bank,u['id'])).lastrowid
        audit(c,u,co,'treasury.account.create',i);return {'id':i,'revision':0}

def revision(d,x):
    if type(d.get('revision')) is not int or d['revision']!=x['revision']:raise HTTPException(409,'Revisión desactualizada')
    if type(d.get('active')) is not bool:raise HTTPException(422,'Estado activo obligatorio')
    return int(d['active'])

def update(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=one(c,'SELECT * FROM treasury_accounts WHERE company_id=? AND id=?',(co,i))
        active=revision(d,x);kind=x['kind']
        for k in ('code','kind','account_id','iban'):
            if k in d and d[k]!=x[k]:raise HTTPException(422,'Identidad contable o IBAN inmutables')
        name,center,bic,bank=metadata(c,co,{**d,'iban':None if kind=='caja' else x['iban']},kind)
        linked_account(c,co,x['account_id'],kind,bool(active))
        if (not active or center!=x['center_id']) and c.execute("""SELECT 1 FROM treasury_sepa_batches b WHERE b.company_id=? AND b.treasury_id=?
          AND NOT EXISTS(SELECT 1 FROM treasury_sepa_cancellations z WHERE z.batch_id=b.id)""",(co,i)).fetchone():raise HTTPException(409,'Cancela las reservas activas antes de desactivar o cambiar el centro del banco')
        if not active and c.execute('SELECT 1 FROM treasury_methods WHERE company_id=? AND treasury_id=? AND active=1',(co,i)).fetchone():raise HTTPException(409,'Desactiva primero los medios asociados')
        c.execute('UPDATE treasury_accounts SET name=?,center_id=?,bic=?,bank_name=?,active=?,revision=revision+1 WHERE id=?',(name,center,bic,bank,active,i))
        audit(c,u,co,'treasury.account.update',i);return {'revision':x['revision']+1}

def method_target(c,co,d,kind,active=True):
    i=d.get('treasury_id')
    if i is None:
        if kind in ('transferencia','domiciliacion','efectivo','cheque'):raise HTTPException(422,'Cuenta de tesorería obligatoria')
        return None
    if type(i) is not int:raise HTTPException(422,'Cuenta inválida')
    a=one(c,'SELECT * FROM treasury_accounts WHERE company_id=? AND id=?',(co,i))
    if (active and not a['active']) or (kind=='efectivo' and a['kind']!='caja') or (kind in ('transferencia','domiciliacion','cheque','tarjeta') and a['kind']!='banco'):raise HTTPException(422,'Cuenta incompatible o inactiva')
    if active:linked_account(c,co,a['account_id'],a['kind'])
    return i

def methods(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return rows(c,"""SELECT m.*,t.code treasury_code,t.name treasury_name FROM treasury_methods m
          LEFT JOIN treasury_accounts t ON t.id=m.treasury_id AND t.company_id=m.company_id WHERE m.company_id=? ORDER BY m.code""",(co,))

def create_method(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);kind=d.get('kind')
        if kind not in METHODS:raise HTTPException(422,'Medio de pago inválido')
        code=code_of(d);name=value(d,'name',150);target=method_target(c,co,d,kind)
        if c.execute('SELECT 1 FROM treasury_methods WHERE company_id=? AND code=?',(co,code)).fetchone():raise HTTPException(409,'Código ya registrado')
        i=c.execute('INSERT INTO treasury_methods(company_id,code,name,kind,treasury_id,created_by) VALUES(?,?,?,?,?,?)',(co,code,name,kind,target,u['id'])).lastrowid
        audit(c,u,co,'treasury.method.create',i);return {'id':i,'revision':0}

def update_method(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=one(c,'SELECT * FROM treasury_methods WHERE company_id=? AND id=?',(co,i))
        active=revision(d,x)
        if any(k in d and d[k]!=x[k] for k in ('code','kind')):raise HTTPException(422,'Identidad de medio inmutable')
        target=method_target(c,co,d,x['kind'],bool(active));name=value(d,'name',150)
        c.execute('UPDATE treasury_methods SET name=?,treasury_id=?,active=?,revision=revision+1 WHERE id=?',(name,target,active,i))
        audit(c,u,co,'treasury.method.update',i);return {'revision':x['revision']+1}

def balances(co:int,r:Request,year_id:int,end:str|None=None,as_of:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        y=get_year(c,co,year_id);saved=get_saved(c,co,year_id)
        archived=bool(saved and (end is None or end==y['end_date']) and as_of is None)
        if archived:as_of=saved['preclose_number']
        meta,where,args=scope(c,co,year_id,None,end,None,as_of)
        found=rows(c,f"""SELECT l.account_id,SUM(l.debit) debit,SUM(l.credit) credit
          FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id JOIN accounting_accounts a ON a.id=l.account_id AND a.company_id=j.company_id
          WHERE {where} AND substr(a.code,1,3) IN ('570','572','574') GROUP BY l.account_id""",args)
        amounts={x['account_id']:x for x in found}
        result=[]
        for t in rows(c,"""SELECT t.id,t.code,t.name,t.kind,t.active,t.account_id,a.code account_code,a.active account_active,t.center_id
          FROM treasury_accounts t JOIN accounting_accounts a ON a.id=t.account_id AND a.company_id=t.company_id WHERE t.company_id=? ORDER BY t.code""",(co,)):
            x=amounts.pop(t['account_id'],{'debit':0,'credit':0})
            result.append({**t,'debit':x['debit'],'credit':x['credit'],'balance':x['debit']-x['credit']})
        unmapped=[]
        for i,x in amounts.items():
            a=one(c,'SELECT code,name FROM accounting_accounts WHERE company_id=? AND id=?',(co,i))
            if x['debit'] or x['credit']:unmapped.append({'account_id':i,**dict(a),'debit':x['debit'],'credit':x['credit'],'balance':x['debit']-x['credit']})
        return {**meta,'accounts':result,'unmapped':unmapped,'total_mapped':sum(x['balance'] for x in result),'total_unmapped':sum(x['balance'] for x in unmapped),
          'archived_preclose':archived,'currency':'EUR','source':'posted_journal','bank_connected':False,'payments_enabled':False,'payment_recording_enabled':True,'receipt_recording_enabled':True,'bank_execution_enabled':False,
          'warnings':['Saldo contable por subcuenta exacta, no saldo bancario confirmado. Incluye cuentas inactivas.','El centro asignado es organizativo: el saldo incluye todos los movimientos de la subcuenta en la empresa.','Registro contable de cobros y pagos disponible; sin conexión bancaria, ejecución de pagos ni conciliación.']}
