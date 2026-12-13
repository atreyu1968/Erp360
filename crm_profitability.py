"""Current CRM margin coverage, grouped by explicit commercial dimensions."""
from collections import defaultdict
from datetime import date
from fractions import Fraction
from fastapi import Request,HTTPException
from crm_opportunities import access,get as opportunity
from crm_acl import require_global
from crm_teams import bulk_assignments
from crm_campaigns import get as campaign
from crm_campaign_costs import totals as campaign_costs
from crm_sales_finance import trace_finance
from crm_sales_margin import margin,valuation_context
from management_profitability import rnd

LIMIT=2000
PAGE=100
DIMENSIONS=('cliente','comercial','centro','campana')
METHODS=('fifo','pmp')

def register_crm_profitability(g):
    globals().update({k:g[k] for k in ('app','db','permit','rows')})
    app.add_api_route('/api/c/{co}/crm/profitability',report,methods=['GET'])

def empty():
    return {'chains':0,'states':{},'methods':{k:{'covered':0,'base_cents':0,'cost_cents':0,'margin_cents':0} for k in METHODS}}

def add(group,m):
    group['chains']+=1
    state=m['state']
    group['states'][state]=group['states'].get(state,0)+1
    for k in METHODS:
        v=(m.get('methods') or {}).get(k,{})
        if v.get('margin_cents') is None:continue
        d=group['methods'][k];d['covered']+=1
        d['base_cents']+=m['posted_base_cents']
        d['cost_cents']+=v['dispatch_cost_cents']
        d['margin_cents']+=v['margin_cents']

def finish(g):
    for v in g['methods'].values():
        v['coverage_bp']=rnd(Fraction(v['covered']*10000,g['chains'])) if g['chains'] else None
        v['complete']=g['chains']>0 and v['covered']==g['chains']
        v['margin_bp']=rnd(Fraction(v['margin_cents']*10000,v['base_cents'])) if v['covered'] and v['base_cents'] else None
        if not v['covered']:
            for k in ('base_cents','cost_cents','margin_cents'):v[k]=None
    return g

def contribution(g,cost,missing_opportunities):
    out={}
    for k,v in g['methods'].items():
        complete=v['complete'] and not missing_opportunities
        balance=v['margin_cents']-cost if complete else None
        out[k]={'contribution_cents':balance,
                'contribution_to_campaign_cost_bp':rnd(Fraction(balance*10000,cost)) if balance is not None and cost else None}
    return out

def build(c,co,group_by='cliente',campaign_id=None,offset=0,page_size=PAGE):
    if type(offset) is not int or type(page_size) is not int or not 0<=offset<=LIMIT or not 1<=page_size<=PAGE:raise HTTPException(422,'Página inválida')
    if group_by not in DIMENSIONS or (campaign_id is not None and campaign_id<=0):raise HTTPException(422,'Filtro inválido')
    from crm_sales import trace,resolved
    camp=campaign(c,co,campaign_id) if campaign_id is not None else None
    sql=""" FROM crm_sales_links l LEFT JOIN crm_campaign_attribution a ON a.company_id=l.company_id
        AND a.opportunity_id=l.opportunity_id AND a.state='linked' AND a.revision=(SELECT MAX(x.revision)
        FROM crm_campaign_attribution x WHERE x.company_id=a.company_id AND x.opportunity_id=a.opportunity_id)
      WHERE l.company_id=? AND l.state='linked' AND l.revision=(SELECT MAX(x.revision) FROM crm_sales_links x
        WHERE x.company_id=l.company_id AND x.quotation_id=l.quotation_id)"""
    args=[co]
    if camp:sql+=' AND a.campaign_id=?';args.append(campaign_id)
    links=rows(c,'SELECT l.quotation_id,l.opportunity_id,a.campaign_id'+sql+' ORDER BY l.quotation_id LIMIT ?',args+[LIMIT+1])
    if len(links)>LIMIT:raise HTTPException(422,'Más de 2.000 cadenas vinculadas: selecciona una campaña; no se muestran totales parciales como globales')
    context=valuation_context(c,co) if links else None
    clients={v['id']:v['name'] for v in rows(c,"SELECT id,name FROM contacts WHERE company_id=? AND kind='cliente'",(co,))}
    users={v['id']:v['email'] for v in rows(c,'SELECT u.id,u.email FROM users u JOIN memberships m ON m.user_id=u.id WHERE m.company_id=?',(co,))}
    centers={v['id']:v['name'] for v in rows(c,'SELECT id,name FROM centers WHERE company_id=?',(co,))}
    campaigns={v['id']:v['code'] for v in rows(c,'SELECT id,code FROM crm_campaigns WHERE company_id=?',(co,))}
    labels={'cliente':clients,'comercial':users,'centro':centers,'campana':campaigns}
    groups={};total=empty();details=[];represented=set()
    assignments=bulk_assignments(c,co,(l['opportunity_id'] for l in links))
    origins={}
    for pos,l in enumerate(links):
        oid=l['opportunity_id']
        if oid not in origins:
            h=opportunity(c,co,oid)
            origins[oid]=resolved(c,co,h)['resolved_contact_id']
        client=origins[oid]
        represented.add(oid)
        docs,ok=trace(c,co,l['quotation_id'])
        assignment=assignments[oid]
        owner=assignment['owner_id'] if assignment['effective'] else None
        center=docs[0]['center_id'] if docs else None
        key={'cliente':client,'comercial':owner,'centro':center,'campana':l['campaign_id']}[group_by]
        consistent=ok and bool(docs) and docs[0]['contact_id']==client
        if consistent:
            f=trace_finance(c,co,docs,{'facturacion':True,'contabilidad':True,'tesoreria':False},{})
            m=margin(c,co,docs,f,context)
        else:m={'state':'cadena_incoherente','methods':None}
        if key not in groups:groups[key]={'id':key,'label':labels[group_by].get(key,'Sin asignar / general' if key is None else '#'+str(key)),**empty()}
        add(groups[key],m);add(total,m)
        if offset<=pos<offset+page_size:
            details.append({**l,'contact_id':client,'owner_id':owner,'center_id':center,'state':m['state'],
                'methods':{k:(m.get('methods') or {}).get(k,{}).get('margin_cents') for k in METHODS}})
    result={'group_by':group_by,'campaign_id':campaign_id,'as_at':date.today().isoformat(),
            'groups':[finish(g) for g in sorted(groups.values(),key=lambda g:(g['label'],g['id'] or 0))],
            'totals':finish(total),'items':details,'count':len(links),'offset':offset,'page_size':page_size,'limit':LIMIT,'campaign':None,
            'note':'Consulta de todos los vínculos actuales sin filtro temporal, hasta 2.000 cadenas. Totales y grupos de toda la selección; solo se pagina el detalle. Subtotales solo de cadenas conciliadas por método. Responsable efectivo actual, centro del presupuesto, atribución vigente. Margen bruto orientativo, no beneficio contable ni ROI.'}
    if camp:
        opps={v['opportunity_id'] for v in rows(c,"""SELECT a.opportunity_id FROM crm_campaign_attribution a
          WHERE a.company_id=? AND a.campaign_id=? AND a.state='linked' AND a.revision=(SELECT MAX(x.revision)
          FROM crm_campaign_attribution x WHERE x.company_id=a.company_id AND x.opportunity_id=a.opportunity_id)""",(co,campaign_id))}
        missing=len(opps-represented)
        cost=campaign_costs(c,co,campaign_id,camp['budget_cents'])['net_cents']
        result['campaign']={'id':campaign_id,'name':camp['name'],'net_cost_cents':cost,
            'attributed_opportunities':len(opps),'opportunities_without_chain':missing,
            'methods':contribution(result['totals'],cost,missing),
            'note':'El coste completo declarado de campaña se resta una única vez, solo con cobertura total de cadenas y oportunidades atribuidas. No se reparte entre clientes, comerciales ni centros. Contribución orientativa, no ROI real.'}
    return result

def authorize(c,r,co):
    u=access(c,r,co);require_global(c,u,co)
    for k in ('ventas','gestion','compras','almacen','facturacion','contabilidad'):permit(c,u,co,k)
    return u

def report(co:int,r:Request,group_by:str='cliente',campaign_id:int|None=None,offset:int=0,page_size:int=PAGE):
    with db() as c:
        c.execute('BEGIN');authorize(c,r,co)
        return build(c,co,group_by,campaign_id,offset,page_size)
