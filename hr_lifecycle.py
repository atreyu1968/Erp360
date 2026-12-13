"""Append-only internal contract amendments; no official filing."""
from datetime import date,timedelta
from fastapi import Request,HTTPException
from hr_contracts import iso

def register_lifecycle(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_contract_changes(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,contract_id INTEGER NOT NULL,
          ordinal INTEGER NOT NULL CHECK(ordinal>0),
          kind TEXT NOT NULL CHECK(kind IN ('extension','hours','category','termination')),
          effective TEXT NOT NULL,end_date TEXT,weekly_minutes INTEGER NOT NULL CHECK(weekly_minutes BETWEEN 1 AND 10080),
          category TEXT NOT NULL,terminated INTEGER NOT NULL CHECK(terminated IN (0,1)),
          reason TEXT NOT NULL,created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,contract_id,ordinal),
          FOREIGN KEY(company_id,contract_id) REFERENCES hr_contracts(company_id,id))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_change_sequence BEFORE INSERT ON hr_contract_changes
          WHEN NOT EXISTS(SELECT 1 FROM hr_contracts h WHERE h.company_id=NEW.company_id AND h.id=NEW.contract_id AND h.state='recorded' AND NEW.effective>=h.start_date)
          OR NEW.ordinal<>(SELECT COALESCE(MAX(ordinal),0)+1 FROM hr_contract_changes WHERE company_id=NEW.company_id AND contract_id=NEW.contract_id)
          OR EXISTS(SELECT 1 FROM hr_contract_changes WHERE company_id=NEW.company_id AND contract_id=NEW.contract_id AND (effective>NEW.effective OR terminated=1))
          BEGIN SELECT RAISE(ABORT,'Secuencia contractual inválida'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS hr_change_no_{op.lower()} BEFORE {op} ON hr_contract_changes
              BEGIN SELECT RAISE(ABORT,'Modificación contractual protegida'); END""")
        c.execute('PRAGMA user_version=62')
    g['migrate']=migrate
    for method,path,fn in [('GET','hr/contracts/{i}/lifecycle',detail),
      ('POST','hr/contracts/{i}/lifecycle',append),('GET','hr/contract-expirations',expirations)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);return u

def initial(x):
    return {'ordinal':0,'effective':x['start_date'],'end_date':x['end_date'],'weekly_minutes':x['weekly_minutes'],'category':'','terminated':0}

def changes(c,co,i):
    return rows(c,'SELECT * FROM hr_contract_changes WHERE company_id=? AND contract_id=? ORDER BY ordinal',(co,i))

def apply(x,old,kind,effective,d):
    if old['terminated']:raise HTTPException(409,'Relación finalizada en el registro')
    if effective<old['effective'] or effective<x['start_date']:raise HTTPException(422,'Fecha anterior al último evento o al inicio')
    end=old['end_date'];minutes=old['weekly_minutes'];category=old['category'];terminated=0
    if end and effective>end:raise HTTPException(422,'Fecha posterior al fin vigente registrado')
    if kind=='extension':
        new=iso(d.get('end_date'))
        if not end or new<=end:raise HTTPException(422,'La prórroga debe ampliar un fin existente')
        end=new
    elif kind=='hours':
        new=d.get('weekly_minutes')
        if type(new) is not int or not 1<=new<=10080 or new==minutes:raise HTTPException(422,'Nueva jornada inválida o sin cambios')
        minutes=new
    elif kind=='category':
        new=d.get('category')
        if not isinstance(new,str) or not new.strip() or len(new)>150 or new.strip()==category:raise HTTPException(422,'Categoría inválida o sin cambios')
        category=new.strip()
    elif kind=='termination':
        end=effective;terminated=1
    else:raise HTTPException(422,'Tipo de modificación inválido')
    return {'ordinal':old['ordinal']+1,'effective':effective,'end_date':end,'weekly_minutes':minutes,'category':category,'terminated':terminated}

def detail(co:int,i:int,r:Request,as_of:str|None=None):
    cutoff=iso(as_of) if as_of is not None else date.today().isoformat()
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        x=one(c,'SELECT * FROM hr_contracts WHERE company_id=? AND id=?',(co,i))
        h=changes(c,co,i);base=initial(x)
        planned=h[-1] if h else base
        current=next((v for v in reversed(h) if v['effective']<=cutoff),base)
        return {'contract':dict(x),'planned':planned,'as_of':cutoff,'current':current if cutoff>=x['start_date'] else None,'history':h}

def append(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        x=one(c,'SELECT * FROM hr_contracts WHERE company_id=? AND id=?',(co,i))
        if x['state']!='recorded':raise HTTPException(409,'Solo contratos registrados internamente')
        last=c.execute('SELECT * FROM hr_contract_changes WHERE company_id=? AND contract_id=? ORDER BY ordinal DESC LIMIT 1',(co,i)).fetchone()
        old=last if last else initial(x)
        if type(d.get('ordinal')) is not int or d['ordinal']!=old['ordinal']:raise HTTPException(409,'Historial modificado; vuelve a cargarlo')
        effective=iso(d.get('effective'));kind=d.get('kind')
        y=apply(x,old,kind,effective,d);reason=value(d,'reason',200)
        c.execute("""INSERT INTO hr_contract_changes(company_id,contract_id,ordinal,kind,effective,end_date,weekly_minutes,category,terminated,reason,created_by)
          VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(co,i,y['ordinal'],kind,effective,y['end_date'],y['weekly_minutes'],y['category'],y['terminated'],reason,u['id']))
        audit(c,u,co,'hr.contract.change.'+kind,i)
        return y

def expirations(co:int,r:Request,as_of:str|None=None,days:int=30,limit:int=50,offset:int=0):
    cutoff=iso(as_of) if as_of is not None else date.today().isoformat()
    if not 1<=days<=365 or not 1<=limit<=100 or offset<0:raise HTTPException(422,'Filtro inválido')
    try:until=(date.fromisoformat(cutoff)+timedelta(days=days)).isoformat()
    except OverflowError:raise HTTPException(422,'Rango de fechas inválido')
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        sql="""WITH last AS (SELECT contract_id,MAX(ordinal) ordinal FROM hr_contract_changes WHERE company_id=? GROUP BY contract_id),
          planned AS (SELECT h.id,h.code,w.code worker_code,w.given_name,w.surnames,h.start_date,
            CASE WHEN z.id IS NULL THEN h.end_date ELSE z.end_date END end_date,COALESCE(z.terminated,0) terminated
            FROM hr_contracts h JOIN hr_workers w ON w.id=h.worker_id AND w.company_id=h.company_id
            LEFT JOIN last l ON l.contract_id=h.id LEFT JOIN hr_contract_changes z ON z.company_id=h.company_id AND z.contract_id=h.id AND z.ordinal=l.ordinal
            WHERE h.company_id=? AND h.state='recorded')
          SELECT * FROM planned WHERE end_date BETWEEN ? AND ?"""
        args=(co,co,cutoff,until)
        return {'as_of':cutoff,'until':until,'items':rows(c,sql+' ORDER BY end_date,id LIMIT ? OFFSET ?',args+(limit,offset)),
          'total':c.execute('SELECT COUNT(*) FROM ('+sql+')',args).fetchone()[0],'limit':limit,'offset':offset}
