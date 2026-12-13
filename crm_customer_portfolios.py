"""Direct customer portfolios, independent of opportunity ownership and ACL."""
from fastapi import Request,HTTPException
from crm_opportunities import access
from crm_teams import admin,team
from crm_acl import require_global

def register_portfolios(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_customer_assignment_events(
            company_id INTEGER NOT NULL REFERENCES companies(id),
            contact_id INTEGER NOT NULL REFERENCES contacts(id),
            revision INTEGER NOT NULL CHECK(revision>0),team_id INTEGER,
            owner_id INTEGER REFERENCES users(id),reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 500),
            actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY(company_id,contact_id,revision),
            FOREIGN KEY(company_id,team_id) REFERENCES crm_teams(company_id,id),
            CHECK((team_id IS NULL)=(owner_id IS NULL)))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_customer_assignment_no_{op.lower()}
              BEFORE {op} ON crm_customer_assignment_events
              BEGIN SELECT RAISE(ABORT,'Historial de cartera protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_customer_assignment_scope BEFORE INSERT ON crm_customer_assignment_events
          WHEN NOT EXISTS(SELECT 1 FROM contacts t WHERE t.company_id=NEW.company_id AND t.id=NEW.contact_id AND t.kind='cliente')
          OR NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_customer_assignment_events e
          WHERE e.company_id=NEW.company_id AND e.contact_id=NEW.contact_id),1)
          BEGIN SELECT RAISE(ABORT,'Cliente o revisión incompatible'); END""")
        c.execute('PRAGMA user_version=100')
    g['migrate']=migrate
    root='/api/c/{co}/crm/customer-portfolios'
    for method,suffix,fn in [('GET','',listing),('GET','/{i}',detail),('PUT','/{i}',assign)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def client(c,co,i):
    return one(c,"SELECT id,name,active FROM contacts WHERE company_id=? AND id=? AND kind='cliente'",(co,i))

def available(c,co,t):
    return bool(t['active'] and t['leader_id'] in t['eligible_members'] and
        (t['center_id'] is None or c.execute('SELECT 1 FROM centers WHERE company_id=? AND id=? AND active=1',(co,t['center_id'])).fetchone() is not None))

def current(c,co,i):
    r=c.execute('SELECT * FROM crm_customer_assignment_events WHERE company_id=? AND contact_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
    return dict(r) if r else {'contact_id':i,'revision':0,'team_id':None,'owner_id':None}

def status(c,co,customer,a):
    if a['team_id'] is None:return 'unassigned'
    t=team(c,co,a['team_id'])
    return 'effective' if customer['active'] and available(c,co,t) and a['owner_id'] in t['eligible_members'] else 'review'

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co);customer=client(c,co,i);a=current(c,co,i)
        return {'customer':dict(customer),'assignment':{**a,'status':status(c,co,customer,a)},
            'history':rows(c,'SELECT * FROM crm_customer_assignment_events WHERE company_id=? AND contact_id=? ORDER BY revision DESC LIMIT 100',(co,i))}

def assign(co:int,i:int,r:Request,d:dict):
    if set(d)!={'team_id','owner_id','revision','reason'} or type(d['revision']) is not int or d['revision']<0:
        raise HTTPException(422,'Asignación inválida')
    if any(d[k] is not None and (type(d[k]) is not int or d[k]<=0) for k in ('team_id','owner_id')):
        raise HTTPException(422,'Identificador inválido')
    if (d['team_id'] is None)!=(d['owner_id'] is None) or not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:
        raise HTTPException(422,'Indica equipo, comercial y motivo o desasigna ambos')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);customer=client(c,co,i);old=current(c,co,i)
        if old['revision']!=d['revision']:raise HTTPException(409,'Revisión modificada')
        if (old['team_id'],old['owner_id'])==(d['team_id'],d['owner_id']):raise HTTPException(409,'Sin cambios')
        if d['team_id'] is not None:
            t=team(c,co,d['team_id'])
            if not customer['active'] or not available(c,co,t) or d['owner_id'] not in t['eligible_members']:
                raise HTTPException(409,'Cliente, equipo o comercial no disponible')
        rev=old['revision']+1
        c.execute("""INSERT INTO crm_customer_assignment_events(company_id,contact_id,revision,team_id,owner_id,reason,actor)
          VALUES(?,?,?,?,?,?,?)""",(co,i,rev,d['team_id'],d['owner_id'],d['reason'].strip(),u['id']))
        audit(c,u,co,'crm.customer.assignment',f'{i}/{rev}')
        return {'id':i,'revision':rev}

def listing(co:int,r:Request,q:str='',team_id:int|None=None,owner_id:int|None=None,scope:str='all',offset:int=0):
    if len(q)>150 or scope not in ('all','effective','review','unassigned') or not 0<=offset<=100000:
        raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        if team_id is not None:team(c,co,team_id)
        ts={}
        for h in rows(c,'SELECT id FROM crm_teams WHERE company_id=? ORDER BY code,id',(co,)):
            t=team(c,co,h['id']);ts[t['id']]={**t,'available':available(c,co,t)}
        users=rows(c,'SELECT u.id,u.email FROM users u JOIN memberships m ON m.user_id=u.id WHERE m.company_id=? ORDER BY u.email,u.id',(co,))
        names={v['id']:v['email'] for v in users}
        sql="""SELECT t.id,t.name,t.active,a.team_id,a.owner_id,COALESCE(a.revision,0) revision
          FROM contacts t LEFT JOIN crm_customer_assignment_events a ON a.company_id=t.company_id AND a.contact_id=t.id
          AND a.revision=(SELECT MAX(x.revision) FROM crm_customer_assignment_events x WHERE x.company_id=t.company_id AND x.contact_id=t.id)
          WHERE t.company_id=? AND t.kind='cliente'"""
        args=[co]
        if q.strip():sql+=' AND instr(lower(t.name),lower(?))>0';args.append(q.strip())
        if team_id is not None:sql+=' AND a.team_id=?';args.append(team_id)
        if owner_id is not None:sql+=' AND a.owner_id=?';args.append(owner_id)
        counts={'effective':0,'review':0,'unassigned':0};page=[];n=0
        for row in c.execute(sql+' ORDER BY t.name,t.id',args):
            x=dict(row);t=ts.get(x['team_id'])
            s='unassigned' if x['team_id'] is None else 'effective' if x['active'] and t and t['available'] and x['owner_id'] in t['eligible_members'] else 'review'
            counts[s]+=1
            if scope!='all' and scope!=s:continue
            if offset<=n<offset+100:
                page.append({**x,'status':s,'team_name':t['name'] if t else None,'owner_name':names.get(x['owner_id'])})
            n+=1
        return {'items':page,'count':n,'counts':counts,'offset':offset,'page_size':100,
          'teams':[{'id':t['id'],'name':t['name'],'active':t['active'],'available':t['available'],'eligible_members':t['eligible_members']} for t in ts.values()],
          'owners':users,'note':'Cartera directa de clientes. No cambia la asignación de oportunidades, no concede permisos y no acredita consentimiento de comunicaciones.'}
