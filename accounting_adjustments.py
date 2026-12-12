"""Accrual accounting schedules. Explicitly reviewed postings; no fiscal issuance."""
import calendar,json
from datetime import timedelta
from fastapi import Request,HTTPException
from accounting_periods import parse_date,open_period
from accounting_journal import normalize,insert,finalize,get_entry,fingerprint
from accounting_bridge import digest
from fiscal_issuance_lab import canonical,key_of

KINDS={'gasto_anticipado':(('60','62'),'480',True,True),
       'ingreso_anticipado':(('70','75'),'485',False,True),
       'gasto_devengado':(('60','62'),('4009','4109'),True,False),
       'ingreso_devengado':(('70','75'),'4309',False,False)}

def register_adjustments(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_adjustment_plans(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          code TEXT NOT NULL,kind TEXT NOT NULL CHECK(kind IN ('gasto_anticipado','ingreso_anticipado','gasto_devengado','ingreso_devengado')),
          source_line_id INTEGER REFERENCES journal_lines(id),amount INTEGER NOT NULL CHECK(amount>0),
          data TEXT NOT NULL,data_hash TEXT NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,code),UNIQUE(source_line_id),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_adjustment_events(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),plan_id INTEGER NOT NULL REFERENCES accounting_adjustment_plans(id),
          sequence INTEGER NOT NULL CHECK(sequence>0),event_date TEXT NOT NULL,amount INTEGER NOT NULL CHECK(amount>0),
          entry_id INTEGER NOT NULL REFERENCES journal_entries(id),data TEXT NOT NULL,data_hash TEXT NOT NULL,
          request_key TEXT NOT NULL,request_data TEXT NOT NULL,created_by INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(plan_id,sequence),UNIQUE(entry_id),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS adjustment_source_tenant BEFORE INSERT ON accounting_adjustment_plans
          WHEN (NEW.kind IN ('gasto_anticipado','ingreso_anticipado') AND NOT EXISTS(
          SELECT 1 FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE l.id=NEW.source_line_id
          AND j.company_id=NEW.company_id AND j.status='contabilizado' AND j.source_id IS NULL
          AND NOT EXISTS(SELECT 1 FROM journal_entries r WHERE r.source_id=j.id)
          AND ((NEW.kind='gasto_anticipado' AND l.debit=NEW.amount AND l.credit=0) OR (NEW.kind='ingreso_anticipado' AND l.credit=NEW.amount AND l.debit=0))))
          OR (NEW.kind IN ('gasto_devengado','ingreso_devengado') AND NEW.source_line_id IS NOT NULL)
          BEGIN SELECT RAISE(ABORT,'Origen de periodificación inválido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS adjustment_event_tenant BEFORE INSERT ON accounting_adjustment_events
          WHEN NOT EXISTS(SELECT 1 FROM accounting_adjustment_plans p JOIN journal_entries j ON j.id=NEW.entry_id AND j.company_id=p.company_id
            WHERE p.id=NEW.plan_id AND p.company_id=NEW.company_id AND j.status='contabilizado' AND j.entry_date=NEW.event_date)
          OR NEW.sequence<>(SELECT COALESCE(MAX(sequence),0)+1 FROM accounting_adjustment_events WHERE plan_id=NEW.plan_id)
          BEGIN SELECT RAISE(ABORT,'Movimiento de ajuste inválido'); END""")
        for table in ('accounting_adjustment_plans','accounting_adjustment_events'):
            for action in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
                BEGIN SELECT RAISE(ABORT,'Historial de ajustes inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS adjustment_no_generic_reversal BEFORE INSERT ON journal_entries WHEN NEW.source_id IS NOT NULL AND (
          EXISTS(SELECT 1 FROM accounting_adjustment_plans p JOIN journal_lines l ON l.id=p.source_line_id WHERE p.company_id=NEW.company_id AND l.entry_id=NEW.source_id)
          OR EXISTS(SELECT 1 FROM accounting_adjustment_events e WHERE e.company_id=NEW.company_id AND e.entry_id=NEW.source_id))
          BEGIN SELECT RAISE(ABORT,'Asiento gestionado por periodificaciones'); END""")
        c.execute('PRAGMA user_version=43')
    g['migrate']=migrate
    for method,path,fn in [('GET','accounting/adjustments/options',options),('GET','accounting/adjustments',listing),
      ('POST','accounting/adjustments',create),('GET','accounting/adjustments/{i}',detail),
      ('POST','accounting/adjustments/{i}/preview',preview),('POST','accounting/adjustments/{i}/post',post)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'contabilidad',write);return u

def account(c,co,i,prefix):
    if type(i) is not int:raise HTTPException(422,'Cuenta obligatoria')
    a=one(c,'SELECT * FROM accounting_accounts WHERE company_id=? AND id=? AND active=1',(co,i))
    if not a['code'].startswith(prefix):raise HTTPException(422,'Cuenta incompatible con la operación')
    return a

def source(c,co,i):
    l=one(c,"""SELECT l.*,j.entry_date,j.center_id,j.posted_hash,j.status,j.source_id,j.id source_entry_id
      FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE j.company_id=? AND l.id=?""",(co,i))
    if l['status']!='contabilizado' or l['source_id'] is not None or c.execute('SELECT 1 FROM journal_entries WHERE source_id=?',(l['source_entry_id'],)).fetchone():raise HTTPException(409,'Asiento de origen no disponible')
    if c.execute('SELECT 1 FROM accounting_year_closing_entries WHERE entry_id=?',(l['source_entry_id'],)).fetchone():raise HTTPException(409,'Asiento de cierre o apertura protegido')
    j=get_entry(c,co,l['source_entry_id']);ls=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))
    if fingerprint(j,ls,j['number'])!=j['posted_hash']:raise HTTPException(409,'Huella de origen incoherente')
    return l

def monthly(start,end,amount):
    start=parse_date(start);end=parse_date(end)
    days=(end-start).days+1
    if not 1<=days<=3660:raise HTTPException(422,'Intervalo de servicio de hasta 3660 días')
    cursor=start;previous=0;result=[]
    while cursor<=end:
        last=min(end,cursor.replace(day=calendar.monthrange(cursor.year,cursor.month)[1]))
        total=(2*amount*(last-start).days+2*amount+days)//(2*days)
        if total>previous:result.append({'date':last.isoformat(),'amount':total-previous,'kind':'imputacion'})
        previous=total;cursor=last+timedelta(days=1)
    return result

def plan_schedule(s):
    if s['deferred']:
        return [{'date':s['initial_date'],'amount':s['amount'],'kind':'traspaso'}]+monthly(s['start'],s['end'],s['amount'])
    return [{'date':s['initial_date'],'amount':s['amount'],'kind':'devengo'},
            {'date':s['end'],'amount':s['amount'],'kind':'reversion'}]

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'accounts':rows(c,'SELECT id,code,name FROM accounting_accounts WHERE company_id=? AND active=1 ORDER BY code',(co,)),
          'centers':rows(c,'SELECT id,code,name FROM centers WHERE company_id=? AND active=1 ORDER BY code',(co,)),
          'sources':rows(c,"""SELECT l.id,l.account_id,l.account_code,l.account_name,l.debit,l.credit,j.entry_date,j.number,j.center_id
          FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE j.company_id=? AND j.status='contabilizado' AND j.source_id IS NULL
          AND ((substr(l.account_code,1,2) IN ('60','62') AND l.debit>0) OR (substr(l.account_code,1,2) IN ('70','75') AND l.credit>0))
          AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries e WHERE e.entry_id=j.id)
          AND NOT EXISTS(SELECT 1 FROM accounting_adjustment_plans p WHERE p.source_line_id=l.id)
          AND NOT EXISTS(SELECT 1 FROM accounting_adjustment_events e WHERE e.entry_id=j.id)
          AND NOT EXISTS(SELECT 1 FROM journal_entries r WHERE r.source_id=j.id) ORDER BY j.entry_date DESC,l.id DESC LIMIT 500""",(co,))}

def prepare(c,co,d):
    kind=d.get('kind')
    if kind not in KINDS or d.get('confirm') is not True:raise HTTPException(422,'Confirma el tipo y la evidencia del ajuste')
    prefixes,contra,expense,deferred=KINDS[kind]
    initial=parse_date(d.get('initial_date')).isoformat();end=parse_date(d.get('end')).isoformat()
    code=value(d,'code',50).upper();description=value(d,'description',180);evidence=value(d,'evidence',250)
    offset=account(c,co,d.get('offset_account_id'),contra)['id']
    line_id=None;source_hash=None;source_entry_id=None
    if deferred:
        line_id=d.get('source_line_id')
        if type(line_id) is not int:raise HTTPException(422,'Partida de origen obligatoria')
        l=source(c,co,line_id)
        if c.execute('SELECT 1 FROM accounting_adjustment_events WHERE entry_id=?',(l['source_entry_id'],)).fetchone():raise HTTPException(409,'No se periodifican ajustes generados')
        amount=l['debit'] if expense else l['credit']
        if not amount or initial<l['entry_date']:raise HTTPException(422,'Importe o fecha de origen incoherentes')
        acc=account(c,co,l['account_id'],prefixes)['id'];center=l['center_id'];source_hash=l['posted_hash'];source_entry_id=l['source_entry_id']
        start=parse_date(d.get('start')).isoformat()
        if initial>start:raise HTTPException(422,'Traspaso posterior al inicio del servicio')
        monthly(start,end,amount)
    else:
        if d.get('source_line_id') is not None:raise HTTPException(422,'Devengo sin partida previa')
        start=initial;amount=d.get('amount')
        if type(amount) is not int or not 0<amount<=10**12 or end<=initial:raise HTTPException(422,'Importe o fecha de reversión inválidos')
        acc=account(c,co,d.get('account_id'),prefixes)['id'];center=d.get('center_id')
        if center is not None:
            if type(center) is not int:raise HTTPException(422,'Centro inválido')
            one(c,'SELECT id FROM centers WHERE company_id=? AND id=? AND active=1',(co,center))
    return dict(code=code,kind=kind,description=description,evidence=evidence,initial_date=initial,start=start,end=end,amount=amount,
          account_id=acc,offset_account_id=offset,center_id=center,source_line_id=line_id,source_hash=source_hash,source_entry_id=source_entry_id,
          deferred=deferred,expense=expense)

def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d);request=canonical({k:v for k,v in d.items() if k!='request_key'})
        old=c.execute('SELECT id,request_data FROM accounting_adjustment_plans WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
            return {'id':old['id'],'replayed':True}
        s=prepare(c,co,d)
        open_period(c,co,s['initial_date'])
        for m in plan_schedule(s):
            if c.execute("""SELECT 1 FROM accounting_periods p JOIN accounting_years y ON y.id=p.year_id AND y.company_id=p.company_id WHERE p.company_id=? AND ? BETWEEN p.start_date AND p.end_date AND (p.status='bloqueado' OR y.status='cerrado')""",(co,m['date'])).fetchone():raise HTTPException(409,'El calendario incluye un periodo bloqueado')
        if c.execute('SELECT 1 FROM accounting_adjustment_plans WHERE company_id=? AND (code=? OR source_line_id=?)',(co,s['code'],s['source_line_id'])).fetchone():raise HTTPException(409,'Código o partida ya asignados')
        if not s['deferred']:
            # Prevent the same evidence being used twice for the same kind.
            for x in c.execute('SELECT data FROM accounting_adjustment_plans WHERE company_id=? AND kind=?',(co,s['kind'])):
                if json.loads(x['data'])['evidence']==s['evidence']:raise HTTPException(409,'Evidencia de devengo ya registrada')
        raw=canonical(s)
        i=c.execute("""INSERT INTO accounting_adjustment_plans(company_id,code,kind,source_line_id,amount,data,data_hash,request_key,request_data,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?)""",(co,s['code'],s['kind'],s['source_line_id'],s['amount'],raw,digest(raw),key,request,u['id'])).lastrowid
        audit(c,u,co,'adjustment.create',i);return {'id':i,'replayed':False}

def state(c,co,i):
    x=one(c,'SELECT * FROM accounting_adjustment_plans WHERE company_id=? AND id=?',(co,i))
    if digest(x['data'])!=x['data_hash']:raise HTTPException(409,'Plan alterado')
    s=json.loads(x['data'])
    if any(s[k]!=x[k] for k in ('code','kind','amount','source_line_id')):raise HTTPException(409,'Identidad del plan incoherente')
    if s['deferred']:
        l=source(c,co,s['source_line_id'])
        if l['posted_hash']!=s['source_hash']:raise HTTPException(409,'Origen alterado')
    schedule=plan_schedule(s)
    events=rows(c,'SELECT * FROM accounting_adjustment_events WHERE company_id=? AND plan_id=? ORDER BY sequence',(co,i))
    for n,e in enumerate(events,1):
        j=get_entry(c,co,e['entry_id']);ls=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))
        p=json.loads(e['data'])
        if n>len(schedule) or e['sequence']!=n or digest(e['data'])!=e['data_hash'] or fingerprint(j,ls,j['number'])!=j['posted_hash'] or json.loads(j['draft'])!=p['journal'] or (e['event_date'],e['amount'])!=(schedule[n-1]['date'],schedule[n-1]['amount']):raise HTTPException(409,'Historial de ajuste incoherente')
    return {'id':i,'plan':s,'events':events,'schedule':[{**v,'posted':n<len(events)} for n,v in enumerate(schedule)],
            'next':schedule[len(events)] if len(events)<len(schedule) else None,'pending_balance':s['amount']-sum(e['amount'] for e in events[1:]) if events else 0,
            'complete':len(events)==len(schedule)}

def listing(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return [state(c,co,x['id']) for x in c.execute('SELECT id FROM accounting_adjustment_plans WHERE company_id=? ORDER BY id DESC LIMIT 200',(co,))]

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return state(c,co,i)

def proposal(c,co,i,d):
    st=state(c,co,i);s=st['plan'];n=st['next']
    if not n or d.get('date')!=n['date'] or d.get('kind')!=n['kind']:raise HTTPException(409,'Solo el siguiente movimiento pendiente')
    amount=n['amount']
    # Expense deferral: debit 480 / credit expense, then reverse by service consumption.
    normal_debit=s['expense']
    if n['kind'] in ('traspaso','reversion'):normal_debit=not normal_debit
    lines=[{'account_id':s['account_id'],'concept':s['code'],'debit':amount if normal_debit else 0,'credit':0 if normal_debit else amount},
           {'account_id':s['offset_account_id'],'concept':s['code'],'debit':0 if normal_debit else amount,'credit':amount if normal_debit else 0}]
    j=normalize(c,co,{'date':n['date'],'description':n['kind']+' · '+s['description'],'reference':'Ajuste '+s['code'],'center_id':s['center_id'],'lines':lines})
    return {'plan_id':i,'sequence':len(st['events'])+1,**n,'journal':j}

def preview(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');access(c,r,co,True);p=proposal(c,co,i,d)
        return {'proposal':p,'preview_hash':digest(canonical(p))}

def post(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d)
        request=canonical({'plan_id':i,'payload':{k:v for k,v in d.items() if k!='request_key'}})
        old=c.execute('SELECT * FROM accounting_adjustment_events WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['plan_id']!=i or old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
            return {'entry_id':old['entry_id'],'replayed':True}
        p=proposal(c,co,i,d);raw=canonical(p);h=digest(raw)
        if d.get('confirm') is not True or d.get('preview_hash')!=h:raise HTTPException(409,'Confirma la propuesta vigente')
        jkey='adjustment-'+str(i)+'-event-'+str(p['sequence'])
        if c.execute('SELECT 1 FROM journal_entries WHERE company_id=? AND (request_key=? OR post_key=?)',(co,jkey,jkey)).fetchone():raise HTTPException(409,'Identificador contable ocupado')
        eid=insert(c,co,u,p['journal'],jkey,canonical({'adjustment_id':i,'hash':h}))
        result=finalize(c,co,u,get_entry(c,co,eid),jkey)
        c.execute("""INSERT INTO accounting_adjustment_events(company_id,plan_id,sequence,event_date,amount,entry_id,data,data_hash,request_key,request_data,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(co,i,p['sequence'],p['date'],p['amount'],eid,raw,h,key,request,u['id']))
        audit(c,u,co,'adjustment.post',i);return {'entry_id':eid,'number':result['number'],'replayed':False}
