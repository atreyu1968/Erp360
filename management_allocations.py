"""Explicit, approved weighted allocations; never overwrite existing allocation history."""
import json,re
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from management_budgets import canonical,hash_of,label
from management_analytics import get_dimension,catalog,source,amount,snapshot,selection,validate_code

LIMIT=200
BASES=('percent','surface','workers','hours','consumption','custom')

def register_rules(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS analytic_value_parents(
          company_id INTEGER NOT NULL,dimension_id INTEGER NOT NULL,value_id INTEGER NOT NULL,parent_id INTEGER NOT NULL,
          PRIMARY KEY(company_id,dimension_id,value_id),CHECK(parent_id<value_id),
          FOREIGN KEY(company_id,dimension_id,value_id) REFERENCES analytic_values(company_id,dimension_id,id),
          FOREIGN KEY(company_id,dimension_id,parent_id) REFERENCES analytic_values(company_id,dimension_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS analytic_rules(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,dimension_id INTEGER NOT NULL,code TEXT NOT NULL,
          revision INTEGER NOT NULL CHECK(revision>0),snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(company_id,dimension_id) REFERENCES analytic_dimensions(company_id,id),
          UNIQUE(company_id,dimension_id,code,revision),UNIQUE(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS analytic_rule_approvals(
          company_id INTEGER NOT NULL,rule_id INTEGER NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),
          reason TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,rule_id),FOREIGN KEY(company_id,rule_id) REFERENCES analytic_rules(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS analytic_rule_batches(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,rule_id INTEGER NOT NULL,snapshot TEXT NOT NULL,
          digest TEXT NOT NULL CHECK(length(digest)=64),actor INTEGER NOT NULL REFERENCES users(id),
          reason TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(company_id,rule_id) REFERENCES analytic_rules(company_id,id),
          UNIQUE(company_id,digest))""")
        c.execute("""CREATE TABLE IF NOT EXISTS analytic_rule_batch_items(
          batch_id INTEGER NOT NULL REFERENCES analytic_rule_batches(id),event_id INTEGER NOT NULL UNIQUE REFERENCES analytic_allocations(id),
          PRIMARY KEY(batch_id,event_id))""")
        for table in ('analytic_value_parents','analytic_rules','analytic_rule_approvals','analytic_rule_batches','analytic_rule_batch_items'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table}
                BEGIN SELECT RAISE(ABORT,'Historial de reparto protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS analytic_rule_sequence BEFORE INSERT ON analytic_rules
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM analytic_rules WHERE company_id=NEW.company_id AND dimension_id=NEW.dimension_id AND code=NEW.code),1)
          BEGIN SELECT RAISE(ABORT,'Revisión de regla incompatible'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS analytic_rule_independence BEFORE INSERT ON analytic_rule_approvals
          WHEN NOT EXISTS(SELECT 1 FROM analytic_rules r WHERE r.company_id=NEW.company_id AND r.id=NEW.rule_id AND r.actor<>NEW.actor)
          BEGIN SELECT RAISE(ABORT,'Aprobación independiente obligatoria'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS analytic_batch_scope BEFORE INSERT ON analytic_rule_batch_items
          WHEN NOT EXISTS(SELECT 1 FROM analytic_rule_batches b JOIN analytic_rules r ON r.id=b.rule_id AND r.company_id=b.company_id
              JOIN analytic_allocations a ON a.id=NEW.event_id AND a.company_id=b.company_id AND a.dimension_id=r.dimension_id
              WHERE b.id=NEW.batch_id AND a.revision=1 AND a.actor=b.actor)
          BEGIN SELECT RAISE(ABORT,'Partida de lote incompatible'); END""")
        c.execute('PRAGMA user_version=92')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','/tree',tree),('POST','/tree',child),('GET','/options',options),('GET','',listing),
        ('POST','',create),('GET','/{i}',detail),('POST','/{i}/approve',approve),('POST','/{i}/preview',preview),
        ('POST','/{i}/apply',apply),('GET','/batches/{i}',batch_detail)]:
        app.add_api_route('/api/c/{co}/management/rules'+suffix,fn,methods=[method])

def access(c,r,co,write=False,review=False):
    u=auth(c,r);permit(c,u,co,'contabilidad');permit(c,u,co,'analitica',write)
    if review:permit(c,u,co,'analitica_aprobacion',True)
    return u

def tree(co:int,r:Request,dimension_id:int):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);get_dimension(c,co,dimension_id)
        return {'items':rows(c,"""SELECT v.id,v.code,v.name,p.parent_id FROM analytic_values v LEFT JOIN analytic_value_parents p
          ON p.company_id=v.company_id AND p.dimension_id=v.dimension_id AND p.value_id=v.id
          WHERE v.company_id=? AND v.dimension_id=? ORDER BY v.id""",(co,dimension_id))}

def child(co:int,r:Request,d:dict):
    if set(d)!={'dimension_id','parent_id','code','name'} or type(d['dimension_id']) is not int or type(d['parent_id']) is not int:raise HTTPException(422,'Jerarquía inválida')
    code,name=validate_code({k:d[k] for k in ('code','name')});dim=d['dimension_id']
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);get_dimension(c,co,dim)
        existing=catalog(c,co,dim)
        if d['parent_id'] not in {v['id'] for v in existing}:raise HTTPException(404,'Valor superior fuera de ámbito')
        if len(existing)>=1000:raise HTTPException(422,'Máximo 1000 valores')
        if code in {v['code'] for v in existing}:raise HTTPException(409,'Código duplicado')
        i=c.execute('INSERT INTO analytic_values(company_id,dimension_id,code,name,actor) VALUES(?,?,?,?,?)',(co,dim,code,name,u['id'])).lastrowid
        c.execute('INSERT INTO analytic_value_parents(company_id,dimension_id,value_id,parent_id) VALUES(?,?,?,?)',(co,dim,i,d['parent_id']))
        audit(c,u,co,'analytics.child.create',i);return {'id':i}

def split(total,weights):
    """Largest remainder, deterministic tie break on value ID. Integer arithmetic."""
    denominator=sum(x['weight'] for x in weights)
    if denominator<=0 or type(total) is not int or total<0:raise ValueError('invalid allocation')
    vals=[]
    for x in weights:
        q,rem=divmod(total*x['weight'],denominator);vals.append([x['value_id'],q,rem])
    extra=total-sum(x[1] for x in vals)
    for x in sorted(vals,key=lambda v:(-v[2],v[0]))[:extra]:x[1]+=1
    return [{'value_id':v[0],'cents':v[1]} for v in sorted(vals) if v[1]]

def normalize(c,co,dim,d):
    if set(d)!={'name','account_id','basis','valid_from','valid_to','weights'} or type(d['account_id']) is not int or d['basis'] not in BASES:raise HTTPException(422,'Regla inválida')
    name=label(d['name'],150);start=parse_date(d['valid_from']).isoformat();end=parse_date(d['valid_to']).isoformat()
    if start>end:raise HTTPException(422,'Vigencia inválida')
    acc=c.execute("SELECT id,code FROM accounting_accounts WHERE company_id=? AND id=? AND substr(code,1,1) IN ('6','7')",(co,d['account_id'])).fetchone()
    if not acc:raise HTTPException(404,'Cuenta no imputable')
    valid={x['id'] for x in catalog(c,co,dim)};seen=set();out=[]
    if not isinstance(d['weights'],list) or not 1<=len(d['weights'])<=100:raise HTTPException(422,'Entre 1 y 100 destinos')
    for x in d['weights']:
        if not isinstance(x,dict) or set(x)!={'value_id','weight'} or type(x['value_id']) is not int or type(x['weight']) is not int or not 1<=x['weight']<=10**9:raise HTTPException(422,'Peso inválido')
        if x['value_id'] not in valid:raise HTTPException(404,'Destino fuera de ámbito')
        if x['value_id'] in seen:raise HTTPException(422,'Destino duplicado')
        seen.add(x['value_id']);out.append(dict(x))
    if d['basis']=='percent' and sum(x['weight'] for x in out)!=10000:raise HTTPException(422,'Porcentajes en centésimas: total 10000')
    return {'name':name,'account_id':acc['id'],'basis':d['basis'],'valid_from':start,'valid_to':end,'weights':sorted(out,key=lambda v:v['value_id'])}

def verified(c,r):
    get_dimension(c,r['company_id'],r['dimension_id'])
    if hash_of(r['snapshot'])!=r['digest']:raise HTTPException(503,'Huella de regla inválida')
    d=json.loads(r['snapshot'])
    if normalize(c,r['company_id'],r['dimension_id'],d)!=d:raise HTTPException(503,'Regla histórica inválida')
    return d

def get_rule(c,co,i):
    v=c.execute('SELECT * FROM analytic_rules WHERE company_id=? AND id=?',(co,i)).fetchone()
    if not v:raise HTTPException(404,'Regla inexistente')
    return v

def current_approval(c,r):
    a=c.execute('SELECT * FROM analytic_rule_approvals WHERE company_id=? AND rule_id=?',(r['company_id'],r['id'])).fetchone()
    if not a or a['actor']==r['actor']:raise HTTPException(409,'Regla no aprobada')
    if c.execute("""SELECT 1 FROM analytic_rules newer JOIN analytic_rule_approvals ap ON ap.company_id=newer.company_id AND ap.rule_id=newer.id
      WHERE newer.company_id=? AND newer.dimension_id=? AND newer.code=? AND newer.revision>?""",(r['company_id'],r['dimension_id'],r['code'],r['revision'])).fetchone():
        raise HTTPException(409,'Existe una revisión aprobada posterior')
    return a

def options(co:int,r:Request,dimension_id:int):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);get_dimension(c,co,dimension_id)
        return {'values':catalog(c,co,dimension_id),'accounts':rows(c,"SELECT id,code,name FROM accounting_accounts WHERE company_id=? AND active=1 AND substr(code,1,1) IN ('6','7') ORDER BY code",(co,))}

def listing(co:int,r:Request,dimension_id:int,offset:int=0):
    if offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co);get_dimension(c,co,dimension_id)
        return {'items':rows(c,"""SELECT r.id,r.code,r.revision,r.actor,r.created,r.digest,a.actor approved_by FROM analytic_rules r
            LEFT JOIN analytic_rule_approvals a ON a.company_id=r.company_id AND a.rule_id=r.id
            WHERE r.company_id=? AND r.dimension_id=? ORDER BY r.code,r.revision DESC LIMIT 100 OFFSET ?""",(co,dimension_id,offset))}

def create(co:int,r:Request,d:dict):
    if set(d)!={'dimension_id','code','revision','rule'} or type(d['dimension_id']) is not int or type(d['revision']) is not int or not isinstance(d['code'],str) or not re.fullmatch(r'[A-Z0-9_-]{1,35}',d['code']) or not isinstance(d['rule'],dict):raise HTTPException(422,'Identidad inválida')
    dim=d['dimension_id']
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);get_dimension(c,co,dim)
        n=c.execute('SELECT COALESCE(MAX(revision),0) FROM analytic_rules WHERE company_id=? AND dimension_id=? AND code=?',(co,dim,d['code'])).fetchone()[0]
        if n!=d['revision']:raise HTTPException(409,'Revisión modificada')
        x=normalize(c,co,dim,d['rule'])
        if not c.execute('SELECT 1 FROM accounting_accounts WHERE company_id=? AND id=? AND active=1',(co,x['account_id'])).fetchone():raise HTTPException(422,'Cuenta inactiva')
        raw=canonical(x);sha=hash_of(raw)
        i=c.execute('INSERT INTO analytic_rules(company_id,dimension_id,code,revision,snapshot,digest,actor) VALUES(?,?,?,?,?,?,?)',(co,dim,d['code'],n+1,raw,sha,u['id'])).lastrowid
        audit(c,u,co,'analytics.rule.create',i);return {'id':i,'revision':n+1,'digest':sha}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);v=get_rule(c,co,i);d=verified(c,v)
        a=c.execute('SELECT actor,reason,created FROM analytic_rule_approvals WHERE company_id=? AND rule_id=?',(co,i)).fetchone()
        return {'id':i,'dimension_id':v['dimension_id'],'code':v['code'],'revision':v['revision'],'digest':v['digest'],'rule':d,'approval':dict(a) if a else None,'own':u['id']==v['actor']}

def approve(co:int,i:int,r:Request,d:dict):
    if set(d)!={'digest','reason'}:raise HTTPException(422,'Solicitud inválida')
    reason=label(d['reason'],500)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,review=True);v=get_rule(c,co,i);verified(c,v)
        if v['digest']!=d['digest']:raise HTTPException(409,'Huella modificada')
        if u['id']==v['actor']:raise HTTPException(403,'Se requiere otro responsable')
        if c.execute('SELECT 1 FROM analytic_rule_approvals WHERE company_id=? AND rule_id=?',(co,i)).fetchone():raise HTTPException(409,'Regla ya aprobada')
        if c.execute('SELECT 1 FROM analytic_rules WHERE company_id=? AND dimension_id=? AND code=? AND revision>?',(co,v['dimension_id'],v['code'],v['revision'])).fetchone():raise HTTPException(409,'Existe una revisión posterior')
        c.execute('INSERT INTO analytic_rule_approvals(company_id,rule_id,actor,reason) VALUES(?,?,?,?)',(co,i,u['id'],reason))
        audit(c,u,co,'analytics.rule.approve',i);return {'approved':True}

def prepare(c,co,i,d):
    if set(d)!={'year_id','start','end'} or type(d['year_id']) is not int:raise HTTPException(422,'Ámbito inválido')
    r=get_rule(c,co,i);rule=verified(c,r);current_approval(c,r)
    if not c.execute('SELECT 1 FROM accounting_accounts WHERE company_id=? AND id=? AND active=1',(co,rule['account_id'])).fetchone():raise HTTPException(409,'Cuenta inactiva')
    meta,where,args=selection(c,co,d['year_id'],d['start'],d['end'],None,None)
    if not rule['valid_from']<=meta['start']<=meta['end']<=rule['valid_to']:raise HTTPException(422,'Fuera de vigencia')
    dim=r['dimension_id']
    base=" FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE "+where+" AND l.account_id=?"
    args=args+[rule['account_id']]
    prior=" AND EXISTS(SELECT 1 FROM analytic_allocations a WHERE a.company_id=j.company_id AND a.dimension_id=? AND a.line_id=l.id)"
    skipped=c.execute('SELECT COUNT(*)'+base+prior,args+[dim]).fetchone()[0]
    ids=c.execute('SELECT l.id'+base+' AND NOT EXISTS(SELECT 1 FROM analytic_allocations a WHERE a.company_id=j.company_id AND a.dimension_id=? AND a.line_id=l.id) ORDER BY l.id LIMIT ?',args+[dim,LIMIT+1]).fetchall()
    if len(ids)>LIMIT:raise HTTPException(422,'Acota las fechas: máximo 200 partidas sin imputar')
    items=[]
    for v in ids:
        l,j=source(c,co,v['id']);items.append(snapshot(c,co,dim,l,j,split(abs(amount(l)),rule['weights'])))
    return {'rule_id':i,'rule_digest':r['digest'],'scope':{'year_id':d['year_id'],'start':meta['start'],'end':meta['end'],'as_of':meta['as_of']},
        'dimension_id':dim,'skipped_existing':skipped,'items':items}

def preview(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);x=prepare(c,co,i,d)
        return {'snapshot':x,'digest':hash_of(canonical(x))}

def apply(co:int,i:int,r:Request,d:dict):
    if set(d)!={'year_id','start','end','digest','reason','confirm'} or d['confirm'] is not True:raise HTTPException(422,'Confirmación obligatoria')
    reason=label(d['reason'],500)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);x=prepare(c,co,i,{k:d[k] for k in ('year_id','start','end')})
        raw=canonical(x);sha=hash_of(raw)
        if sha!=d['digest']:raise HTTPException(409,'Previsualización modificada')
        if not x['items']:raise HTTPException(409,'No hay partidas nuevas')
        b=c.execute('INSERT INTO analytic_rule_batches(company_id,rule_id,snapshot,digest,actor,reason) VALUES(?,?,?,?,?,?)',(co,i,raw,sha,u['id'],reason)).lastrowid
        for item in x['items']:
            raw_item=canonical(item)
            event=c.execute('INSERT INTO analytic_allocations(company_id,dimension_id,line_id,revision,snapshot,digest,reason,actor) VALUES(?,?,?,?,?,?,?,?)',
                (co,x['dimension_id'],item['line_id'],1,raw_item,hash_of(raw_item),reason,u['id'])).lastrowid
            c.execute('INSERT INTO analytic_rule_batch_items(batch_id,event_id) VALUES(?,?)',(b,event))
        audit(c,u,co,'analytics.rule.apply',b);return {'id':b,'count':len(x['items']),'digest':sha}

def verify_batch(c,b):
    if hash_of(b['snapshot'])!=b['digest']:raise HTTPException(503,'Huella de lote inválida')
    x=json.loads(b['snapshot']);r=get_rule(c,b['company_id'],b['rule_id']);rule=verified(c,r)
    if x['rule_id']!=r['id'] or x['rule_digest']!=r['digest'] or x['dimension_id']!=r['dimension_id']:raise HTTPException(503,'Regla de lote incompatible')
    ap=c.execute('SELECT actor FROM analytic_rule_approvals WHERE company_id=? AND rule_id=?',(b['company_id'],r['id'])).fetchone()
    if not ap or ap['actor']==r['actor']:raise HTTPException(503,'Aprobación inválida')
    events=c.execute('SELECT a.* FROM analytic_rule_batch_items t JOIN analytic_allocations a ON a.id=t.event_id WHERE t.batch_id=? ORDER BY a.line_id',(b['id'],)).fetchall()
    if len(events)!=len(x['items']) or not events:raise HTTPException(503,'Lote incompleto')
    for e,item in zip(events,x['items']):
        l,j=source(c,b['company_id'],e['line_id'])
        if e['company_id']!=b['company_id'] or e['dimension_id']!=r['dimension_id'] or e['revision']!=1 or e['actor']!=b['actor'] or e['reason']!=b['reason'] or l['account_id']!=rule['account_id'] or j['year_id']!=x['scope']['year_id'] or not x['scope']['start']<=j['entry_date']<=x['scope']['end'] or j['number']>x['scope']['as_of']:raise HTTPException(503,'Origen incompatible')
        expected=snapshot(c,b['company_id'],r['dimension_id'],l,j,split(abs(amount(l)),rule['weights']))
        if expected!=item or canonical(item)!=e['snapshot'] or hash_of(e['snapshot'])!=e['digest']:raise HTTPException(503,'Imputación incompatible')
    return x

def batch_detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);b=one(c,'SELECT * FROM analytic_rule_batches WHERE company_id=? AND id=?',(co,i))
        return {'id':i,'digest':b['digest'],'snapshot':verify_batch(c,b),'reason':b['reason'],'created':b['created']}
