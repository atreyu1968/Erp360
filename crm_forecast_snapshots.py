"""Immutable CRM forecast snapshots and fixed-cohort closing comparison."""
from datetime import date
import hashlib,json
from fastapi import Request,HTTPException
from crm_forecast import build
from crm_opportunities import access
from crm_acl import require_global
from crm_teams import admin

def register_snapshots(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_forecast_snapshots(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          label TEXT NOT NULL,reason TEXT NOT NULL,request_key TEXT NOT NULL,
          report_json TEXT NOT NULL,report_hash TEXT NOT NULL,
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,request_key))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_forecast_snapshot_no_{op.lower()} BEFORE {op} ON crm_forecast_snapshots
              BEGIN SELECT RAISE(ABORT,'Previsión histórica protegida'); END""")
        c.execute('PRAGMA user_version=112')
    g['migrate']=migrate
    root='/api/c/{co}/crm/forecast/snapshots'
    app.add_api_route(root,listing,methods=['GET'])
    app.add_api_route(root,create,methods=['POST'])
    app.add_api_route(root+'/{i}',detail,methods=['GET'])

def canonical(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'))

def digest(v):
    return hashlib.sha256(v.encode()).hexdigest()

def unpack(v):
    if digest(v['report_json'])!=v['report_hash']:raise HTTPException(409,'Huella de previsión incoherente')
    return json.loads(v['report_json'])

def create(co:int,r:Request,d:dict):
    fields={'start','months','down_bp','up_bp','team_id','owner_id','label','reason','request_key'}
    if set(d)!=fields:raise HTTPException(422,'Ficha incompatible')
    for k,n in [('label',150),('reason',500),('request_key',80)]:
        if not isinstance(d[k],str) or not 1<=len(d[k].strip())<=n:raise HTTPException(422,'Campo inválido: '+k)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co)
        old=c.execute('SELECT * FROM crm_forecast_snapshots WHERE company_id=? AND request_key=?',(co,d['request_key'])).fetchone()
        params={k:d[k] for k in ('start','months','down_bp','up_bp','team_id','owner_id')}
        if old:
            saved=unpack(old)
            if saved['parameters']!=params or old['label']!=d['label'].strip() or old['reason']!=d['reason'].strip():
                raise HTTPException(409,'Clave de previsión ya utilizada')
            return {'id':old['id'],'repeated':True}
        if c.execute('SELECT COUNT(*) FROM crm_forecast_snapshots WHERE company_id=?',(co,)).fetchone()[0]>=1000:raise HTTPException(409,'Límite de previsiones guardadas')
        v=build(c,co,**params,include_cohort=True)
        v['parameters']=params
        # Freeze relevant display names only; never retain the complete user directory.
        v['team_name']=next((t['name'] for t in v.pop('teams') if t['id']==d['team_id']),None)
        v['owner_name']=next((t['email'] for t in v.pop('users') if t['id']==d['owner_id']),None)
        raw=canonical(v)
        i=c.execute('INSERT INTO crm_forecast_snapshots(company_id,label,reason,request_key,report_json,report_hash,actor) VALUES(?,?,?,?,?,?,?)',
            (co,d['label'].strip(),d['reason'].strip(),d['request_key'],raw,digest(raw),u['id'])).lastrowid
        audit(c,u,co,'crm.forecast.snapshot',f'{i}/{digest(raw)}')
        return {'id':i,'repeated':False}

def listing(co:int,r:Request,offset:int=0):
    if not 0<=offset<=1000:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        items=rows(c,"""SELECT id,label,reason,created,actor,report_hash,
          json_extract(report_json,'$.start') start,json_extract(report_json,'$.months') months,
          json_extract(report_json,'$.team_name') team_name,json_extract(report_json,'$.owner_name') owner_name
          FROM crm_forecast_snapshots WHERE company_id=? ORDER BY id DESC LIMIT 50 OFFSET ?""",(co,offset))
        n=c.execute('SELECT COUNT(*) FROM crm_forecast_snapshots WHERE company_id=?',(co,)).fetchone()[0]
        return {'items':items,'count':n,'offset':offset,'page_size':50}

def compare(c,co,s):
    today=date.today().isoformat()
    periods={v['month']:{'month':v['month'],'actual_cents':0,'won_count':0,
        'forecast_cents':v['base_projection_cents'],'closed_period':v['month']<today[:7]} for v in s['monthly']}
    count={'open':0,'won':0,'lost':0,'won_outside':0}
    items=rows(c,"""SELECT e.opportunity_id,e.stage,e.closed_date,e.amount_cents FROM crm_opportunity_events e
      WHERE e.company_id=? AND e.opportunity_id IN (SELECT value FROM json_each(?))
      AND e.revision=(SELECT MAX(x.revision) FROM crm_opportunity_events x WHERE x.company_id=e.company_id AND x.opportunity_id=e.opportunity_id)""",
      (co,canonical(s['cohort'])))
    if len(items)!=len(s['cohort']):raise HTTPException(409,'Cohorte histórica incoherente')
    for v in items:
        if v['stage']=='ganada':
            count['won']+=1
            if v['closed_date'][:7] in periods and v['closed_date']<=today:
                b=periods[v['closed_date'][:7]];b['actual_cents']+=v['amount_cents'];b['won_count']+=1
            else:count['won_outside']+=1
        elif v['stage']=='perdida':count['lost']+=1
        else:count['open']+=1
    for v in periods.values():
        v['deviation_cents']=v['actual_cents']-v['forecast_cents'] if v['closed_period'] else None
    return {'as_at':today,'cohort_count':len(items),'counts':count,'monthly':list(periods.values()),
      'actual_cents':sum(v['actual_cents'] for v in periods.values()),
      'note':'Comparación exclusiva de la cohorte congelada: cartera prevista y oportunidades ya ganadas del horizonte. No añade nuevas oportunidades ni cambia por reasignaciones posteriores. Cierre comercial CRM, no facturación. Desviación definitiva únicamente para meses terminados.'}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co)
        x=one(c,'SELECT * FROM crm_forecast_snapshots WHERE company_id=? AND id=?',(co,i))
        s=unpack(x);comparison=compare(c,co,s);s.pop('cohort')
        return {'id':i,'label':x['label'],'reason':x['reason'],'created':x['created'],'hash':x['report_hash'],'forecast':s,'comparison':comparison}
