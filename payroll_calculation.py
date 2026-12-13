"""Reproducible synthetic payroll aggregation; no statutory determination or payment."""
import hashlib,json
from fastapi import Request,HTTPException
from payroll import access
from payroll_concepts import draft,latest as input_latest,read_snapshot,stale,catalog_rows,totals
from payroll_contributions import last as contribution_latest,verified as contribution_verified,rule_rows,calculate as contribution_calculate
from payroll_withholding import latest as withholding_latest,verified as withholding_verified,calculate as withholding_calculate

def register_calculation(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS payroll_calculations(
          company_id INTEGER NOT NULL,draft_id INTEGER NOT NULL REFERENCES payroll_drafts(id),
          revision INTEGER NOT NULL CHECK(revision>0),input_revision INTEGER NOT NULL,
          contribution_revision INTEGER NOT NULL,withholding_revision INTEGER NOT NULL,
          snapshot TEXT NOT NULL,digest TEXT NOT NULL CHECK(length(digest)=64),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,draft_id,revision),
          FOREIGN KEY(company_id,draft_id,input_revision) REFERENCES payroll_input_events(company_id,draft_id,revision),
          FOREIGN KEY(company_id,draft_id,contribution_revision) REFERENCES payroll_contribution_simulations(company_id,draft_id,revision),
          FOREIGN KEY(company_id,draft_id,withholding_revision) REFERENCES payroll_withholding_simulations(company_id,draft_id,revision))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS payroll_calculation_scope BEFORE INSERT ON payroll_calculations
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM payroll_calculations WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id),1)
          OR NEW.input_revision<>(SELECT MAX(revision) FROM payroll_input_events WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id)
          OR NEW.contribution_revision<>(SELECT MAX(revision) FROM payroll_contribution_simulations WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id)
          OR NEW.withholding_revision<>(SELECT MAX(revision) FROM payroll_withholding_simulations WHERE company_id=NEW.company_id AND draft_id=NEW.draft_id)
          OR NOT EXISTS(SELECT 1 FROM payroll_drafts d JOIN hr_closed_periods p ON p.company_id=d.company_id AND p.month=d.month
            JOIN hr_period_events e ON e.company_id=d.company_id AND e.month=d.month AND e.revision=d.period_revision AND e.state='closed'
            WHERE d.id=NEW.draft_id AND d.company_id=NEW.company_id AND d.state='draft'
            AND e.revision=(SELECT MAX(q.revision) FROM hr_period_events q WHERE q.company_id=p.company_id AND q.month=p.month))
          BEGIN SELECT RAISE(ABORT,'Cálculo incompatible'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS payroll_calculation_no_{op.lower()} BEFORE {op} ON payroll_calculations
              BEGIN SELECT RAISE(ABORT,'Historial protegido'); END""")
        c.execute('PRAGMA user_version=79')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/payroll/{i}/calculation',detail,methods=['GET'])
    app.add_api_route('/api/c/{co}/payroll/{i}/calculation',save,methods=['POST'])

def latest(c,co,i):
    return c.execute('SELECT * FROM payroll_calculations WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 1',(co,i)).fetchone()
def verified(x):
    if not x:return None
    if hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise HTTPException(503,'Cálculo no verificable')
    return json.loads(x['snapshot'])
def aggregate(lines,contributions,withholding):
    t=totals(lines)
    gross=t['salary']+t['non_salary']
    worker=contributions['worker_cents'];employer=contributions['employer_cents'];tax=withholding['withheld_cents']
    deductions=t['deduction']+worker+tax
    return {'salary_cents':t['salary'],'non_salary_cents':t['non_salary'],'gross_cents':gross,
      'manual_deductions_cents':t['deduction'],'worker_contributions_cents':worker,'withholding_cents':tax,
      'deductions_cents':deductions,'net_cents':gross-deductions,'employer_contributions_cents':employer,
      'employer_cost_cents':gross+employer,'negative_net':gross<deductions}
def sources(c,co,i,h):
    inp=input_latest(c,co,i);ct=contribution_latest(c,co,i);wh=withholding_latest(c,co,i)
    problems=[]
    if h['state']!='draft' or stale(c,h):problems.append('Borrador cancelado o cierre desactualizado')
    lines=read_snapshot(inp)
    if not lines or not any(v['kind'] in ('salary','non_salary') for v in lines):problems.append('Faltan devengos guardados')
    active={v['id'] for v in catalog_rows(c,co,h['month']+'-01') if v['active']}
    if any(v['id'] not in active for v in lines):problems.append('Hay conceptos que requieren revisión de vigencia')
    cd=contribution_verified(ct);wd=withholding_verified(wh)
    for x,d,name in ((ct,cd,'cotizaciones'),(wh,wd,'IRPF')):
        if not x or not inp or x['input_revision']!=inp['revision'] or d['input_digest']!=inp['digest'] or d['input_revision']!=inp['revision'] or d['month']!=h['month']:
            problems.append('Falta simulación vigente de '+name)
    if cd:
        rules=[v for v in rule_rows(c,co,h['month']+'-01',cd['profile']) if v['active']]
        if [v['id'] for v in rules]!=[v['id'] for v in cd['lines']]:problems.append('Reglas de cotización desactualizadas')
        else:
            bases={v['base_code']:v['base_cents'] for v in cd['lines']}
            expected=contribution_calculate(rules,bases)
            if expected!=cd['lines'] or sum(v['worker_cents'] for v in expected)!=cd['worker_cents'] or sum(v['employer_cents'] for v in expected)!=cd['employer_cents']:
                raise HTTPException(503,'Cuotas no verificables')
    if wd and withholding_calculate(wd['base_cents'],wd['rate_bp'])!=wd['withheld_cents']:raise HTTPException(503,'Retención no verificable')
    versions={'input_revision':inp['revision'] if inp else 0,'contribution_revision':ct['revision'] if ct else 0,'withholding_revision':wh['revision'] if wh else 0}
    return versions,problems,lines,cd,wd,inp,ct,wh
def detail(co:int,i:int,r:Request,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);h=draft(c,co,i);x=latest(c,co,i);rev=x['revision'] if x else 0
        if revision is not None:x=one(c,'SELECT * FROM payroll_calculations WHERE company_id=? AND draft_id=? AND revision=?',(co,i,revision))
        data=verified(x);versions,problems,*_=sources(c,co,i,h)
        return {'month':h['month'],'revision':rev,'selected_revision':x['revision'] if x else 0,'sources':versions,'problems':problems,
          'calculation':data,'editable':revision is None and not problems,'outdated':bool(data and (problems or data['sources']!=versions)),
          'history':rows(c,'SELECT revision,input_revision,contribution_revision,withholding_revision,digest,actor,created FROM payroll_calculations WHERE company_id=? AND draft_id=? ORDER BY revision DESC LIMIT 100',(co,i))}
def save(co:int,i:int,r:Request,d:dict):
    fields={'revision','input_revision','contribution_revision','withholding_revision','confirm_no_double_count'}
    if set(d)!=fields or any(type(d[k]) is not int for k in fields-{'confirm_no_double_count'}) or d['confirm_no_double_count'] is not True:raise HTTPException(422,'Confirma que las deducciones manuales no duplican IRPF ni cotizaciones')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);h=draft(c,co,i);x=latest(c,co,i)
        versions,problems,lines,cd,wd,inp,ct,wh=sources(c,co,i,h)
        if problems:raise HTTPException(409,'; '.join(problems))
        if d['revision']!=(x['revision'] if x else 0) or any(d[k]!=v for k,v in versions.items()):raise HTTPException(409,'Orígenes modificados')
        data={'month':h['month'],'sources':versions,'draft_digest':h['input_digest'],
          'input_digest':inp['digest'],'contribution_digest':ct['digest'],'withholding_digest':wh['digest'],
          'totals':aggregate(lines,cd,wd),'method':'synthetic_aggregation_v1','legal_validated':False,'confirm_no_double_count':True}
        if data==verified(x):raise HTTPException(409,'Sin cambios')
        raw=json.dumps(data,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False);sha=hashlib.sha256(raw.encode()).hexdigest();rev=d['revision']+1
        c.execute('INSERT INTO payroll_calculations(company_id,draft_id,revision,input_revision,contribution_revision,withholding_revision,snapshot,digest,actor) VALUES(?,?,?,?,?,?,?,?,?)',
          (co,i,rev,inp['revision'],ct['revision'],wh['revision'],raw,sha,u['id']))
        audit(c,u,co,'payroll.calculation.save',f'{i}/{rev}')
        return {'revision':rev,'calculation':data}
