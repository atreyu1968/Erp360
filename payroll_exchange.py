"""Immutable internal payroll exchange packages. Never generates official formats or sends data."""
import hashlib,json,re
from fastapi import Request,HTTPException,Response
from payroll import access
from payroll_reports import compute
from payroll_remittances import canonical
from payroll_contributions import verified as contribution_verified
from payroll_withholding import verified as withholding_verified

KINDS=('retentions_period','retentions_annual','contributions','contracts','worker_summary')
LIMIT=1000
WARNINGS={
 'retentions_period':'No es modelo 111: fecha prevista, base manual, solo nóminas; faltan pagos efectivos y otras rentas.',
 'retentions_annual':'No es modelo 190: faltan identificación fiscal, claves, subclaves, clasificación y pagos efectivos.',
 'contributions':'No es fichero RED ni SILTRA: faltan CCC, NUSS, tramos, reglas y validación oficial.',
 'contracts':'No es comunicación Contrat@: solo referencias contractuales de nóminas cerradas, no todos los eventos laborales.',
 'worker_summary':'No es certificado fiscal: solo importes simulados, sin identidad fiscal ni firma.'}
def register_exchange(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit','permit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_exchange_packages(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),code TEXT NOT NULL,
          kind TEXT NOT NULL CHECK(kind IN ('retentions_period','retentions_annual','contributions','contracts','worker_summary')),
          start_month TEXT NOT NULL,end_month TEXT NOT NULL,snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,code))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS payroll_exchange_no_{op.lower()} BEFORE {op} ON payroll_exchange_packages
              BEGIN SELECT RAISE(ABORT,'Expediente protegido'); END""")
        c.execute('PRAGMA user_version=88')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','',listing),('GET','/preview',preview),('POST','',create),('GET','/{i}',detail),('GET','/{i}/export',export)]:
        app.add_api_route('/api/c/{co}/payroll-exchange'+suffix,fn,methods=[method])
def auth(c,r,co,write=False):
    u=access(c,r,co,write);permit(c,u,co,'nominas_intercambio',write);return u
def prepare(c,co,kind,start,end):
    if kind not in KINDS:raise HTTPException(422,'Tipo de expediente inválido')
    report=compute(c,co,start,end)
    if len(report['items'])>LIMIT:raise HTTPException(422,'Máximo 1000 nóminas; acota los meses')
    items=[]
    for v in report['items']:
        calc=one(c,'SELECT * FROM payroll_calculations WHERE company_id=? AND draft_id=? AND revision=?',(co,v['draft_id'],v['calculation_revision']))
        h=one(c,'SELECT * FROM payroll_drafts WHERE company_id=? AND id=?',(co,v['draft_id']))
        row={k:v[k] for k in ('draft_id','worker_id','worker_code','month','approval_revision','approval_digest','calculation_revision')}
        if kind in ('retentions_period','retentions_annual','worker_summary'):
            wh=one(c,'SELECT * FROM payroll_withholding_simulations WHERE company_id=? AND draft_id=? AND revision=?',(co,v['draft_id'],calc['withholding_revision']))
            w=withholding_verified(wh)
            row.update({k:v[k] for k in ('gross_cents','withholding_cents','net_cents','tax_year','payment_date')})
            row.update({'manual_tax_base_cents':w['base_cents'],'manual_rate_bp':w['rate_bp'],'withholding_digest':wh['digest']})
        elif kind=='contributions':
            ct=one(c,'SELECT * FROM payroll_contribution_simulations WHERE company_id=? AND draft_id=? AND revision=?',(co,v['draft_id'],calc['contribution_revision']))
            d=contribution_verified(ct)
            row.update({'contribution_digest':ct['digest'],'worker_contributions_cents':v['worker_contributions_cents'],'employer_contributions_cents':v['employer_contributions_cents'],
                'rules':[{k:x[k] for k in ('code','base_cents','worker_ppm','employer_ppm','worker_cents','employer_cents')} for x in d['lines']]})
        else:
            orig=json.loads(h['input_snapshot'])
            row['contract']={k:orig['contract'][k] for k in ('id','code','kind','start_date','end_date','weekly_minutes','revision')}
            row['draft_digest']=h['input_digest']
        items.append(row)
    groups={}
    if kind in ('retentions_period','retentions_annual','worker_summary'):
        for row in items:
            key=(row['payment_date'][:7],) if kind=='retentions_period' else (str(row['tax_year']),str(row['worker_id']))
            if kind=='worker_summary':key=(str(row['worker_id']),str(row['tax_year']))
            g=groups.setdefault(key,{'group':list(key),'count':0,'gross_cents':0,'withholding_cents':0,'manual_tax_base_cents':0})
            g['count']+=1
            for k in ('gross_cents','withholding_cents','manual_tax_base_cents'):g[k]+=row[k]
    return {'format':'ERP360_INTERNAL_EXCHANGE_V1','kind':kind,'start':start,'end':end,'scope':'selected_accrual_months',
        'currency':'EUR','lab_only':True,'official_submission_enabled':False,'warning':WARNINGS[kind],
        'excluded_open_drafts':report['excluded_open_drafts'],'count':len(items),'items':items,'groups':[groups[k] for k in sorted(groups)]}
def digest(data):
    return hashlib.sha256(canonical(data).encode()).hexdigest()
def preview(co:int,r:Request,kind:str,start:str,end:str):
    with db() as c:
        c.execute('BEGIN');auth(c,r,co);d=prepare(c,co,kind,start,end)
        return {'snapshot':d,'digest':digest(d)}
def listing(co:int,r:Request,offset:int=0):
    if offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        auth(c,r,co)
        return {'items':rows(c,'SELECT id,code,kind,start_month,end_month,digest,actor,created FROM payroll_exchange_packages WHERE company_id=? ORDER BY id DESC LIMIT 100 OFFSET ?',(co,offset))}
def create(co:int,r:Request,d:dict):
    if set(d)!={'code','kind','start','end','digest','confirm_lab'} or d['confirm_lab'] is not True or not isinstance(d['code'],str) or not re.fullmatch(r'[A-Z0-9_-]{1,35}',d['code']) or not isinstance(d['digest'],str) or not re.fullmatch(r'[0-9a-f]{64}',d['digest']):raise HTTPException(422,'Código, huella o confirmación inválidos')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r,co,True)
        x=prepare(c,co,d['kind'],d['start'],d['end']);raw=canonical(x);sha=digest(x)
        if sha!=d['digest']:raise HTTPException(409,'Datos modificados; vuelve a previsualizar')
        if not x['count']:raise HTTPException(422,'No hay nóminas cerradas')
        if c.execute('SELECT 1 FROM payroll_exchange_packages WHERE company_id=? AND code=?',(co,d['code'])).fetchone():raise HTTPException(409,'Código duplicado')
        i=c.execute('INSERT INTO payroll_exchange_packages(company_id,code,kind,start_month,end_month,snapshot,digest,actor) VALUES(?,?,?,?,?,?,?,?)',(co,d['code'],d['kind'],d['start'],d['end'],raw,sha,u['id'])).lastrowid
        audit(c,u,co,'payroll.exchange.create',i);return {'id':i,'digest':sha}
def verified(b):
    if hashlib.sha256(b['snapshot'].encode()).hexdigest()!=b['digest']:raise HTTPException(503,'Expediente no verificable')
    d=json.loads(b['snapshot'])
    if d['kind']!=b['kind'] or d['start']!=b['start_month'] or d['end']!=b['end_month'] or d['official_submission_enabled'] is not False or d['lab_only'] is not True or d['count']!=len(d['items']) or d['format']!='ERP360_INTERNAL_EXCHANGE_V1':raise HTTPException(503,'Expediente incompatible')
    return d
def detail(co:int,i:int,r:Request):
    with db() as c:
        auth(c,r,co);b=one(c,'SELECT * FROM payroll_exchange_packages WHERE company_id=? AND id=?',(co,i))
        return {'code':b['code'],'digest':b['digest'],'snapshot':verified(b),'created':b['created']}
def export(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r,co);b=one(c,'SELECT * FROM payroll_exchange_packages WHERE company_id=? AND id=?',(co,i));d=verified(b)
        raw=canonical({'warning':'ENSAYO - NO PRESENTAR A ORGANISMOS PUBLICOS','code':b['code'],'digest':b['digest'],'snapshot':d})
        audit(c,u,co,'payroll.exchange.export',i)
        return Response(raw,media_type='application/json',headers={'Content-Disposition':f'attachment; filename="ERP360-NO-OFICIAL-{i}.json"','Cache-Control':'no-store'})
