"""Reusable marketing segments. Candidate previews are not communication authorizations."""
import json,re
from fastapi import Request,HTTPException
from crm_opportunities import access
from crm_acl import require_global
from crm_teams import admin

FIELDS={'name','criteria','active','reason'}
KEYS={'audience','q','city','province','country','source','prospect_state','contact_method','exclude_blocked'}
PAGE=100

def register_segments(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_segments(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL COLLATE NOCASE,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,id),UNIQUE(company_id,code))""")
        c.execute("""CREATE TABLE IF NOT EXISTS crm_segment_events(
          company_id INTEGER NOT NULL,segment_id INTEGER NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
          name TEXT NOT NULL,criteria_json TEXT NOT NULL CHECK(json_valid(criteria_json)),active INTEGER NOT NULL CHECK(active IN (0,1)),
          reason TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,segment_id,revision),FOREIGN KEY(company_id,segment_id) REFERENCES crm_segments(company_id,id))""")
        for t in ('crm_segments','crm_segment_events'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {t}_no_{op.lower()} BEFORE {op} ON {t}
                  BEGIN SELECT RAISE(ABORT,'Historial de segmentos protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_segment_sequence BEFORE INSERT ON crm_segment_events
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_segment_events e
          WHERE e.company_id=NEW.company_id AND e.segment_id=NEW.segment_id),1)
          BEGIN SELECT RAISE(ABORT,'Revisión incompatible'); END""")
        c.execute('PRAGMA user_version=104')
    g['migrate']=migrate
    root='/api/c/{co}/crm/segments'
    for method,suffix,fn in [('POST','/preview',preview),('GET','',listing),('POST','',create),
        ('GET','/{i}',detail),('PUT','/{i}',edit),('GET','/{i}/preview',saved_preview)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def criteria(d):
    if not isinstance(d,dict) or set(d)!=KEYS:raise HTTPException(422,'Criterios incompatibles')
    x=dict(d)
    if x['audience'] not in ('clientes','prospectos','ambos') or x['contact_method'] not in ('any','email','phone','both') or x['prospect_state'] not in ('all','nuevo','cualificado'):
        raise HTTPException(422,'Filtro inválido')
    if type(x['exclude_blocked']) is not bool:raise HTTPException(422,'Filtro de exclusión inválido')
    for k in ('q','city','province','country','source'):
        if not isinstance(x[k],str) or len(x[k].strip())>150:raise HTTPException(422,'Texto de filtro inválido')
        x[k]=x[k].strip()
    if x['audience']!='clientes' and any(x[k] for k in ('city','province','country')):
        raise HTTPException(422,'Los criterios geográficos requieren destinatarios de tipo cliente')
    if x['audience']!='prospectos' and (x['source'] or x['prospect_state']!='all'):
        raise HTTPException(422,'Origen y estado requieren destinatarios de tipo prospecto')
    return x

def normalize(d):
    if set(d)!=FIELDS:raise HTTPException(422,'Ficha incompatible')
    x=dict(d)
    for k,n in [('name',150),('reason',500)]:
        if not isinstance(x[k],str) or not 1<=len(x[k].strip())<=n:raise HTTPException(422,'Campo inválido: '+k)
        x[k]=x[k].strip()
    if type(x['active']) is not bool:raise HTTPException(422,'Estado inválido')
    x['criteria']=criteria(x['criteria'])
    return x

def candidate_query(co,x):
    parts=[];params=[]
    for typ in ('cliente','prospecto'):
        if x['audience'] not in ('ambos','clientes' if typ=='cliente' else 'prospectos'):continue
        if typ=='cliente':
            sql="""SELECT 'cliente' kind,id,name,email,phone,city,province,country,'' source,'activo' state,0 blocked
              FROM contacts WHERE company_id=? AND kind='cliente' AND active=1"""
            filters=[('city',x['city']),('province',x['province']),('country',x['country'])]
        else:
            sql="""SELECT 'prospecto' kind,id,name,email,phone,'' city,'' province,'' country,source,state,do_not_contact blocked
              FROM crm_prospects WHERE company_id=? AND state IN ('nuevo','cualificado')"""
            filters=[('source',x['source'])]
            if x['prospect_state']!='all':sql+=' AND state=?'
            if x['exclude_blocked']:sql+=' AND do_not_contact=0'
        args=[co]
        if typ=='prospecto' and x['prospect_state']!='all':args.append(x['prospect_state'])
        for col,val in filters:
            if val:sql+=' AND instr(lower('+col+'),lower(?))>0';args.append(val)
        if x['q']:sql+=' AND (instr(lower(name),lower(?))>0 OR instr(lower(email),lower(?))>0)';args.extend([x['q'],x['q']])
        if x['contact_method'] in ('email','both'):sql+=" AND length(trim(email))>0"
        if x['contact_method'] in ('phone','both'):sql+=" AND length(trim(phone))>0"
        parts.append(sql);params.extend(args)
    return ' UNION ALL '.join(parts),params

def candidates(c,co,x,offset):
    if not 0<=offset<=100000:raise HTTPException(422,'Página inválida')
    sql,args=candidate_query(co,x)
    result={k:0 for k in ('cliente','prospecto')}
    for r in c.execute('SELECT kind,COUNT(*) n FROM ('+sql+') GROUP BY kind',args):result[r['kind']]=r['n']
    items=rows(c,'SELECT * FROM ('+sql+') ORDER BY name COLLATE NOCASE,kind,id LIMIT ? OFFSET ?',args+[PAGE,offset])
    # Deliberately no inference from existing customer status or contact data.
    from crm_communications import status,CHANNELS
    for v in items:
        states={k:status(c,co,v['kind'],v['id'],k)['effective_state'] for k in CHANNELS}
        v['communication_channels']=states
        v['communication_status']='blocked' if 'blocked' in states.values() else 'documented' if 'documented' in states.values() else 'unverified'
    return {'items':items,'counts':result,'count':sum(result.values()),'offset':offset,'page_size':PAGE,
            'note':'Candidatos de segmentación. Evidencia por canal, no autorización jurídica verificada ni lista de envío. No se envían mensajes. No se presume autorización por ser cliente. Prospectos convertidos o descartados y clientes inactivos se excluyen.'}

def preview(co:int,r:Request,d:dict,offset:int=0):
    x=criteria(d)
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        return candidates(c,co,x,offset)

def get(c,co,i):
    h=one(c,'SELECT * FROM crm_segments WHERE company_id=? AND id=?',(co,i))
    e=dict(one(c,'SELECT * FROM crm_segment_events WHERE company_id=? AND segment_id=? ORDER BY revision DESC LIMIT 1',(co,i)))
    e['criteria']=json.loads(e.pop('criteria_json'));e['active']=bool(e['active'])
    return {**e,'id':h['id'],'code':h['code']}

def listing(co:int,r:Request,offset:int=0):
    if not 0<=offset<=10000:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        n=c.execute('SELECT COUNT(*) FROM crm_segments WHERE company_id=?',(co,)).fetchone()[0]
        ids=rows(c,'SELECT id FROM crm_segments WHERE company_id=? ORDER BY code,id LIMIT ? OFFSET ?',(co,PAGE,offset))
        return {'items':[get(c,co,x['id']) for x in ids],'count':n,'offset':offset,'page_size':PAGE}

def write(c,u,co,i,rev,x):
    c.execute("""INSERT INTO crm_segment_events(company_id,segment_id,revision,name,criteria_json,active,reason,actor)
      VALUES(?,?,?,?,?,?,?,?)""",(co,i,rev,x['name'],json.dumps(x['criteria'],sort_keys=True),int(x['active']),x['reason'],u['id']))
    audit(c,u,co,'crm.segment.revision',f'{i}/{rev}')
    return {'id':i,'revision':rev}

def create(co:int,r:Request,d:dict):
    if not isinstance(d.get('code'),str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,30}',d['code']):raise HTTPException(422,'Código inválido')
    x=normalize({k:v for k,v in d.items() if k!='code'})
    if not x['active']:raise HTTPException(422,'El segmento comienza activo')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co)
        if c.execute('SELECT 1 FROM crm_segments WHERE company_id=? AND code=?',(co,d['code'])).fetchone():raise HTTPException(409,'Código duplicado')
        if c.execute('SELECT COUNT(*) FROM crm_segments WHERE company_id=?',(co,)).fetchone()[0]>=1000:raise HTTPException(409,'Límite de segmentos')
        i=c.execute('INSERT INTO crm_segments(company_id,code,created_by) VALUES(?,?,?)',(co,d['code'].upper(),u['id'])).lastrowid
        return write(c,u,co,i,1,x)

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        h=rows(c,'SELECT * FROM crm_segment_events WHERE company_id=? AND segment_id=? ORDER BY revision DESC LIMIT 100',(co,i))
        for e in h:e['criteria']=json.loads(e.pop('criteria_json'))
        return {'segment':get(c,co,i),'history':h}

def edit(co:int,i:int,r:Request,d:dict):
    if type(d.get('revision')) is not int:raise HTTPException(422,'Revisión inválida')
    x=normalize({k:v for k,v in d.items() if k!='revision'})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);old=get(c,co,i)
        if old['revision']!=d['revision']:raise HTTPException(409,'Revisión modificada')
        if all(x[k]==old[k] for k in FIELDS-{'reason'}):raise HTTPException(409,'Sin cambios')
        return write(c,u,co,i,old['revision']+1,x)

def saved_preview(co:int,i:int,r:Request,offset:int=0):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co);v=get(c,co,i)
        return {**candidates(c,co,v['criteria'],offset),'segment_id':i,'revision':v['revision'],'active':v['active']}
