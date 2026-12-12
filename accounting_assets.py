"""Fixed assets: posted acquisition, linear depreciation and retirement without proceeds."""
import calendar,json
from datetime import date,timedelta
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from accounting_journal import normalize,insert,finalize,get_entry,fingerprint
from accounting_bridge import digest
from fiscal_issuance_lab import canonical,key_of

KINDS={'20':('280','680','670','Intangible'),'21':('281','681','671','Material'),'22':('282','682','672','Inversiones inmobiliarias')}
EXCLUDED=('204','209','210','220')

def register_assets(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS fixed_assets(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          code TEXT NOT NULL,name TEXT NOT NULL,acquisition_line_id INTEGER NOT NULL REFERENCES journal_lines(id),
          asset_account_id INTEGER NOT NULL REFERENCES accounting_accounts(id),
          accumulated_account_id INTEGER NOT NULL REFERENCES accounting_accounts(id),
          expense_account_id INTEGER NOT NULL REFERENCES accounting_accounts(id),
          loss_account_id INTEGER NOT NULL REFERENCES accounting_accounts(id),
          center_id INTEGER REFERENCES centers(id),acquired TEXT NOT NULL,in_service TEXT NOT NULL,
          cost INTEGER NOT NULL CHECK(cost>0),residual INTEGER NOT NULL CHECK(residual>=0 AND residual<cost),
          life_months INTEGER NOT NULL CHECK(life_months BETWEEN 1 AND 600),
          fiscal_months INTEGER CHECK(fiscal_months BETWEEN 1 AND 600),
          acquisition_hash TEXT NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,code),UNIQUE(acquisition_line_id),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TABLE IF NOT EXISTS fixed_asset_events(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),asset_id INTEGER NOT NULL REFERENCES fixed_assets(id),
          sequence INTEGER NOT NULL CHECK(sequence>0),kind TEXT NOT NULL CHECK(kind IN ('amortizacion','baja')),
          event_date TEXT NOT NULL,amount INTEGER NOT NULL CHECK(amount>=0),
          entry_id INTEGER NOT NULL REFERENCES journal_entries(id),data TEXT NOT NULL,data_hash TEXT NOT NULL,
          request_key TEXT NOT NULL,request_data TEXT NOT NULL,created_by INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(asset_id,sequence),UNIQUE(entry_id),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS asset_tenant BEFORE INSERT ON fixed_assets WHEN NOT EXISTS(
          SELECT 1 FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id
          JOIN accounting_accounts a ON a.id=l.account_id AND a.company_id=j.company_id
          JOIN accounting_accounts b ON b.id=NEW.accumulated_account_id AND b.company_id=j.company_id
          JOIN accounting_accounts e ON e.id=NEW.expense_account_id AND e.company_id=j.company_id
          JOIN accounting_accounts z ON z.id=NEW.loss_account_id AND z.company_id=j.company_id
          WHERE l.id=NEW.acquisition_line_id AND j.company_id=NEW.company_id AND j.status='contabilizado'
          AND j.source_id IS NULL AND l.account_id=NEW.asset_account_id AND l.debit=NEW.cost AND l.credit=0
          AND j.entry_date=NEW.acquired AND j.center_id IS NEW.center_id AND j.posted_hash=NEW.acquisition_hash
          AND NOT EXISTS(SELECT 1 FROM journal_entries r WHERE r.source_id=j.id))
          BEGIN SELECT RAISE(ABORT,'Adquisición de inmovilizado inválida'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS asset_event_tenant BEFORE INSERT ON fixed_asset_events WHEN NOT EXISTS(
          SELECT 1 FROM fixed_assets a JOIN journal_entries j ON j.id=NEW.entry_id AND j.company_id=a.company_id
          WHERE a.id=NEW.asset_id AND a.company_id=NEW.company_id AND j.status='contabilizado'
          AND j.entry_date=NEW.event_date AND j.center_id IS a.center_id)
          OR NEW.sequence<>(SELECT COALESCE(MAX(sequence),0)+1 FROM fixed_asset_events WHERE asset_id=NEW.asset_id)
          OR EXISTS(SELECT 1 FROM fixed_asset_events WHERE asset_id=NEW.asset_id AND kind='baja')
          BEGIN SELECT RAISE(ABORT,'Movimiento de inmovilizado inválido'); END""")
        for table in ('fixed_assets','fixed_asset_events'):
            for action in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
                    BEGIN SELECT RAISE(ABORT,'Registro de inmovilizado inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS asset_no_generic_reversal BEFORE INSERT ON journal_entries WHEN NEW.source_id IS NOT NULL AND (
          EXISTS(SELECT 1 FROM fixed_assets a JOIN journal_lines l ON l.id=a.acquisition_line_id WHERE a.company_id=NEW.company_id AND l.entry_id=NEW.source_id)
          OR EXISTS(SELECT 1 FROM fixed_asset_events e WHERE e.company_id=NEW.company_id AND e.entry_id=NEW.source_id))
          BEGIN SELECT RAISE(ABORT,'Asiento gestionado por inmovilizado'); END""")
        c.execute('PRAGMA user_version=42')
    g['migrate']=migrate
    for method,path,fn in [('GET','accounting/assets/options',options),('GET','accounting/assets',listing),
      ('POST','accounting/assets',create),('GET','accounting/assets/{i}',detail),
      ('POST','accounting/assets/{i}/preview',preview),('POST','accounting/assets/{i}/post',post)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'contabilidad',write);return u

def account(c,co,i,prefix):
    if type(i) is not int:raise HTTPException(422,'Cuenta obligatoria')
    a=one(c,'SELECT * FROM accounting_accounts WHERE company_id=? AND id=? AND active=1',(co,i))
    if not a['code'].startswith(prefix):raise HTTPException(422,'Cuenta incompatible: '+prefix)
    return a

def acquisition(c,co,i):
    l=one(c,"""SELECT l.*,j.entry_date,j.center_id,j.posted_hash,j.number,j.year_id,j.status,j.source_id,j.id acquisition_entry_id
      FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id WHERE j.company_id=? AND l.id=?""",(co,i))
    if l['status']!='contabilizado' or l['source_id'] is not None or not l['debit'] or l['credit'] or l['account_code'][:2] not in KINDS or l['account_code'][:3] in EXCLUDED:raise HTTPException(422,'Partida de adquisición amortizable no admitida')
    if c.execute('SELECT 1 FROM journal_entries WHERE source_id=?',(l['acquisition_entry_id'],)).fetchone():raise HTTPException(409,'Adquisición revertida')
    if c.execute('SELECT 1 FROM accounting_year_closing_entries WHERE entry_id=?',(l['acquisition_entry_id'],)).fetchone():raise HTTPException(409,'Un asiento de apertura no es una adquisición nueva')
    j=get_entry(c,co,l['acquisition_entry_id']);ls=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))
    if fingerprint(j,ls,j['number'])!=j['posted_hash']:raise HTTPException(409,'Huella de adquisición incoherente')
    return l

def add_months(d,n):
    m=d.year*12+d.month-1+n;y,m=divmod(m,12);m+=1
    return date(y,m,min(d.day,calendar.monthrange(y,m)[1]))

def schedule(start,months,amount):
    """Daily straight-line allocation; cumulative rounding reaches exact total."""
    start=parse_date(start);end=add_months(start,months);days=(end-start).days;cursor=start;previous=0;result=[]
    while cursor<end:
        stop=min(end,add_months(cursor.replace(day=1),1))
        total=(amount*(stop-start).days*2+days)//(2*days)
        if total>previous:result.append({'date':(stop-timedelta(days=1)).isoformat(),'amount':total-previous,'accumulated':total})
        previous=total;cursor=stop
    return result

def options(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'accounts':rows(c,'SELECT id,code,name FROM accounting_accounts WHERE company_id=? AND active=1 ORDER BY code',(co,)),
          'acquisitions':rows(c,"""SELECT l.id,l.account_code,l.account_name,l.debit,j.entry_date,j.number,j.id entry_id,j.center_id
            FROM journal_lines l JOIN journal_entries j ON j.id=l.entry_id
            WHERE j.company_id=? AND j.status='contabilizado' AND j.source_id IS NULL AND l.debit>0
            AND substr(l.account_code,1,2) IN ('20','21','22') AND substr(l.account_code,1,3) NOT IN ('204','209','210','220')
            AND NOT EXISTS(SELECT 1 FROM accounting_year_closing_entries e WHERE e.entry_id=j.id)
            AND NOT EXISTS(SELECT 1 FROM fixed_assets a WHERE a.acquisition_line_id=l.id)
            AND NOT EXISTS(SELECT 1 FROM journal_entries z WHERE z.source_id=j.id)
            ORDER BY j.entry_date DESC,l.id DESC LIMIT 500""",(co,))}

def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d);request=canonical({k:v for k,v in d.items() if k!='request_key'})
        old=c.execute('SELECT id,request_data FROM fixed_assets WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
            return {'id':old['id'],'replayed':True}
        if d.get('confirm') is not True or type(d.get('acquisition_line_id')) is not int:raise HTTPException(422,'Confirma adquisición y ausencia de amortización previa')
        l=acquisition(c,co,d['acquisition_line_id']);cost=l['debit']
        account(c,co,l['account_id'],l['account_code'][:3])
        acc,exp,loss,_=KINDS[l['account_code'][:2]]
        a=account(c,co,d.get('accumulated_account_id'),acc);e=account(c,co,d.get('expense_account_id'),exp);z=account(c,co,d.get('loss_account_id'),loss)
        start=parse_date(d.get('in_service')).isoformat();res=d.get('residual');months=d.get('life_months');fm=d.get('fiscal_months')
        if start<l['entry_date'] or type(res) is not int or not 0<=res<cost or type(months) is not int or not 1<=months<=600 or (fm is not None and (type(fm) is not int or not 1<=fm<=600)):raise HTTPException(422,'Fecha, residual o vida útil inválidos')
        if add_months(parse_date(start),max(months,fm or 1)).year>2199:raise HTTPException(422,'Vida útil fuera del intervalo admitido')
        for m in schedule(start,months,cost-res):
            if c.execute("""SELECT 1 FROM accounting_periods p JOIN accounting_years y ON y.id=p.year_id AND y.company_id=p.company_id
              WHERE p.company_id=? AND ? BETWEEN p.start_date AND p.end_date AND (p.status='bloqueado' OR y.status='cerrado')""",(co,m['date'])).fetchone():raise HTTPException(409,'La amortización incluye un periodo bloqueado')
        code=value(d,'code',50).upper();name=value(d,'name',180)
        if c.execute('SELECT 1 FROM fixed_assets WHERE company_id=? AND (code=? OR acquisition_line_id=?)',(co,code,l['id'])).fetchone():raise HTTPException(409,'Código o adquisición ya registrados')
        i=c.execute("""INSERT INTO fixed_assets(company_id,code,name,acquisition_line_id,asset_account_id,accumulated_account_id,expense_account_id,loss_account_id,
          center_id,acquired,in_service,cost,residual,life_months,fiscal_months,acquisition_hash,request_key,request_data,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(co,code,name,l['id'],l['account_id'],a['id'],e['id'],z['id'],l['center_id'],l['entry_date'],start,cost,res,months,fm,l['posted_hash'],key,request,u['id'])).lastrowid
        audit(c,u,co,'asset.create',i);return {'id':i,'replayed':False}

def state(c,co,i):
    a=one(c,'SELECT * FROM fixed_assets WHERE company_id=? AND id=?',(co,i));l=acquisition(c,co,a['acquisition_line_id'])
    if a['acquisition_hash']!=l['posted_hash']:raise HTTPException(409,'Adquisición alterada')
    plan=schedule(a['in_service'],a['life_months'],a['cost']-a['residual'])
    events=rows(c,'SELECT * FROM fixed_asset_events WHERE company_id=? AND asset_id=? ORDER BY sequence',(co,i))
    posted=0;count=0;retired=False
    for n,e in enumerate(events,1):
        j=get_entry(c,co,e['entry_id']);ls=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))
        if digest(e['data'])!=e['data_hash'] or fingerprint(j,ls,j['number'])!=j['posted_hash'] or json.loads(j['draft'])!=json.loads(e['data'])['journal'] or e['sequence']!=n or retired:raise HTTPException(409,'Historial de activo incoherente')
        if e['kind']=='amortizacion':
            if count>=len(plan) or (e['event_date'],e['amount'])!=(plan[count]['date'],plan[count]['amount']):raise HTTPException(409,'Cuadro de amortización incoherente')
            posted+=e['amount'];count+=1
        else:retired=True
    return {'asset':dict(a),'acquisition_entry_id':l['acquisition_entry_id'],'external_document_id':(lambda x:x[0] if x else None)(c.execute('SELECT document_id FROM accounting_document_postings WHERE company_id=? AND entry_id=?',(co,l['acquisition_entry_id'])).fetchone()),
      'schedule':[{**v,'posted':n<count,'cancelled':retired and n>=count} for n,v in enumerate(plan)],'events':events,
      'accumulated':posted,'net_value':0 if retired else a['cost']-posted,'retired':retired,
      'next':None if retired or count>=len(plan) else plan[count],
      'fiscal_estimate':schedule(a['in_service'],a['fiscal_months'],a['cost']-a['residual']) if a['fiscal_months'] else None}

def listing(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return rows(c,"""SELECT a.id,a.code,a.name,a.cost,a.residual,a.in_service,a.life_months,a.center_id,
          COALESCE(SUM(CASE WHEN e.kind='amortizacion' THEN e.amount ELSE 0 END),0) accumulated,
          COALESCE(MAX(CASE WHEN e.kind='baja' THEN 1 ELSE 0 END),0) retired
          FROM fixed_assets a LEFT JOIN fixed_asset_events e ON e.asset_id=a.id AND e.company_id=a.company_id
          WHERE a.company_id=? GROUP BY a.id ORDER BY a.code""",(co,))

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return state(c,co,i)

def proposal(c,co,i,d):
    st=state(c,co,i);a=st['asset'];kind=d.get('kind')
    if st['retired']:raise HTTPException(409,'Activo dado de baja')
    day=parse_date(d.get('date')).isoformat()
    def leg(acc,amount,debit):return {'account_id':acc,'debit':amount if debit else 0,'credit':0 if debit else amount,'concept':a['code']}
    if kind=='amortizacion':
        n=st['next']
        if not n or day!=n['date']:raise HTTPException(409,'Contabiliza la siguiente cuota pendiente en orden')
        amount=n['amount'];ls=[leg(a['expense_account_id'],amount,True),leg(a['accumulated_account_id'],amount,False)]
        reason='Amortización lineal'
    elif kind=='baja':
        reason=value(d,'reason',180)
        if day<a['in_service'] or parse_date(day).day!=calendar.monthrange(parse_date(day).year,parse_date(day).month)[1] or (st['events'] and day<st['events'][-1]['event_date']) or (st['next'] and st['next']['date']<=day):raise HTTPException(409,'Baja a fin de mes tras contabilizar todas las cuotas devengadas')
        amount=st['net_value'];ls=[leg(a['asset_account_id'],a['cost'],False)]
        if st['accumulated']:ls.append(leg(a['accumulated_account_id'],st['accumulated'],True))
        if amount:ls.append(leg(a['loss_account_id'],amount,True))
    else:raise HTTPException(422,'Operación inválida')
    j=normalize(c,co,{'date':day,'description':reason+' · '+a['code'],'reference':'Inmovilizado '+a['code'],'center_id':a['center_id'],'lines':ls})
    return {'asset_id':i,'sequence':len(st['events'])+1,'kind':kind,'date':day,'amount':amount,'journal':j}

def preview(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');access(c,r,co,True);p=proposal(c,co,i,d)
        return {'proposal':p,'preview_hash':digest(canonical(p))}

def post(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d)
        request=canonical({'asset_id':i,'payload':{k:v for k,v in d.items() if k!='request_key'}})
        old=c.execute('SELECT * FROM fixed_asset_events WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['asset_id']!=i or old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
            return {'entry_id':old['entry_id'],'replayed':True}
        p=proposal(c,co,i,d);raw=canonical(p);h=digest(raw)
        if d.get('confirm') is not True or d.get('preview_hash')!=h:raise HTTPException(409,'Confirma la propuesta vigente')
        jkey='asset-'+str(i)+'-event-'+str(p['sequence'])
        if c.execute('SELECT 1 FROM journal_entries WHERE company_id=? AND (request_key=? OR post_key=?)',(co,jkey,jkey)).fetchone():raise HTTPException(409,'Identificador contable ocupado')
        eid=insert(c,co,u,p['journal'],jkey,canonical({'asset_id':i,'hash':h}))
        result=finalize(c,co,u,get_entry(c,co,eid),jkey)
        c.execute("""INSERT INTO fixed_asset_events(company_id,asset_id,sequence,kind,event_date,amount,entry_id,data,data_hash,request_key,request_data,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(co,i,p['sequence'],p['kind'],p['date'],p['amount'],eid,raw,h,key,request,u['id']))
        audit(c,u,co,'asset.'+p['kind'],i);return {'entry_id':eid,'number':result['number'],'replayed':False}
