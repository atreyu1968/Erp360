"""Explicit campaign attribution, commercial estimates only, never booked revenue."""
from fastapi import Request,HTTPException
from crm_opportunities import access,OPEN,STAGES,weighted
from crm_acl import require_global
from crm_teams import admin
from crm_campaigns import get as campaign
from crm_campaign_costs import totals as costs

PAGE=100
LIMIT=10000

def register_attribution(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_campaign_attribution(
          company_id INTEGER NOT NULL,opportunity_id INTEGER NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
          campaign_id INTEGER NOT NULL,recipient_row_id INTEGER NOT NULL,campaign_revision INTEGER NOT NULL,
          state TEXT NOT NULL CHECK(state IN ('linked','revoked')),
          reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 500),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,opportunity_id,revision),
          FOREIGN KEY(company_id,opportunity_id) REFERENCES crm_opportunities(company_id,id),
          FOREIGN KEY(company_id,campaign_id,recipient_row_id) REFERENCES crm_campaign_recipients(company_id,campaign_id,id),
          FOREIGN KEY(company_id,campaign_id,campaign_revision) REFERENCES crm_campaign_events(company_id,campaign_id,revision))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_campaign_attribution_no_{op.lower()} BEFORE {op} ON crm_campaign_attribution
                BEGIN SELECT RAISE(ABORT,'Historial de atribución protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_campaign_attribution_sequence BEFORE INSERT ON crm_campaign_attribution
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_campaign_attribution a WHERE a.company_id=NEW.company_id AND a.opportunity_id=NEW.opportunity_id),1)
          OR (NEW.state='linked' AND EXISTS(SELECT 1 FROM crm_campaign_attribution a WHERE a.company_id=NEW.company_id AND a.opportunity_id=NEW.opportunity_id AND a.revision=NEW.revision-1 AND a.state='linked'))
          OR (NEW.state='revoked' AND NOT EXISTS(SELECT 1 FROM crm_campaign_attribution a WHERE a.company_id=NEW.company_id AND a.opportunity_id=NEW.opportunity_id AND a.revision=NEW.revision-1 AND a.state='linked' AND a.campaign_id=NEW.campaign_id AND a.recipient_row_id=NEW.recipient_row_id))
          BEGIN SELECT RAISE(ABORT,'Secuencia de atribución incompatible'); END""")
        c.execute('CREATE INDEX IF NOT EXISTS crm_campaign_attribution_campaign ON crm_campaign_attribution(company_id,campaign_id,opportunity_id,revision)')
        c.execute('PRAGMA user_version=109')
    g['migrate']=migrate
    root='/api/c/{co}/crm/campaigns/{i}/attribution'
    for method,suffix,fn in [('GET','',listing),('GET','/options',options),('POST','',link),('POST','/{j}/revoke',revoke),('GET','/history',history)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def current(c,co,j):
    e=c.execute('SELECT * FROM crm_campaign_attribution WHERE company_id=? AND opportunity_id=? ORDER BY revision DESC LIMIT 1',(co,j)).fetchone()
    return dict(e) if e else {'revision':0,'state':'revoked'}

def recipient_row(c,co,i,j):
    return one(c,'SELECT * FROM crm_campaign_recipients WHERE company_id=? AND campaign_id=? AND id=?',(co,i,j))

def matching(c,co,v):
    # A converted prospect may match a direct opportunity on its resolved customer.
    if v['kind']=='cliente':
        return "(o.contact_id=? OR o.prospect_id IN (SELECT id FROM crm_prospects WHERE company_id=? AND contact_id=? AND state='convertido'))",[v['recipient_id'],co,v['recipient_id']]
    p=one(c,'SELECT id,contact_id FROM crm_prospects WHERE company_id=? AND id=?',(co,v['recipient_id']))
    if p['contact_id'] is None:return 'o.prospect_id=?',[p['id']]
    return "(o.prospect_id=? OR o.contact_id=? OR o.prospect_id IN (SELECT id FROM crm_prospects WHERE company_id=? AND contact_id=? AND state='convertido'))",[p['id'],p['contact_id'],co,p['contact_id']]

def has_action(c,co,i,j):
    # Evidence of engagement, not merely a prepared recipient or failed attempt.
    return c.execute("""SELECT 1 FROM crm_campaign_actions WHERE company_id=? AND campaign_id=? AND recipient_row_id=?
        AND outcome IN ('contactado','reunion','interesado') LIMIT 1""",(co,i,j)).fetchone() is not None

def options(co:int,i:int,r:Request,recipient_row_id:int,q:str='',offset:int=0):
    if not 0<=offset<=LIMIT or len(q)>150:raise HTTPException(422,'Filtro inválido')
    with db() as c:
        c.execute('BEGIN');admin(c,r,co);camp=campaign(c,co,i);v=recipient_row(c,co,i,recipient_row_id)
        if camp['state'] not in ('activa','pausada','finalizada','cancelada') or not has_action(c,co,i,v['id']):
            return {'items':[],'count':0,'offset':offset,'page_size':PAGE,'note':'Se requiere una campaña iniciada y un contacto realizado, interés o reunión registrados.'}
        match,args=matching(c,co,v)
        sql=""" FROM crm_opportunities o JOIN crm_opportunity_events e ON e.company_id=o.company_id AND e.opportunity_id=o.id
          AND e.revision=(SELECT MAX(x.revision) FROM crm_opportunity_events x WHERE x.company_id=e.company_id AND x.opportunity_id=e.opportunity_id)
          WHERE o.company_id=? AND """+match+""" AND NOT EXISTS(SELECT 1 FROM crm_campaign_attribution a
          WHERE a.company_id=o.company_id AND a.opportunity_id=o.id AND a.state='linked' AND a.revision=
          (SELECT MAX(x.revision) FROM crm_campaign_attribution x WHERE x.company_id=a.company_id AND x.opportunity_id=a.opportunity_id))"""
        args=[co,*args]
        if q.strip():sql+=' AND instr(lower(e.title),lower(?))>0';args.append(q.strip())
        n=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0]
        items=rows(c,'SELECT o.id,e.title,e.stage,e.amount_cents,e.revision'+sql+' ORDER BY o.id DESC LIMIT ? OFFSET ?',args+[PAGE,offset])
        for x in items:x['attribution_revision']=current(c,co,x['id'])['revision']
        return {'items':items,'count':n,'offset':offset,'page_size':PAGE}

def validate(d,fields):
    if set(d)!=fields or type(d['revision']) is not int or d['revision']<0 or type(d['campaign_revision']) is not int or d['campaign_revision']<=0:
        raise HTTPException(422,'Revisión incompatible')
    if not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:raise HTTPException(422,'Motivo obligatorio')

def write(c,u,co,i,j,v,camp,rev,state,reason):
    c.execute("""INSERT INTO crm_campaign_attribution(company_id,opportunity_id,revision,campaign_id,recipient_row_id,campaign_revision,state,reason,actor)
      VALUES(?,?,?,?,?,?,?,?,?)""",(co,j,rev,i,v,camp['revision'],state,reason.strip(),u['id']))
    audit(c,u,co,'crm.campaign.attribution.'+state,f'{i}/{j}/{rev}')
    return {'id':j,'revision':rev}

def link(co:int,i:int,r:Request,d:dict):
    validate(d,{'revision','campaign_revision','opportunity_id','recipient_row_id','reason'})
    if any(type(d[k]) is not int or d[k]<=0 for k in ('opportunity_id','recipient_row_id')):raise HTTPException(422,'Identificador inválido')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);camp=campaign(c,co,i);v=recipient_row(c,co,i,d['recipient_row_id']);j=d['opportunity_id']
        old=current(c,co,j)
        if old['revision']!=d['revision'] or old['state']=='linked' or camp['revision']!=d['campaign_revision']:
            raise HTTPException(409,'Atribución o revisión modificada')
        if camp['state'] not in ('activa','pausada','finalizada','cancelada') or not has_action(c,co,i,v['id']):
            raise HTTPException(409,'No existe una interacción comercial registrada')
        match,args=matching(c,co,v)
        if not c.execute('SELECT 1 FROM crm_opportunities o WHERE o.company_id=? AND o.id=? AND '+match,[co,j,*args]).fetchone():
            raise HTTPException(404,'Oportunidad compatible no encontrada')
        return write(c,u,co,i,j,v['id'],camp,old['revision']+1,'linked',d['reason'])

def revoke(co:int,i:int,j:int,r:Request,d:dict):
    validate(d,{'revision','campaign_revision','reason'})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=admin(c,r,co);camp=campaign(c,co,i);old=current(c,co,j)
        if old['state']!='linked' or old.get('campaign_id')!=i:raise HTTPException(404,'Atribución no encontrada')
        if old['revision']!=d['revision'] or camp['revision']!=d['campaign_revision']:raise HTTPException(409,'Revisión modificada')
        return write(c,u,co,i,j,old['recipient_row_id'],camp,old['revision']+1,'revoked',d['reason'])

def ratio(n,d):
    return (n*10000+d//2)//d if d else None

def metrics(c,co,i,camp):
    sql=""" FROM crm_campaign_attribution a JOIN crm_opportunity_events e ON e.company_id=a.company_id AND e.opportunity_id=a.opportunity_id
      AND e.revision=(SELECT MAX(x.revision) FROM crm_opportunity_events x WHERE x.company_id=e.company_id AND x.opportunity_id=e.opportunity_id)
      WHERE a.company_id=? AND a.campaign_id=? AND a.state='linked'
      AND a.revision=(SELECT MAX(x.revision) FROM crm_campaign_attribution x WHERE x.company_id=a.company_id AND x.opportunity_id=a.opportunity_id)"""
    args=[co,i]
    stages={k:{'count':0,'amount_cents':0,'weighted_cents':0} for k in STAGES}
    for v in c.execute('SELECT e.stage,COUNT(*) n,SUM(e.amount_cents) amount,SUM((e.amount_cents*e.probability_bp+5000)/10000) weighted'+sql+' GROUP BY e.stage',args):
        stages[v['stage']]={'count':v['n'],'amount_cents':v['amount'],'weighted_cents':v['weighted']}
    n=sum(v['count'] for v in stages.values())
    converted=c.execute('SELECT COUNT(DISTINCT a.recipient_row_id)'+sql,args).fetchone()[0]
    prepared=c.execute('SELECT COUNT(*) FROM crm_campaign_recipients WHERE company_id=? AND campaign_id=?',(co,i)).fetchone()[0]
    contacted=c.execute("SELECT COUNT(DISTINCT recipient_row_id) FROM crm_campaign_actions WHERE company_id=? AND campaign_id=? AND direction='saliente'",(co,i)).fetchone()[0]
    responded=c.execute("SELECT COUNT(DISTINCT recipient_row_id) FROM crm_campaign_actions WHERE company_id=? AND campaign_id=? AND direction='entrante'",(co,i)).fetchone()[0]
    cost=costs(c,co,i,camp['budget_cents'])['net_cents']
    won=stages['ganada']['amount_cents'];wins=stages['ganada']['count'];closed=wins+stages['perdida']['count']
    return sql,args,{'stages':stages,'opportunities':n,'converted_rows':converted,'prepared_rows':prepared,'contacted_rows':contacted,'responding_rows':responded,
      'conversion_bp':ratio(converted,prepared),'win_bp':ratio(wins,closed),'net_cost_cents':cost,
      'cost_per_contact_cents':(cost+contacted//2)//contacted if contacted else None,
      'cost_per_opportunity_cents':(cost+n//2)//n if n else None,
      'won_estimate_cents':won,'open_weighted_cents':sum(stages[k]['weighted_cents'] for k in OPEN),
      'won_estimate_to_cost_bp':ratio(won,cost),'roi_bp':None}

def listing(co:int,i:int,r:Request,offset:int=0):
    if not 0<=offset<=LIMIT:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co);camp=campaign(c,co,i)
        sql,args,m=metrics(c,co,i,camp)
        items=rows(c,'SELECT a.opportunity_id,a.revision,a.recipient_row_id,a.reason,e.title,e.stage,e.amount_cents,e.probability_bp,e.closed_date'+sql+' ORDER BY a.opportunity_id DESC LIMIT ? OFFSET ?',args+[PAGE,offset])
        return {'items':items,'count':m['opportunities'],'offset':offset,'page_size':PAGE,'metrics':m,
          'note':'Atribución manual exclusiva por oportunidad. Conversiones por fila/canal preparada. Los importes ganados son estimaciones CRM, no ingresos ni márgenes contabilizados. ROI no disponible sin beneficio real.'}

def history(co:int,i:int,r:Request,offset:int=0):
    if not 0<=offset<=100000:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');u=access(c,r,co);require_global(c,u,co);campaign(c,co,i)
        n=c.execute('SELECT COUNT(*) FROM crm_campaign_attribution WHERE company_id=? AND campaign_id=?',(co,i)).fetchone()[0]
        items=rows(c,'SELECT * FROM crm_campaign_attribution WHERE company_id=? AND campaign_id=? ORDER BY created DESC,opportunity_id DESC,revision DESC LIMIT ? OFFSET ?',(co,i,PAGE,offset))
        return {'items':items,'count':n,'offset':offset,'page_size':PAGE}
