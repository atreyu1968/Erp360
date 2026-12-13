"""Company-scoped agreement references and manually maintained salary tables."""
import re
from fastapi import Request,HTTPException
from hr_contracts import iso
from hr_periods import bounds
from payroll import access
from payroll_concepts import draft
SCOPES=('national','regional','provincial','company')
def register_agreements(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_agreements(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,label TEXT NOT NULL,
          scope TEXT NOT NULL CHECK(scope IN ('national','regional','provincial','company')),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,code),UNIQUE(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_salary_tables(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,agreement_id INTEGER NOT NULL,group_code TEXT NOT NULL,
          effective TEXT NOT NULL,label TEXT NOT NULL,base_cents INTEGER NOT NULL CHECK(base_cents BETWEEN 0 AND 100000000),
          annual_minutes INTEGER NOT NULL CHECK(annual_minutes BETWEEN 1 AND 527040),
          payments INTEGER NOT NULL CHECK(payments BETWEEN 12 AND 24),source TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,agreement_id,group_code,effective),
          FOREIGN KEY(company_id,agreement_id) REFERENCES payroll_agreements(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_agreement_assignments(
          company_id INTEGER NOT NULL,contract_id INTEGER NOT NULL,effective TEXT NOT NULL,agreement_id INTEGER NOT NULL,
          group_code TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,contract_id,effective),
          FOREIGN KEY(company_id,contract_id) REFERENCES hr_contracts(company_id,id),
          FOREIGN KEY(company_id,agreement_id) REFERENCES payroll_agreements(company_id,id))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_salary_chronology BEFORE INSERT ON payroll_salary_tables
          WHEN EXISTS(SELECT 1 FROM payroll_salary_tables WHERE company_id=NEW.company_id AND agreement_id=NEW.agreement_id
          AND group_code=NEW.group_code AND effective>=NEW.effective)
          BEGIN SELECT RAISE(ABORT,'Vigencia no posterior'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_assignment_chronology BEFORE INSERT ON payroll_agreement_assignments
          WHEN EXISTS(SELECT 1 FROM payroll_agreement_assignments WHERE company_id=NEW.company_id AND contract_id=NEW.contract_id AND effective>=NEW.effective)
          OR NOT EXISTS(SELECT 1 FROM payroll_salary_tables WHERE company_id=NEW.company_id AND agreement_id=NEW.agreement_id AND group_code=NEW.group_code AND effective<=NEW.effective)
          OR NOT EXISTS(SELECT 1 FROM hr_contracts WHERE company_id=NEW.company_id AND id=NEW.contract_id AND state='recorded')
          BEGIN SELECT RAISE(ABORT,'Asignación incompatible'); END""")
        for t in ('payroll_agreements','payroll_salary_tables','payroll_agreement_assignments'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t}
                BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute('PRAGMA user_version=76')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','/agreements/catalog',listing),('POST','/agreements/catalog',create),
      ('GET','/agreements/{j}/tables',tables),('POST','/agreements/{j}/tables',add_table),
      ('GET','/contracts/{j}/agreement',assignments),('POST','/contracts/{j}/agreement',assign),
      ('GET','/{i}/agreement-reference',reference)]:
        app.add_api_route('/api/c/{co}/payroll'+suffix,fn,methods=[method])
def code(v):
    if not isinstance(v,str) or not re.fullmatch(r'[A-Z0-9_-]{1,32}',v):raise HTTPException(422,'Código inválido')
    return v
def label(v,n=160):
    if not isinstance(v,str) or not 1<=len(v.strip())<=n or any(ord(x)<32 for x in v):raise HTTPException(422,'Texto inválido')
    return v.strip()
def effective(v):
    if not isinstance(v,str):raise HTTPException(422,'Vigencia inválida')
    day=iso(v)
    if not day.endswith('-01'):raise HTTPException(422,'Utiliza el primer día del mes')
    return day
def page(limit,offset):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
def listing(co:int,r:Request,limit:int=50,offset:int=0):
    page(limit,offset)
    with db() as c:
        access(c,r,co)
        return {'items':rows(c,'SELECT id,code,label,scope FROM payroll_agreements WHERE company_id=? ORDER BY code LIMIT ? OFFSET ?',(co,limit,offset)),
        'total':c.execute('SELECT COUNT(*) FROM payroll_agreements WHERE company_id=?',(co,)).fetchone()[0]}
def create(co:int,r:Request,d:dict):
    if set(d)!={'code','label','scope'} or d['scope'] not in SCOPES:raise HTTPException(422,'Convenio inválido')
    k=code(d['code']);n=label(d['label'])
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        if c.execute('SELECT 1 FROM payroll_agreements WHERE company_id=? AND code=?',(co,k)).fetchone():raise HTTPException(409,'Código duplicado')
        j=c.execute('INSERT INTO payroll_agreements(company_id,code,label,scope,actor) VALUES(?,?,?,?,?)',(co,k,n,d['scope'],u['id'])).lastrowid
        audit(c,u,co,'payroll.agreement.create',j);return {'id':j}
def agreement(c,co,j):
    return one(c,'SELECT * FROM payroll_agreements WHERE company_id=? AND id=?',(co,j))
def tables(co:int,j:int,r:Request,limit:int=50,offset:int=0):
    page(limit,offset)
    with db() as c:
        c.execute('BEGIN');access(c,r,co);a=agreement(c,co,j)
        return {'agreement':dict(a),'items':rows(c,'SELECT * FROM payroll_salary_tables WHERE company_id=? AND agreement_id=? ORDER BY group_code,effective DESC LIMIT ? OFFSET ?',(co,j,limit,offset)),
        'total':c.execute('SELECT COUNT(*) FROM payroll_salary_tables WHERE company_id=? AND agreement_id=?',(co,j)).fetchone()[0]}
def add_table(co:int,j:int,r:Request,d:dict):
    if set(d)!={'group_code','effective','label','base_cents','annual_minutes','payments','source'}:raise HTTPException(422,'Campos inválidos')
    k=code(d['group_code']);day=effective(d['effective']);n=label(d['label']);src=label(d['source'],500)
    for field,lo,hi in [('base_cents',0,100000000),('annual_minutes',1,527040),('payments',12,24)]:
        if type(d[field]) is not int or not lo<=d[field]<=hi:raise HTTPException(422,'Cantidad inválida')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);agreement(c,co,j)
        if c.execute('SELECT 1 FROM payroll_salary_tables WHERE company_id=? AND agreement_id=? AND group_code=? AND effective>=?',(co,j,k,day)).fetchone():raise HTTPException(409,'Vigencia no posterior')
        i=c.execute('INSERT INTO payroll_salary_tables(company_id,agreement_id,group_code,effective,label,base_cents,annual_minutes,payments,source,actor) VALUES(?,?,?,?,?,?,?,?,?,?)',(co,j,k,day,n,d['base_cents'],d['annual_minutes'],d['payments'],src,u['id'])).lastrowid
        audit(c,u,co,'payroll.salary_table.version',i);return {'id':i}
def contract(c,co,j):
    return one(c,"SELECT id,code,start_date,state FROM hr_contracts WHERE company_id=? AND id=?",(co,j))
def assignments(co:int,j:int,r:Request,limit:int=50,offset:int=0):
    page(limit,offset)
    with db() as c:
        c.execute('BEGIN');access(c,r,co);h=contract(c,co,j)
        return {'contract':dict(h),'items':rows(c,"""SELECT x.effective,x.agreement_id,a.code,a.label,x.group_code,x.created,x.actor
         FROM payroll_agreement_assignments x JOIN payroll_agreements a ON a.company_id=x.company_id AND a.id=x.agreement_id
         WHERE x.company_id=? AND x.contract_id=? ORDER BY x.effective DESC LIMIT ? OFFSET ?""",(co,j,limit,offset)),
        'total':c.execute('SELECT COUNT(*) FROM payroll_agreement_assignments WHERE company_id=? AND contract_id=?',(co,j)).fetchone()[0]}
def resolve_table(c,co,j,k,day):
    return c.execute('SELECT * FROM payroll_salary_tables WHERE company_id=? AND agreement_id=? AND group_code=? AND effective<=? ORDER BY effective DESC LIMIT 1',(co,j,k,day)).fetchone()
def assign(co:int,j:int,r:Request,d:dict):
    if set(d)!={'agreement_id','group_code','effective'} or type(d['agreement_id']) is not int:raise HTTPException(422,'Asignación inválida')
    day=effective(d['effective']);k=code(d['group_code']);aid=d['agreement_id']
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);h=contract(c,co,j);agreement(c,co,aid)
        if h['state']!='recorded':raise HTTPException(409,'Contrato no registrado')
        if not resolve_table(c,co,aid,k,day):raise HTTPException(409,'No existe tabla vigente para el grupo')
        if c.execute('SELECT 1 FROM payroll_agreement_assignments WHERE company_id=? AND contract_id=? AND effective>=?',(co,j,day)).fetchone():raise HTTPException(409,'Vigencia no posterior')
        c.execute('INSERT INTO payroll_agreement_assignments(company_id,contract_id,effective,agreement_id,group_code,actor) VALUES(?,?,?,?,?,?)',(co,j,day,aid,k,u['id']))
        audit(c,u,co,'payroll.agreement.assign',j);return {'ok':True}
def reference(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);d=draft(c,co,i);day,_,_,_=bounds(d['month'],'UTC')
        x=c.execute('SELECT * FROM payroll_agreement_assignments WHERE company_id=? AND contract_id=? AND effective<=? ORDER BY effective DESC LIMIT 1',(co,d['contract_id'],day)).fetchone()
        if not x:return {'reference':None,'as_of':day,'verified':False}
        a=agreement(c,co,x['agreement_id']);t=resolve_table(c,co,x['agreement_id'],x['group_code'],day)
        return {'reference':{'agreement_code':a['code'],'agreement_label':a['label'],'assignment_effective':x['effective'],'table':dict(t) if t else None},'as_of':day,'verified':False}
