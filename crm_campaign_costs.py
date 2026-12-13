"""Internal campaign cost ledger. Amounts in EUR cents; no accounting posting."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo
from fastapi import Request,HTTPException
from accounting_periods import parse_date
from crm_opportunities import access
from crm_acl import require_global
from crm_teams import admin
from crm_campaigns import get as campaign

CATEGORIES=('publicidad','personal','material','desplazamientos','servicios','otros')
LIMIT=10000
PAGE=100

def register_campaign_costs(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_costs(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,campaign_id INTEGER NOT NULL,
          campaign_revision INTEGER NOT NULL,request_key TEXT NOT NULL,cost_date TEXT NOT NULL,
          category TEXT NOT NULL CHECK(category IN ('publicidad','personal','material','desplazamientos','servicios','otros')),
          description TEXT NOT NULL CHECK(length(trim(description)) BETWEEN 1 AND 500),
          reference TEXT NOT NULL CHECK(length(reference)<=150),
          amount_cents INTEGER NOT NULL CHECK(amount_cents BETWEEN -1000000000000 AND 1000000000000 AND amount_cents<>0),
          reversal_of INTEGER,actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,campaign_id,id),UNIQUE(company_id,campaign_id,request_key),
          UNIQUE(company_id,campaign_id,reversal_of),
          FOREIGN KEY(company_id,campaign_id,campaign_revision) REFERENCES crm_campaign_events(company_id,campaign_id,revision),
          FOREIGN KEY(company_id,campaign_id,reversal_of) REFERENCES crm_campaign_costs(company_id,campaign_id,id),
          CHECK((reversal_of IS NULL AND amount_cents>0) OR (reversal_of IS NOT NULL AND amount_cents<0)))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_campaign_costs_no_{op.lower()} BEFORE {op} ON crm_campaign_costs
               BEGIN SELECT RAISE(ABORT,'Historial de costes protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_campaign_costs_reversal BEFORE INSERT ON crm_campaign_costs
          WHEN NEW.reversal_of IS NOT NULL AND NOT EXISTS(SELECT 1 FROM crm_campaign_costs x
          WHERE x.company_id=NEW.company_id AND x.campaign_id=NEW.campaign_id AND x.id=NEW.reversal_of
          AND x.reversal_of IS NULL AND x.amount_cents=-NEW.amount_cents AND x.category=NEW.category
          AND NEW.cost_date>=x.cost_date)
          BEGIN SELECT RAISE(ABORT,'Rectificación incompatible'); END""")
        c.execute('PRAGMA user_version=108')
    g['migrate']=migrate
    root='/api/c/{co}/crm/campaigns/{i}/costs'
    app.add_api_route(root,listing,methods=['GET'])
    app.add_api_route(root,create,methods=['POST'])
    app.add_api_route(root+'/{j}/reverse',reverse,methods=['POST'])

def valid_key(d):
    if type(d.get('campaign_revision')) is not int or d['campaign_revision']<=0:
        raise HTTPException(422,'Revisión inválida')
    if not isinstance(d.get('request_key'),str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',d['request_key']):
        raise HTTPException(422,'Clave de operación inválida')
    if not isinstance(d.get('date'),str):raise HTTPException(422,'Fecha inválida')
    day=parse_date(d['date']).isoformat()
    if day>datetime.now(ZoneInfo('Atlantic/Canary')).date().isoformat():raise HTTPException(422,'Fecha futura')
    return day

def clean(d,k,n,required=True):
    v=d.get(k)
    if not isinstance(v,str) or len(v.strip())>n or (required and not v.strip()):
        raise HTTPException(422,'Campo inválido: '+k)
    return v.strip()

def record(c,u,co,i,camp,x):
    old=c.execute('SELECT * FROM crm_campaign_costs WHERE company_id=? AND campaign_id=? AND request_key=?',(co,i,x['request_key'])).fetchone()
    if old:
        if not all(old[k]==x[k] for k in x):raise HTTPException(409,'Clave de operación ya utilizada')
        return {'id':old['id'],'repeated':True}
    if camp['revision']!=x['campaign_revision']:raise HTTPException(409,'Revisión de campaña modificada')
    if c.execute('SELECT COUNT(*) FROM crm_campaign_costs WHERE company_id=? AND campaign_id=?',(co,i)).fetchone()[0]>=LIMIT:
        raise HTTPException(409,'Límite de registros de costes')
    if x['reversal_of'] is not None and c.execute('SELECT 1 FROM crm_campaign_costs WHERE company_id=? AND campaign_id=? AND reversal_of=?',(co,i,x['reversal_of'])).fetchone():
        raise HTTPException(409,'Coste ya rectificado')
    keys=tuple(x)
    j=c.execute('INSERT INTO crm_campaign_costs(company_id,campaign_id,actor,'+','.join(keys)+') VALUES('+','.join('?' for _ in range(3+len(keys)))+')',(co,i,u['id'],*[x[k] for k in keys])).lastrowid
    audit(c,u,co,'crm.campaign.cost.reverse' if x['reversal_of'] is not None else 'crm.campaign.cost.create',f'{i}/{j}')
    return {'id':j,'repeated':False}

def create(co:int,i:int,r:Request,d:dict):
    if set(d)!={'campaign_revision','request_key','date','category','description','reference','amount_cents'}:
        raise HTTPException(422,'Ficha incompatible')
    day=valid_key(d)
    if d['category'] not in CATEGORIES or type(d['amount_cents']) is not int or not 1<=d['amount_cents']<=10**12:
        raise HTTPException(422,'Categoría o importe inválido')
    x=dict(campaign_revision=d['campaign_revision'],request_key=d['request_key'],cost_date=day,category=d['category'],
           description=clean(d,'description',500),reference=clean(d,'reference',150,False),amount_cents=d['amount_cents'],reversal_of=None)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);camp=campaign(c,co,i)
        # Preparatory and late costs are allowed; the ledger is not a fiscal period.
        return record(c,u,co,i,camp,x)

def reverse(co:int,i:int,j:int,r:Request,d:dict):
    if set(d)!={'campaign_revision','request_key','date','reason'}:raise HTTPException(422,'Ficha incompatible')
    day=valid_key(d);reason=clean(d,'reason',500)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);camp=campaign(c,co,i)
        original=one(c,'SELECT * FROM crm_campaign_costs WHERE company_id=? AND campaign_id=? AND id=?',(co,i,j))
        if original['reversal_of'] is not None or day<original['cost_date']:raise HTTPException(422,'Rectificación incompatible')
        x=dict(campaign_revision=d['campaign_revision'],request_key=d['request_key'],cost_date=day,category=original['category'],
               description=reason,reference=original['reference'],amount_cents=-original['amount_cents'],reversal_of=j)
        return record(c,u,co,i,camp,x)

def totals(c,co,i,budget):
    by={k:0 for k in CATEGORIES}
    for v in c.execute('SELECT category,SUM(amount_cents) n FROM crm_campaign_costs WHERE company_id=? AND campaign_id=? GROUP BY category',(co,i)):
        by[v['category']]=v['n']
    net=sum(by.values())
    gross,reversed_cents=c.execute("""SELECT COALESCE(SUM(CASE WHEN amount_cents>0 THEN amount_cents ELSE 0 END),0),
      COALESCE(SUM(CASE WHEN amount_cents<0 THEN -amount_cents ELSE 0 END),0) FROM crm_campaign_costs WHERE company_id=? AND campaign_id=?""",(co,i)).fetchone()
    return {'budget_cents':budget,'net_cents':net,'gross_cents':gross,'reversed_cents':reversed_cents,
            'remaining_cents':budget-net,'over_budget':net>budget,'consumed_bp':(net*10000+budget//2)//budget if budget else None,'categories':by}

def listing(co:int,i:int,r:Request,offset:int=0,category:str|None=None):
    if not 0<=offset<=LIMIT or (category is not None and category not in CATEGORIES):raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co);camp=campaign(c,co,i)
        sql=' FROM crm_campaign_costs t WHERE t.company_id=? AND t.campaign_id=?';args=[co,i]
        if category is not None:sql+=' AND t.category=?';args.append(category)
        n=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0]
        items=rows(c,'SELECT t.*,EXISTS(SELECT 1 FROM crm_campaign_costs x WHERE x.company_id=t.company_id AND x.campaign_id=t.campaign_id AND x.reversal_of=t.id) reversed'+sql+' ORDER BY t.cost_date DESC,t.id DESC LIMIT ? OFFSET ?',args+[PAGE,offset])
        return {'items':items,'count':n,'offset':offset,'page_size':PAGE,'totals':totals(c,co,i,camp['budget_cents']),
                'note':'Costes internos declarados en euros, no asientos contables ni pagos comprobados. Totales de toda la campaña; presupuesto de la última revisión. Rectificaciones por contrapartida íntegra.'}
