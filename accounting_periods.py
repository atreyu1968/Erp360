"""Company-scoped accounting years and monthly administrative locks.
Administrative calendar; no statutory year-end closing.
"""
import calendar
from datetime import date,timedelta
from fastapi import Request,HTTPException

def register_periods(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','role','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_years(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          label TEXT NOT NULL,start_date TEXT NOT NULL,end_date TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'abierto' CHECK(status IN ('abierto','cerrado')),
          revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
          CHECK(start_date<=end_date),UNIQUE(company_id,label),UNIQUE(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_periods(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,year_id INTEGER NOT NULL,
          ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 13),
          start_date TEXT NOT NULL,end_date TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'abierto' CHECK(status IN ('abierto','bloqueado')),
          revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
          FOREIGN KEY(company_id,year_id) REFERENCES accounting_years(company_id,id),
          CHECK(start_date<=end_date),UNIQUE(year_id,ordinal),UNIQUE(company_id,year_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_year_choices(
          company_id INTEGER NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id),year_id INTEGER NOT NULL,
          PRIMARY KEY(company_id,user_id),
          FOREIGN KEY(company_id,year_id) REFERENCES accounting_years(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS accounting_period_events(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,year_id INTEGER NOT NULL,period_id INTEGER,
          action TEXT NOT NULL CHECK(action IN ('crear','bloquear','desbloquear','cerrar')),
          reason TEXT NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id),
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          FOREIGN KEY(company_id,year_id) REFERENCES accounting_years(company_id,id),
          FOREIGN KEY(company_id,year_id,period_id) REFERENCES accounting_periods(company_id,year_id,id))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS accounting_year_overlap BEFORE INSERT ON accounting_years
          WHEN EXISTS(SELECT 1 FROM accounting_years y WHERE y.company_id=NEW.company_id AND y.start_date<=NEW.end_date AND y.end_date>=NEW.start_date)
          BEGIN SELECT RAISE(ABORT,'Ejercicios solapados'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS accounting_period_bounds BEFORE INSERT ON accounting_periods
          WHEN NOT EXISTS(SELECT 1 FROM accounting_years y WHERE y.id=NEW.year_id AND y.company_id=NEW.company_id AND y.status='abierto' AND NEW.start_date>=y.start_date AND NEW.end_date<=y.end_date)
          OR EXISTS(SELECT 1 FROM accounting_periods p WHERE p.year_id=NEW.year_id AND p.start_date<=NEW.end_date AND p.end_date>=NEW.start_date)
          BEGIN SELECT RAISE(ABORT,'Periodo fuera de ejercicio o solapado'); END""")
        for table,cols in (('accounting_years','company_id,label,start_date,end_date'),('accounting_periods','company_id,year_id,ordinal,start_date,end_date')):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_identity BEFORE UPDATE OF {cols} ON {table}
                BEGIN SELECT RAISE(ABORT,'Calendario contable inmutable'); END""")
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_delete BEFORE DELETE ON {table}
                BEGIN SELECT RAISE(ABORT,'Calendario contable no eliminable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS accounting_year_closed BEFORE UPDATE ON accounting_years
          WHEN OLD.status='cerrado' OR (NEW.status='cerrado' AND
          (NOT EXISTS(SELECT 1 FROM accounting_periods p WHERE p.year_id=OLD.id)
           OR EXISTS(SELECT 1 FROM accounting_periods p WHERE p.year_id=OLD.id AND p.status<>'bloqueado')))
          BEGIN SELECT RAISE(ABORT,'Ejercicio cerrado o periodos abiertos'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS accounting_period_closed BEFORE UPDATE ON accounting_periods
          WHEN EXISTS(SELECT 1 FROM accounting_years y WHERE y.id=OLD.year_id AND y.status='cerrado')
          BEGIN SELECT RAISE(ABORT,'Ejercicio cerrado'); END""")
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS accounting_period_events_no_{action.lower()} BEFORE {action} ON accounting_period_events
                BEGIN SELECT RAISE(ABORT,'Historial contable inmutable'); END""")
        c.execute('PRAGMA user_version=37')
    g['migrate']=migrate
    for method,path,fn in [('GET','accounting/years',listing),('POST','accounting/years',create),
        ('GET','accounting/years/{i}',detail),('PUT','accounting/years/{i}/select',choose),
        ('PUT','accounting/years/{i}/periods/{pid}',change_period),('POST','accounting/years/{i}/close',close_year)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False,admin=False):
    u=auth(c,r);permit(c,u,co,'contabilidad',write)
    if admin:role(c,u,co,{'admin'})
    return u

def parse_date(v):
    try:
        if not isinstance(v,str):raise ValueError()
        d=date.fromisoformat(v)
        if d.isoformat()!=v or not 2000<=d.year<=2199:raise ValueError()
        return d
    except (ValueError,TypeError):raise HTTPException(422,'Fecha ISO válida entre 2000 y 2199')

def calendar_periods(start,end):
    try:limit=start.replace(year=start.year+1)
    except ValueError:limit=date(start.year+1,3,1)
    if end<start or end>=limit:raise HTTPException(422,'El ejercicio debe durar como máximo doce meses')
    result=[];cursor=start
    while cursor<=end:
        last=min(end,cursor.replace(day=calendar.monthrange(cursor.year,cursor.month)[1]))
        result.append((len(result)+1,cursor.isoformat(),last.isoformat()))
        cursor=last+timedelta(days=1)
    return result

def get_year(c,co,i):
    return one(c,'SELECT * FROM accounting_years WHERE company_id=? AND id=?',(co,i))

def event(c,u,co,i,pid,action,reason):
    c.execute('INSERT INTO accounting_period_events(company_id,year_id,period_id,action,reason,user_id) VALUES(?,?,?,?,?,?)',(co,i,pid,action,reason,u['id']))
    audit(c,u,co,'accounting.year.'+action,f'{i}:{pid or ""}')

def listing(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co)
        selected=c.execute('SELECT year_id FROM accounting_year_choices WHERE company_id=? AND user_id=?',(co,u['id'])).fetchone()
        return {'selected_id':selected[0] if selected else None,'posting_enabled':True,
                'years':rows(c,"""SELECT y.*,(SELECT COUNT(*) FROM accounting_periods p WHERE p.year_id=y.id) period_count,
                    (SELECT COUNT(*) FROM accounting_periods p WHERE p.year_id=y.id AND p.status='bloqueado') locked_count
                    FROM accounting_years y WHERE y.company_id=? ORDER BY y.start_date DESC""",(co,))}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);y=get_year(c,co,i)
        return {'year':dict(y),'periods':rows(c,'SELECT * FROM accounting_periods WHERE company_id=? AND year_id=? ORDER BY ordinal',(co,i)),
                'events':rows(c,'SELECT * FROM accounting_period_events WHERE company_id=? AND year_id=? ORDER BY id DESC',(co,i)),
                'posting_enabled':False}

def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        label=value(d,'label',80);start=parse_date(d.get('start_date'));end=parse_date(d.get('end_date'))
        periods=calendar_periods(start,end)
        if c.execute('SELECT 1 FROM accounting_years WHERE company_id=? AND (label=? OR (start_date<=? AND end_date>=?))',(co,label,end.isoformat(),start.isoformat())).fetchone():raise HTTPException(409,'Ejercicio duplicado o solapado')
        i=c.execute('INSERT INTO accounting_years(company_id,label,start_date,end_date) VALUES(?,?,?,?)',(co,label,start.isoformat(),end.isoformat())).lastrowid
        c.executemany('INSERT INTO accounting_periods(company_id,year_id,ordinal,start_date,end_date) VALUES(?,?,?,?,?)',[(co,i,*p) for p in periods])
        event(c,u,co,i,None,'crear','Creación de calendario')
        return {'id':i,'period_count':len(periods),'revision':0}

def choose(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co);get_year(c,co,i)
        c.execute('INSERT INTO accounting_year_choices(company_id,user_id,year_id) VALUES(?,?,?) ON CONFLICT(company_id,user_id) DO UPDATE SET year_id=excluded.year_id',(co,u['id'],i))
        return {'selected_id':i}

def change_period(co:int,i:int,pid:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        y=get_year(c,co,i);p=one(c,'SELECT * FROM accounting_periods WHERE company_id=? AND year_id=? AND id=?',(co,i,pid))
        status=d.get('status');rev=d.get('revision');yr=d.get('year_revision')
        if status not in ('abierto','bloqueado') or type(rev) is not int or type(yr) is not int:raise HTTPException(422,'Estado o revisión inválida')
        reason=value(d,'reason',300)
        if y['status']!='abierto' or y['revision']!=yr or p['revision']!=rev:raise HTTPException(409,'Ejercicio cerrado o revisión desactualizada')
        if p['status']==status:return {'revision':rev,'year_revision':yr,'unchanged':True}
        if status=='abierto':role(c,u,co,{'admin'})
        if status=='bloqueado' and c.execute("SELECT 1 FROM journal_entries WHERE company_id=? AND period_id=? AND status='borrador'",(co,pid)).fetchone():raise HTTPException(409,'Hay asientos provisionales pendientes en el periodo')
        if status=='bloqueado':
            from accounting_adjustments import plan_schedule
            from accounting_assets import schedule
            import json
            for x in c.execute('SELECT a.data,(SELECT COUNT(*) FROM accounting_adjustment_events e WHERE e.plan_id=a.id) done FROM accounting_adjustment_plans a WHERE a.company_id=?',(co,)):
                if any(p['start_date']<=m['date']<=p['end_date'] for m in plan_schedule(json.loads(x['data']))[x['done']:]):raise HTTPException(409,'Hay ajustes pendientes en el periodo')
            for x in c.execute("""SELECT a.*,(SELECT COUNT(*) FROM fixed_asset_events e WHERE e.asset_id=a.id AND e.kind='amortizacion') done FROM fixed_assets a
                WHERE a.company_id=? AND NOT EXISTS(SELECT 1 FROM fixed_asset_events e WHERE e.asset_id=a.id AND e.kind='baja')""",(co,)):
                if any(p['start_date']<=m['date']<=p['end_date'] for m in schedule(x['in_service'],x['life_months'],x['cost']-x['residual'])[x['done']:]):raise HTTPException(409,'Hay amortizaciones pendientes en el periodo')
        c.execute('UPDATE accounting_periods SET status=?,revision=revision+1 WHERE company_id=? AND id=?',(status,co,pid))
        c.execute('UPDATE accounting_years SET revision=revision+1 WHERE company_id=? AND id=?',(co,i))
        event(c,u,co,i,pid,'bloquear' if status=='bloqueado' else 'desbloquear',reason)
        return {'revision':rev+1,'year_revision':yr+1}

def close_year(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True,True)
        y=get_year(c,co,i);rev=d.get('revision');reason=value(d,'reason',300)
        if type(rev) is not int or d.get('confirm') is not True:raise HTTPException(422,'Confirma el cierre administrativo irreversible')
        if y['status']!='abierto' or y['revision']!=rev:raise HTTPException(409,'Ejercicio cerrado o revisión desactualizada')
        ps=rows(c,'SELECT * FROM accounting_periods WHERE company_id=? AND year_id=? ORDER BY ordinal',(co,i))
        if [(p['ordinal'],p['start_date'],p['end_date']) for p in ps]!=calendar_periods(parse_date(y['start_date']),parse_date(y['end_date'])) or any(p['status']!='bloqueado' for p in ps):raise HTTPException(409,'Bloquea todos los periodos y verifica el calendario')
        if c.execute("SELECT 1 FROM journal_entries WHERE company_id=? AND year_id=? AND status='contabilizado'",(co,i)).fetchone():raise HTTPException(409,'Usa cierre y apertura para ejercicios con asientos definitivos; desbloquea el último periodo')
        c.execute("UPDATE accounting_years SET status='cerrado',revision=revision+1 WHERE company_id=? AND id=?",(co,i))
        event(c,u,co,i,None,'cerrar',reason)
        return {'revision':rev+1,'status':'cerrado','statutory_close':False}

def open_period(c,co,day):
    """For future posting engine: resolve one open period under caller transaction."""
    day=parse_date(day).isoformat()
    matches=rows(c,"""SELECT p.* FROM accounting_periods p JOIN accounting_years y ON y.id=p.year_id AND y.company_id=p.company_id
      WHERE p.company_id=? AND p.start_date<=? AND p.end_date>=? AND p.status='abierto' AND y.status='abierto'""",(co,day,day))
    if len(matches)!=1:raise HTTPException(409,'No existe un periodo contable abierto inequívoco para la fecha')
    return matches[0]
