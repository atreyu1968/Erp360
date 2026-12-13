"""Company-scoped prospect register. No outreach or marketing consent inference."""
import re
from fastapi import Request,HTTPException

STATES=('nuevo','cualificado','descartado','convertido')
TRANSITIONS={'nuevo':('nuevo','cualificado','descartado'),'cualificado':('cualificado','nuevo','descartado'),'descartado':('descartado','nuevo')}
FIELDS={'name','email','phone','source','notes','do_not_contact'}

from crm_acl import require_global

def register_crm(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit','contact_fields')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_prospects(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),name TEXT NOT NULL,
          email TEXT NOT NULL,phone TEXT NOT NULL,source TEXT NOT NULL,notes TEXT NOT NULL,
          do_not_contact INTEGER NOT NULL CHECK(do_not_contact IN (0,1)),
          state TEXT NOT NULL CHECK(state IN ('nuevo','cualificado','descartado','convertido')),
          contact_id INTEGER REFERENCES contacts(id),revision INTEGER NOT NULL DEFAULT 1 CHECK(revision>0),
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(company_id,id),
          CHECK((state='convertido')=(contact_id IS NOT NULL)))""")
        c.execute("""CREATE TABLE IF NOT EXISTS crm_prospect_events(
          company_id INTEGER NOT NULL,prospect_id INTEGER NOT NULL,revision INTEGER NOT NULL,
          state TEXT NOT NULL CHECK(state IN ('nuevo','cualificado','descartado','convertido')),
          action TEXT NOT NULL CHECK(action IN ('create','edit','convert_existing','convert_new')),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,prospect_id,revision),FOREIGN KEY(company_id,prospect_id) REFERENCES crm_prospects(company_id,id))""")
        c.execute('CREATE INDEX IF NOT EXISTS crm_prospects_state ON crm_prospects(company_id,state,id)')
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_prospect_events_no_{op.lower()} BEFORE {op} ON crm_prospect_events
              BEGIN SELECT RAISE(ABORT,'Historial CRM protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_prospect_scope BEFORE UPDATE ON crm_prospects
          WHEN NEW.company_id<>OLD.company_id OR NEW.id<>OLD.id OR NEW.created_by<>OLD.created_by OR NEW.created<>OLD.created
          OR NEW.revision<>OLD.revision+1 OR OLD.state='convertido'
          OR (NEW.contact_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM contacts t WHERE t.id=NEW.contact_id AND t.company_id=NEW.company_id AND t.kind='cliente' AND t.active=1))
          OR (NEW.state='convertido' AND OLD.state<>'cualificado')
          OR (OLD.state='descartado' AND NEW.state NOT IN ('descartado','nuevo'))
          BEGIN SELECT RAISE(ABORT,'Cambio de prospecto incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_prospect_event_sequence BEFORE INSERT ON crm_prospect_events
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_prospect_events e WHERE e.company_id=NEW.company_id AND e.prospect_id=NEW.prospect_id),1)
          OR NOT EXISTS(SELECT 1 FROM crm_prospects p WHERE p.company_id=NEW.company_id AND p.id=NEW.prospect_id AND p.revision=NEW.revision AND p.state=NEW.state)
          BEGIN SELECT RAISE(ABORT,'Secuencia CRM incompatible'); END""")
        c.execute('PRAGMA user_version=95')
    g['migrate']=migrate
    root='/api/c/{co}/crm/prospects'
    for method,suffix,fn in [('GET','',listing),('POST','',create),('GET','/{i}',detail),('PUT','/{i}',edit),('GET','/{i}/matches',matches),('POST','/{i}/convert',convert)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'crm',write);return u

def normalize(d):
    if not isinstance(d,dict) or set(d)!=FIELDS or type(d['do_not_contact']) is not bool:raise HTTPException(422,'Ficha incompatible')
    out={}
    for k,n in [('name',150),('email',254),('phone',40),('source',150),('notes',2000)]:
        v=d[k]
        if not isinstance(v,str) or len(v.strip())>n or (k=='name' and not v.strip()):raise HTTPException(422,'Campo inválido: '+k)
        out[k]=v.strip()
    if out['email'] and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',out['email']):raise HTTPException(422,'Correo inválido')
    out['email']=out['email'].lower();out['do_not_contact']=int(d['do_not_contact'])
    return out

def get(c,co,i):
    return one(c,'SELECT * FROM crm_prospects WHERE company_id=? AND id=?',(co,i))

def log(c,u,co,i,revision,state,action):
    c.execute('INSERT INTO crm_prospect_events(company_id,prospect_id,revision,state,action,actor) VALUES(?,?,?,?,?,?)',(co,i,revision,state,action,u['id']))
    audit(c,u,co,'crm.prospect.'+action,f'{i}/{revision}')

def duplicate(c,co,x,exclude=0):
    return c.execute("""SELECT 1 FROM crm_prospects WHERE company_id=? AND id<>? AND state IN ('nuevo','cualificado')
      AND (lower(trim(name))=lower(?) OR (email<>'' AND lower(email)=?)) LIMIT 1""",(co,exclude,x['name'],x['email'])).fetchone()

def listing(co:int,r:Request,state:str|None=None,q:str='',offset:int=0):
    if state is not None and state not in STATES or offset<0 or len(q)>150:raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        where='company_id=?';args=[co]
        if state is not None:where+=' AND state=?';args.append(state)
        if q.strip():where+=' AND (instr(lower(name),lower(?))>0 OR instr(lower(email),lower(?))>0)';args.extend([q.strip()]*2)
        n=c.execute('SELECT COUNT(*) FROM crm_prospects WHERE '+where,args).fetchone()[0]
        return {'items':rows(c,'SELECT id,name,email,phone,source,state,do_not_contact,contact_id,revision,updated FROM crm_prospects WHERE '+where+' ORDER BY id DESC LIMIT 100 OFFSET ?',args+[offset]),
            'count':n,'offset':offset,'counts':{k:c.execute('SELECT COUNT(*) FROM crm_prospects WHERE company_id=? AND state=?',(co,k)).fetchone()[0] for k in STATES}}

def create(co:int,r:Request,d:dict):
    x=normalize(d)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);require_global(c,u,co)
        if duplicate(c,co,x):raise HTTPException(409,'Existe un prospecto abierto con nombre o correo coincidente')
        i=c.execute("""INSERT INTO crm_prospects(company_id,name,email,phone,source,notes,do_not_contact,state,created_by)
          VALUES(?,?,?,?,?,?,?,'nuevo',?)""",(co,*[x[k] for k in ('name','email','phone','source','notes','do_not_contact')],u['id'])).lastrowid
        log(c,u,co,i,1,'nuevo','create');return {'id':i,'revision':1}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        return {'prospect':dict(get(c,co,i)),'history':rows(c,'SELECT revision,state,action,actor,created FROM crm_prospect_events WHERE company_id=? AND prospect_id=? ORDER BY revision DESC LIMIT 100',(co,i))}

def edit(co:int,i:int,r:Request,d:dict):
    if set(d)!=FIELDS|{'revision','state'} or type(d['revision']) is not int or d['state'] not in STATES:raise HTTPException(422,'Revisión inválida')
    x=normalize({k:d[k] for k in FIELDS})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);require_global(c,u,co);p=get(c,co,i)
        if p['revision']!=d['revision'] or d['state'] not in TRANSITIONS.get(p['state'],()):raise HTTPException(409,'Estado o revisión incompatible')
        if d['state'] in ('nuevo','cualificado') and duplicate(c,co,x,i):raise HTTPException(409,'Prospecto abierto coincidente')
        if all(p[k]==x[k] for k in FIELDS) and p['state']==d['state']:raise HTTPException(409,'Sin cambios')
        rev=p['revision']+1
        c.execute("""UPDATE crm_prospects SET name=?,email=?,phone=?,source=?,notes=?,do_not_contact=?,state=?,revision=?,updated=CURRENT_TIMESTAMP
          WHERE company_id=? AND id=?""",(*[x[k] for k in ('name','email','phone','source','notes','do_not_contact')],d['state'],rev,co,i))
        log(c,u,co,i,rev,d['state'],'edit');return {'revision':rev}

def matching(c,co,p):
    return rows(c,"""SELECT id,name,email,active FROM contacts WHERE company_id=? AND kind='cliente'
        AND (lower(trim(name))=lower(?) OR (email<>'' AND lower(trim(email))=?)) ORDER BY active DESC,id LIMIT 101""",(co,p['name'],p['email']))

def matches(co:int,i:int,r:Request,q:str=''):
    if len(q)>150:raise HTTPException(422,'Búsqueda demasiado larga')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co);permit(c,u,co,'clientes')
        p=get(c,co,i);found=matching(c,co,p)
        candidates=rows(c,"""SELECT id,name,email,active FROM contacts WHERE company_id=? AND kind='cliente' AND active=1
           AND (instr(lower(name),lower(?))>0 OR instr(lower(email),lower(?))>0) ORDER BY name,id LIMIT 100""",(co,q.strip(),q.strip())) if q.strip() else []
        return {'matches':found[:100],'more_matches':len(found)>100,'candidates':candidates}

def convert(co:int,i:int,r:Request,d:dict):
    if set(d)!={'revision','contact_id','confirm'} or type(d['revision']) is not int or d['confirm'] is not True or (d['contact_id'] is not None and type(d['contact_id']) is not int):raise HTTPException(422,'Conversión no confirmada')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);require_global(c,u,co);permit(c,u,co,'clientes',True);p=get(c,co,i)
        if p['revision']!=d['revision'] or p['state']!='cualificado':raise HTTPException(409,'Se requiere prospecto cualificado y revisión vigente')
        target=d['contact_id']
        if target is None:
            if matching(c,co,p):raise HTTPException(409,'Cliente coincidente: vincula un cliente existente o revisa los datos')
            target=c.execute('INSERT INTO contacts(company_id,kind,name,tax_id,email,phone,address,postcode,city,province,country,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                (co,'cliente',*contact_fields({'name':p['name'],'email':p['email'],'phone':p['phone']}))).lastrowid
            audit(c,u,co,'contact.create',target);action='convert_new'
        else:
            one(c,"SELECT id FROM contacts WHERE company_id=? AND id=? AND kind='cliente' AND active=1",(co,target));action='convert_existing'
        rev=p['revision']+1
        c.execute("UPDATE crm_prospects SET state='convertido',contact_id=?,revision=?,updated=CURRENT_TIMESTAMP WHERE company_id=? AND id=?",(target,rev,co,i))
        log(c,u,co,i,rev,'convertido',action)
        return {'id':i,'contact_id':target,'revision':rev,'do_not_contact':bool(p['do_not_contact'])}
