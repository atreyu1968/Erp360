"""Atomic internal closing and opening of contiguous accounting years."""
import json
from datetime import timedelta
from fastapi import Request,HTTPException
from accounting_periods import get_year,parse_date,calendar_periods,event
from accounting_journal import normalize,insert,finalize,get_entry,fingerprint
from accounting_trial_balance import calculate
from accounting_statements import build,BMAP,PMAP
from accounting_adjustments import plan_schedule
from accounting_assets import schedule
from accounting_bridge import digest
from fiscal_issuance_lab import canonical,key_of

def register_year_end(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','role','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_year_closings(
            id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
            year_id INTEGER NOT NULL,next_year_id INTEGER NOT NULL,
            preclose_number INTEGER NOT NULL CHECK(preclose_number>=0),
            data TEXT NOT NULL,data_hash TEXT NOT NULL,request_key TEXT NOT NULL,request_data TEXT NOT NULL,
            created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(company_id,year_id) REFERENCES accounting_years(company_id,id),
            FOREIGN KEY(company_id,next_year_id) REFERENCES accounting_years(company_id,id),
            CHECK(year_id<>next_year_id),UNIQUE(company_id,year_id),UNIQUE(company_id,next_year_id),UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_year_closing_entries(
            closing_id INTEGER NOT NULL REFERENCES accounting_year_closings(id),entry_id INTEGER NOT NULL REFERENCES journal_entries(id),
            kind TEXT NOT NULL CHECK(kind IN ('regularizacion','cierre','apertura')),
            PRIMARY KEY(closing_id,entry_id),UNIQUE(entry_id))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS closing_entry_tenant BEFORE INSERT ON accounting_year_closing_entries
            WHEN NOT EXISTS(SELECT 1 FROM accounting_year_closings x JOIN journal_entries j ON j.id=NEW.entry_id AND j.company_id=x.company_id
              JOIN accounting_years y ON y.id=j.year_id AND y.company_id=x.company_id
              WHERE x.id=NEW.closing_id AND j.status='contabilizado'
              AND ((NEW.kind='apertura' AND j.year_id=x.next_year_id AND j.entry_date=y.start_date)
                OR (NEW.kind IN ('regularizacion','cierre') AND j.year_id=x.year_id AND j.entry_date=y.end_date)))
            BEGIN SELECT RAISE(ABORT,'Asiento de cierre inválido'); END""")
        for table in ('accounting_year_closings','accounting_year_closing_entries'):
            for action in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{action.lower()} BEFORE {action} ON {table}
                    BEGIN SELECT RAISE(ABORT,'Cierre inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS closing_no_generic_reversal BEFORE INSERT ON journal_entries
            WHEN NEW.source_id IS NOT NULL AND EXISTS(SELECT 1 FROM accounting_year_closing_entries WHERE entry_id=NEW.source_id)
            BEGIN SELECT RAISE(ABORT,'Asiento de cierre o apertura protegido'); END""")
        c.execute('PRAGMA user_version=46')
    g['migrate']=migrate
    for method,path,fn in [('GET','accounting/year-end/{i}',detail),('POST','accounting/year-end/{i}/preview',preview),('POST','accounting/year-end/{i}/close',close)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'contabilidad',write)
    if write:role(c,u,co,{'admin'})
    return u

def get_saved(c,co,i):
    x=c.execute('SELECT * FROM accounting_year_closings WHERE company_id=? AND year_id=?',(co,i)).fetchone()
    if not x:return None
    if digest(x['data'])!=x['data_hash']:raise HTTPException(409,'Huella de cierre incoherente')
    data=json.loads(x['data'])
    entries=rows(c,"""SELECT e.kind,j.id,j.year_id,j.number,j.entry_date,j.center_id,j.posted_hash
        FROM accounting_year_closing_entries e JOIN journal_entries j ON j.id=e.entry_id
        WHERE e.closing_id=? ORDER BY j.id""",(x['id'],))
    if entries!=data['entries']:raise HTTPException(409,'Vínculos de cierre incoherentes')
    return {'id':x['id'],'next_year_id':x['next_year_id'],'preclose_number':x['preclose_number'],'data_hash':x['data_hash'],**data}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);y=get_year(c,co,i)
        return {'year':dict(y),'closing':get_saved(c,co,i)}

def plan(c,co,i,d):
    y=get_year(c,co,i);n=d.get('next_year_id')
    if type(n) is not int or n==i:raise HTTPException(422,'Ejercicio siguiente obligatorio')
    z=get_year(c,co,n)
    if y['status']!='abierto' or z['status']!='abierto' or parse_date(z['start_date'])!=parse_date(y['end_date'])+timedelta(days=1):raise HTTPException(409,'Ejercicios abiertos y consecutivos obligatorios')
    if c.execute("""SELECT 1 FROM accounting_years y WHERE y.company_id=? AND y.end_date<? AND EXISTS(
      SELECT 1 FROM journal_entries j WHERE j.company_id=y.company_id AND j.year_id=y.id AND j.status='contabilizado')
      AND NOT EXISTS(SELECT 1 FROM accounting_year_closings x WHERE x.company_id=y.company_id AND x.year_id=y.id)""",(co,y['start_date'])).fetchone():raise HTTPException(409,'Existe un ejercicio anterior con movimientos sin cierre y apertura')
    ps=rows(c,'SELECT * FROM accounting_periods WHERE company_id=? AND year_id=? ORDER BY ordinal',(co,i))
    if [(p['ordinal'],p['start_date'],p['end_date']) for p in ps]!=calendar_periods(parse_date(y['start_date']),parse_date(y['end_date'])) or any(p['status']!='bloqueado' for p in ps[:-1]) or ps[-1]['status']!='abierto':raise HTTPException(409,'Bloquea los periodos anteriores y deja abierto el último')
    if c.execute("SELECT 1 FROM journal_entries WHERE company_id=? AND ((year_id=? AND status='borrador') OR (year_id=? AND status<>'descartado'))",(co,i,n)).fetchone():raise HTTPException(409,'Existen borradores pendientes o movimientos en el ejercicio siguiente')
    if c.execute('SELECT 1 FROM accounting_year_closings WHERE company_id=? AND (year_id=? OR next_year_id=?)',(co,i,n)).fetchone():raise HTTPException(409,'Cierre o apertura ya registrados')
    for x in c.execute('SELECT a.data,(SELECT COUNT(*) FROM accounting_adjustment_events e WHERE e.plan_id=a.id) done FROM accounting_adjustment_plans a WHERE a.company_id=?',(co,)):
        if any(m['date']<=y['end_date'] for m in plan_schedule(json.loads(x['data']))[x['done']:]):raise HTTPException(409,'Ajustes pendientes hasta el cierre')
    for x in c.execute("""SELECT a.*,(SELECT COUNT(*) FROM fixed_asset_events e WHERE e.asset_id=a.id AND e.kind='amortizacion') done FROM fixed_assets a
        WHERE a.company_id=? AND NOT EXISTS(SELECT 1 FROM fixed_asset_events e WHERE e.asset_id=a.id AND e.kind='baja')""",(co,)):
        if any(m['date']<=y['end_date'] for m in schedule(x['in_service'],x['life_months'],x['cost']-x['residual'])[x['done']:]):raise HTTPException(409,'Amortizaciones pendientes hasta el cierre')
    if c.execute("""SELECT 1 FROM accounting_external_documents d LEFT JOIN accounting_document_postings p ON p.document_id=d.id AND p.company_id=d.company_id
        LEFT JOIN journal_entries j ON j.id=p.entry_id
        WHERE d.company_id=? AND ((p.entry_id IS NULL AND d.issued<=?) OR (j.year_id=? AND NOT EXISTS(SELECT 1 FROM accounting_tax_reviews r WHERE r.company_id=d.company_id AND r.document_id=d.id)))""",(co,y['end_date'],i)).fetchone():raise HTTPException(409,'Facturas pendientes de contabilizar o clasificar fiscalmente')
    from accounting_audit import structural
    if any(structural(c,co).values()):raise HTTPException(409,'Hay incidencias estructurales: consulta Auditoría contable')
    trial=calculate(c,co,i,None,None,None,None,'exact',False);financial=build(trial)
    if not trial['balanced'] or financial['unclassified']:raise HTTPException(409,'Balance descuadrado o cuentas sin clasificación')
    # Verify original journal hashes before freezing the financial snapshot.
    for j in c.execute("SELECT * FROM journal_entries WHERE company_id=? AND year_id=? AND status='contabilizado'",(co,i)):
        ls=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))
        if fingerprint(j,ls,j['number'])!=j['posted_hash']:raise HTTPException(409,'Huella de asiento incoherente')
    groups={}
    for x in rows(c,"""SELECT j.center_id,a.id,a.code,SUM(l.debit-l.credit) net
        FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id JOIN accounting_accounts a ON a.id=l.account_id AND a.company_id=j.company_id
        WHERE j.company_id=? AND j.year_id=? AND j.status='contabilizado' GROUP BY j.center_id,a.id HAVING SUM(l.debit-l.credit)<>0
        ORDER BY j.center_id,a.code""",(co,i)):
        if x['code'][:3] not in BMAP and x['code'][:3] not in PMAP:raise HTTPException(409,'Cuenta sin clasificar por centro: '+x['code'])
        if x['code'].startswith(('8','9','129')):raise HTTPException(409,'Regulariza patrimonio neto y aplica el resultado anterior (129) por centro antes del cierre')
        groups.setdefault(x['center_id'],[]).append(x)
    result_account=one(c,"SELECT id FROM accounting_accounts WHERE company_id=? AND code='129' AND active=1",(co,))['id'] if any(x['code'][0] in '67' for ls in groups.values() for x in ls) else None
    stages={'regularizacion':[],'cierre':[],'apertura':[]}
    def legs(acc,net,concept):
        # Split large values without changing sign; standard journal limits remain in force.
        out=[]
        while net:
            v=min(abs(net),10**12)*(1 if net>0 else -1)
            out.append({'account_id':acc,'concept':concept,'debit':max(v,0),'credit':max(-v,0)})
            net-=v
        return out
    def add(kind,day,center,items):
        if not items:return
        if len(items)>100:raise HTTPException(409,'Más de 100 partidas por asiento y centro; cierre masivo pendiente')
        if sum(l['debit']-l['credit'] for l in items):raise HTTPException(409,'Propuesta descuadrada')
        stages[kind].append(normalize(c,co,{'date':day,'description':kind.capitalize()+' ejercicio '+y['label'],'reference':'Ciclo anual '+str(i),'center_id':center,'lines':items},n if kind=='apertura' else i))
    for center,ls in groups.items():
        gestion=[x for x in ls if x['code'][0] in '67'];pat=[(x['id'],x['net']) for x in ls if x['code'][0] in '12345']
        result=sum(x['net'] for x in gestion)
        reg=[l for x in gestion for l in legs(x['id'],-x['net'],'Regularización')]
        if result:
            reg+=legs(result_account,result,'Resultado del ejercicio');pat.append((result_account,result))
        add('regularizacion',y['end_date'],center,reg)
        add('cierre',y['end_date'],center,[l for acc,net in pat for l in legs(acc,-net,'Cierre patrimonial')])
        add('apertura',z['start_date'],center,[l for acc,net in pat for l in legs(acc,net,'Apertura patrimonial')])
    return {'year_id':i,'next_year_id':n,'year_revision':y['revision'],'next_revision':z['revision'],'preclose_number':trial['as_of'],
        'last_period_id':ps[-1]['id'],'financial':financial,'trial':trial,'stages':stages,
        'warnings':['Cierre interno irreversible. No sustituye comprobación de inventario, impuestos, deterioros, reclasificaciones y obligaciones legales.','Se conserva la dimensión centro. El ejercicio siguiente debe estar vacío de movimientos.']}

def preview(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN');access(c,r,co,True);p=plan(c,co,i,d)
        return {'proposal':p,'preview_hash':digest(canonical(p))}

def close(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);key=key_of(d);request=canonical({'year_id':i,'payload':{k:v for k,v in d.items() if k!='request_key'}})
        old=c.execute('SELECT year_id,request_data FROM accounting_year_closings WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['year_id']!=i or old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado')
            return {'closing':get_saved(c,co,i),'replayed':True}
        if d.get('confirm') is not True or d.get('reviewed_adjustments') is not True:raise HTTPException(422,'Confirma revisión completa y cierre irreversible')
        reason=value(d,'reason',300);p=plan(c,co,i,d)
        if d.get('preview_hash')!=digest(canonical(p)):raise HTTPException(409,'Propuesta de cierre desactualizada')
        entries=[]
        for kind,stage in p['stages'].items():
            for idx,s in enumerate(stage,1):
                jkey=f'year-end-{i}-{kind}-{idx}'
                if c.execute('SELECT 1 FROM journal_entries WHERE company_id=? AND (request_key=? OR post_key=?)',(co,jkey,jkey)).fetchone():raise HTTPException(409,'Identificador de asiento ocupado')
                eid=insert(c,co,u,s,jkey,canonical({'year_end':i,'kind':kind,'sequence':idx}))
                finalize(c,co,u,get_entry(c,co,eid),jkey)
                j=get_entry(c,co,eid)
                entries.append({'kind':kind,**{k:j[k] for k in ('id','year_id','number','entry_date','center_id','posted_hash')}})
        # Verify the original year is fully settled and next-year balances match the opening.
        settled=calculate(c,co,i,None,None,None,None,'exact',False)
        if not settled['balanced'] or any(x['closing_debtor'] or x['closing_creditor'] for x in settled['rows']):raise HTTPException(409,'El cierre no ha saldado todas las cuentas')
        expected={}
        for stage in p['stages']['apertura']:
            for l in stage['lines']:
                k=(stage['center_id'],l['account_id']);expected[k]=expected.get(k,0)+l['debit']-l['credit']
        actual={(x['center_id'],x['account_id']):x['net'] for x in rows(c,"""SELECT j.center_id,l.account_id,SUM(l.debit-l.credit) net
          FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id WHERE j.company_id=? AND j.year_id=? AND j.status='contabilizado'
          GROUP BY j.center_id,l.account_id HAVING SUM(l.debit-l.credit)<>0""",(co,p['next_year_id']))}
        if actual!={k:v for k,v in expected.items() if v}:raise HTTPException(409,'Apertura no coincide con saldos previstos')
        data={'proposal':p,'entries':entries,'reason':reason};raw=canonical(data)
        cid=c.execute("""INSERT INTO accounting_year_closings(company_id,year_id,next_year_id,preclose_number,data,data_hash,request_key,request_data,created_by)
            VALUES(?,?,?,?,?,?,?,?,?)""",(co,i,p['next_year_id'],p['preclose_number'],raw,digest(raw),key,request,u['id'])).lastrowid
        c.executemany('INSERT INTO accounting_year_closing_entries(closing_id,entry_id,kind) VALUES(?,?,?)',[(cid,e['id'],e['kind']) for e in entries])
        c.execute("UPDATE accounting_periods SET status='bloqueado',revision=revision+1 WHERE id=?",(p['last_period_id'],))
        event(c,u,co,i,p['last_period_id'],'bloquear','Cierre contable: '+reason)
        c.execute("UPDATE accounting_years SET status='cerrado',revision=revision+1 WHERE id=?",(i,))
        event(c,u,co,i,None,'cerrar','Cierre contable: '+reason)
        audit(c,u,co,'accounting.year.end',cid)
        return {'closing':get_saved(c,co,i),'replayed':False}
