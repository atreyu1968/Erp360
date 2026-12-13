"""Independent analytical dimensions over immutable posted journal lines."""
import re
from fastapi import Request,HTTPException
from accounting_journal import fingerprint
from accounting_ledger import scope
from management_budgets import canonical,hash_of,label
from management_budget_core import direction

MAX_LINES=5000
MAX_SPLITS=100

def register_analytics(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS analytic_dimensions(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,name TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,code),UNIQUE(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS analytic_values(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,dimension_id INTEGER NOT NULL,code TEXT NOT NULL,name TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(company_id,dimension_id) REFERENCES analytic_dimensions(company_id,id),
          UNIQUE(company_id,dimension_id,code),UNIQUE(company_id,dimension_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS analytic_allocations(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,dimension_id INTEGER NOT NULL,line_id INTEGER NOT NULL REFERENCES journal_lines(id),
          revision INTEGER NOT NULL CHECK(revision>0),snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          reason TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(company_id,dimension_id) REFERENCES analytic_dimensions(company_id,id),
          UNIQUE(company_id,dimension_id,line_id,revision))""")
        for table in ('analytic_dimensions','analytic_values','analytic_allocations'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table}
                BEGIN SELECT RAISE(ABORT,'Historial analítico protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS analytic_allocation_scope BEFORE INSERT ON analytic_allocations
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM analytic_allocations WHERE company_id=NEW.company_id
              AND dimension_id=NEW.dimension_id AND line_id=NEW.line_id),1)
          OR NOT EXISTS(SELECT 1 FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id
              WHERE l.id=NEW.line_id AND j.company_id=NEW.company_id AND j.status='contabilizado' AND substr(l.account_code,1,1) IN ('6','7')
              AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries x WHERE x.entry_id=j.id))
          BEGIN SELECT RAISE(ABORT,'Origen analítico incompatible'); END""")
        c.execute('PRAGMA user_version=91')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','/dimensions',dimensions),('POST','/dimensions',create_dimension),
        ('POST','/dimensions/{i}/values',create_value),('GET','/lines',lines),('GET','/lines/{i}',detail),
        ('PUT','/lines/{i}',allocate),('GET','/report',report)]:
        app.add_api_route('/api/c/{co}/management/analytics'+suffix,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'contabilidad');permit(c,u,co,'analitica',write);return u

def get_dimension(c,co,i):
    v=c.execute('SELECT * FROM analytic_dimensions WHERE company_id=? AND id=?',(co,i)).fetchone()
    if not v:raise HTTPException(404,'Dimensión inexistente')
    return v

def catalog(c,co,dim):
    return [dict(v) for v in c.execute('SELECT id,code,name FROM analytic_values WHERE company_id=? AND dimension_id=? ORDER BY code',(co,dim))]

def dimensions(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'dimensions':[dict(v) for v in c.execute('SELECT id,code,name FROM analytic_dimensions WHERE company_id=? ORDER BY code',(co,))],
            'years':rows(c,'SELECT id,label,start_date,end_date FROM accounting_years WHERE company_id=? ORDER BY start_date DESC',(co,))}

def validate_code(d):
    if set(d)!={'code','name'} or not isinstance(d['code'],str) or not re.fullmatch(r'[A-Z0-9_-]{1,35}',d['code']):raise HTTPException(422,'Código inválido')
    return d['code'],label(d['name'],150)

def create_dimension(co:int,r:Request,d:dict):
    code,name=validate_code(d)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        if c.execute('SELECT 1 FROM analytic_dimensions WHERE company_id=? AND code=?',(co,code)).fetchone():raise HTTPException(409,'Código duplicado')
        if c.execute('SELECT COUNT(*) FROM analytic_dimensions WHERE company_id=?',(co,)).fetchone()[0]>=50:raise HTTPException(422,'Máximo 50 dimensiones')
        i=c.execute('INSERT INTO analytic_dimensions(company_id,code,name,actor) VALUES(?,?,?,?)',(co,code,name,u['id'])).lastrowid
        audit(c,u,co,'analytics.dimension.create',i);return {'id':i}

def create_value(co:int,i:int,r:Request,d:dict):
    code,name=validate_code(d)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);get_dimension(c,co,i)
        if c.execute('SELECT 1 FROM analytic_values WHERE company_id=? AND dimension_id=? AND code=?',(co,i,code)).fetchone():raise HTTPException(409,'Código duplicado')
        if c.execute('SELECT COUNT(*) FROM analytic_values WHERE company_id=? AND dimension_id=?',(co,i)).fetchone()[0]>=1000:raise HTTPException(422,'Máximo 1000 valores por dimensión')
        v=c.execute('INSERT INTO analytic_values(company_id,dimension_id,code,name,actor) VALUES(?,?,?,?,?)',(co,i,code,name,u['id'])).lastrowid
        audit(c,u,co,'analytics.value.create',v);return {'id':v}

def source(c,co,i):
    l=c.execute("""SELECT l.* FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id
      WHERE l.id=? AND j.company_id=? AND j.status='contabilizado' AND substr(l.account_code,1,1) IN ('6','7')
      AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries x WHERE x.entry_id=j.id)""",(i,co)).fetchone()
    if not l:raise HTTPException(404,'Partida contable no imputable')
    j=c.execute('SELECT * FROM journal_entries WHERE id=? AND company_id=?',(l['entry_id'],co)).fetchone()
    verify_entry(c,j)
    return dict(l),dict(j)

def verify_entry(c,j):
    ls=c.execute('SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],)).fetchall()
    if len(ls)<2 or sum(v['debit']-v['credit'] for v in ls) or fingerprint(j,ls,j['number'])!=j['posted_hash']:
        raise HTTPException(409,'Asiento no íntegro')

def amount(l):
    return l['debit']-l['credit'] if direction(l['account_code'])=='expense' else l['credit']-l['debit']

def normalize(c,co,dim,l,items):
    if not isinstance(items,list) or len(items)>MAX_SPLITS:raise HTTPException(422,'Máximo 100 imputaciones')
    valid={v['id'] for v in catalog(c,co,dim)};seen=set();out=[]
    for v in items:
        if not isinstance(v,dict) or set(v)!={'value_id','cents'} or type(v['value_id']) is not int or type(v['cents']) is not int or v['cents']<=0:raise HTTPException(422,'Imputación inválida')
        if v['value_id'] not in valid:raise HTTPException(404,'Valor analítico fuera de ámbito')
        if v['value_id'] in seen:raise HTTPException(422,'Valor duplicado')
        seen.add(v['value_id']);out.append(dict(v))
    if sum(v['cents'] for v in out)>abs(amount(l)):raise HTTPException(422,'La imputación supera la partida')
    return sorted(out,key=lambda v:v['value_id'])

def latest(c,co,dim,i,cut=None):
    return c.execute('SELECT * FROM analytic_allocations WHERE company_id=? AND dimension_id=? AND line_id=?'+(' AND id<=?' if cut is not None else '')+' ORDER BY revision DESC LIMIT 1',(co,dim,i)+((cut,) if cut is not None else ())).fetchone()

def snapshot(c,co,dim,l,j,items):
    return {'dimension_id':dim,'line_id':l['id'],'entry_id':j['id'],'posted_hash':j['posted_hash'],
        'signed_cents':amount(l),'items':normalize(c,co,dim,l,items)}

def verified(c,v,l,j):
    import json
    if hash_of(v['snapshot'])!=v['digest']:raise HTTPException(503,'Imputación no verificable')
    d=json.loads(v['snapshot'])
    if d!=snapshot(c,v['company_id'],v['dimension_id'],l,j,d['items']) or v['line_id']!=l['id']:raise HTTPException(503,'Imputación histórica incompatible')
    return d

def detail(co:int,i:int,r:Request,dimension_id:int):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);dim=get_dimension(c,co,dimension_id);l,j=source(c,co,i)
        v=latest(c,co,dimension_id,i);d=verified(c,v,l,j) if v else snapshot(c,co,dimension_id,l,j,[])
        return {'dimension':dict(dim),'line':l,'number':j['number'],'entry_date':j['entry_date'],'snapshot':d,
            'revision':v['revision'] if v else 0,'values':catalog(c,co,dimension_id),
            'history':rows(c,'SELECT revision,reason,actor,created,digest FROM analytic_allocations WHERE company_id=? AND dimension_id=? AND line_id=? ORDER BY revision DESC LIMIT 100',(co,dimension_id,i))}

def allocate(co:int,i:int,r:Request,d:dict):
    if set(d)!={'dimension_id','revision','items','reason'} or type(d['dimension_id']) is not int or type(d['revision']) is not int:raise HTTPException(422,'Revisión inválida')
    reason=label(d['reason'],500);dim=d['dimension_id']
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);get_dimension(c,co,dim);l,j=source(c,co,i)
        v=latest(c,co,dim,i)
        if d['revision']!=(v['revision'] if v else 0):raise HTTPException(409,'Revisión modificada')
        x=snapshot(c,co,dim,l,j,d['items'])
        if x==(verified(c,v,l,j) if v else snapshot(c,co,dim,l,j,[])):raise HTTPException(409,'Sin cambios')
        raw=canonical(x);sha=hash_of(raw);rev=d['revision']+1
        event=c.execute('INSERT INTO analytic_allocations(company_id,dimension_id,line_id,revision,snapshot,digest,reason,actor) VALUES(?,?,?,?,?,?,?,?)',
            (co,dim,i,rev,raw,sha,reason,u['id'])).lastrowid
        audit(c,u,co,'analytics.allocate',f'{i}/{dim}/{rev}');return {'revision':rev,'digest':sha,'event_id':event}

def selection(c,co,year_id,start,end,center_id,as_of):
    meta,where,args=scope(c,co,year_id,start,end,center_id,as_of)
    where+=" AND j.entry_date>=? AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries x WHERE x.entry_id=j.id)"
    return meta,where,args+[meta['start']]

def lines(co:int,r:Request,dimension_id:int,year_id:int,start:str|None=None,end:str|None=None,offset:int=0):
    if offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);dim=get_dimension(c,co,dimension_id)
        meta,where,args=selection(c,co,year_id,start,end,None,None)
        data=rows(c,"""SELECT l.id,l.account_code,l.account_name,l.debit,l.credit,j.entry_date,j.number,
          COALESCE((SELECT MAX(revision) FROM analytic_allocations a WHERE a.company_id=j.company_id AND a.dimension_id=? AND a.line_id=l.id),0) revision
          FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE """+where+"""
          AND substr(l.account_code,1,1) IN ('6','7') ORDER BY j.number,l.ordinal LIMIT 101 OFFSET ?""",[dimension_id]+args+[offset])
        return {'scope':meta,'dimension':dict(dim),'values':catalog(c,co,dimension_id),'items':data[:100],'more':len(data)>100}

def report(co:int,r:Request,dimension_id:int,year_id:int,start:str|None=None,end:str|None=None,center_id:int|None=None,as_of:int|None=None,allocation_cut:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);dim=get_dimension(c,co,dimension_id)
        return compute_report(c,co,dimension_id,year_id,start,end,center_id,as_of,allocation_cut)

def compute_report(c,co,dimension_id,year_id,start=None,end=None,center_id=None,as_of=None,allocation_cut=None):
    dim=get_dimension(c,co,dimension_id)
    meta,where,args=selection(c,co,year_id,start,end,center_id,as_of)
    maximum=c.execute('SELECT COALESCE(MAX(id),0) FROM analytic_allocations WHERE company_id=? AND dimension_id=?',(co,dimension_id)).fetchone()[0]
    if allocation_cut is None:allocation_cut=maximum
    if not 0<=allocation_cut<=maximum:raise HTTPException(422,'Corte analítico inválido')
    ids=c.execute("""SELECT l.id FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE """+where+"""
      AND substr(l.account_code,1,1) IN ('6','7') ORDER BY j.number,l.ordinal LIMIT ?""",args+[MAX_LINES+1]).fetchall()
    if len(ids)>MAX_LINES:raise HTTPException(422,'Acota el intervalo: máximo 5000 partidas')
    vals={v['id']:v for v in catalog(c,co,dimension_id)}
    groups={None:{'value_id':None,'code':'','name':'Sin imputar','income_cents':0,'expense_cents':0}}
    totals={'income_cents':0,'expense_cents':0};allocated=0
    for row in ids:
        l,j=source(c,co,row['id']);v=latest(c,co,dimension_id,l['id'],allocation_cut)
        d=verified(c,v,l,j) if v else snapshot(c,co,dimension_id,l,j,[])
        signed=amount(l);key=direction(l['account_code'])+'_cents';sign=1 if signed>=0 else -1
        totals[key]+=signed;remaining=abs(signed)
        for x in d['items']:
            value=x['value_id'];remaining-=x['cents']
            if value not in groups:groups[value]={'value_id':value,'code':vals[value]['code'],'name':vals[value]['name'],'income_cents':0,'expense_cents':0}
            groups[value][key]+=sign*x['cents']
        groups[None][key]+=sign*remaining
        if remaining==0:allocated+=1
    for v in groups.values():v['margin_cents']=v['income_cents']-v['expense_cents']
    totals['margin_cents']=totals['income_cents']-totals['expense_cents']
    if any(sum(v[k] for v in groups.values())!=totals[k] for k in totals):raise HTTPException(503,'Conciliación analítica incorrecta')
    return {'scope':meta,'dimension':dict(dim),'allocation_cut':allocation_cut,'latest_allocation_cut':maximum,'totals':totals,
        'groups':sorted(groups.values(),key=lambda v:(v['value_id'] is None,v['code'])),'line_count':len(ids),'fully_allocated_lines':allocated,
        'reconciled':True,'currency':'EUR','note':'Una sola dimensión por informe. No sumar dimensiones distintas.'}
