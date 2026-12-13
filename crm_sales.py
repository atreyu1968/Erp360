"""CRM to sales trace: link existing quotation roots, without creating or issuing documents."""
from fastapi import Request,HTTPException
from crm_opportunities import access,get as opportunity,latest,origin,OPEN
from crm_acl import require_opportunity
from crm_teams import admin
from crm_sales_finance import register_financial_trace,capabilities,trace_finance,unknown_movements
from crm_sales_margin import register_margin,margin

PAGE=100
KINDS=('presupuesto','pedido','albaran','factura_borrador')

def register_crm_sales(g):
    register_financial_trace(g)
    register_margin(g)
    globals().update({k:g[k] for k in ('app','db','permit','rows','one','audit','convert_document')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS crm_sales_links(
          company_id INTEGER NOT NULL,quotation_id INTEGER NOT NULL REFERENCES documents(id),
          revision INTEGER NOT NULL CHECK(revision>0),opportunity_id INTEGER NOT NULL,
          state TEXT NOT NULL CHECK(state IN ('linked','revoked')),
          reason TEXT NOT NULL CHECK(length(trim(reason)) BETWEEN 1 AND 500),
          actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,quotation_id,revision),
          FOREIGN KEY(company_id,opportunity_id) REFERENCES crm_opportunities(company_id,id))""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS crm_sales_links_no_{op.lower()} BEFORE {op} ON crm_sales_links
              BEGIN SELECT RAISE(ABORT,'Historial CRM de ventas protegido'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS crm_sales_links_sequence BEFORE INSERT ON crm_sales_links
          WHEN NEW.revision<>COALESCE((SELECT MAX(revision)+1 FROM crm_sales_links l
            WHERE l.company_id=NEW.company_id AND l.quotation_id=NEW.quotation_id),1)
          OR NOT EXISTS(SELECT 1 FROM documents d WHERE d.company_id=NEW.company_id AND d.id=NEW.quotation_id
            AND d.kind='presupuesto' AND d.source_id IS NULL)
          OR (NEW.state='linked' AND EXISTS(SELECT 1 FROM crm_sales_links l WHERE l.company_id=NEW.company_id
            AND l.quotation_id=NEW.quotation_id AND l.revision=NEW.revision-1 AND l.state='linked'))
          OR (NEW.state='revoked' AND NOT EXISTS(SELECT 1 FROM crm_sales_links l WHERE l.company_id=NEW.company_id
            AND l.quotation_id=NEW.quotation_id AND l.revision=NEW.revision-1 AND l.state='linked' AND l.opportunity_id=NEW.opportunity_id))
          BEGIN SELECT RAISE(ABORT,'Vínculo o revisión incompatible'); END""")
        c.execute('CREATE INDEX IF NOT EXISTS crm_sales_links_opportunity ON crm_sales_links(company_id,opportunity_id,quotation_id,revision)')
        c.execute('PRAGMA user_version=110')
    g['migrate']=migrate
    root='/api/c/{co}/crm/opportunities/{i}/sales'
    for method,suffix,fn in [('GET','',listing),('GET','/options',options),('GET','/history',history),
      ('POST','',link),('POST','/{j}/revoke',revoke),('POST','/{j}/convert',convert_linked),('GET','/{j}/margin',margin_detail)]:
        app.add_api_route(root+suffix,fn,methods=[method])

def allowed(c,r,co,i,write=False):
    u=admin(c,r,co) if write else access(c,r,co)
    permit(c,u,co,'ventas',write)
    require_opportunity(c,u,co,i)
    return u,opportunity(c,co,i)

def current(c,co,j):
    v=c.execute('SELECT * FROM crm_sales_links WHERE company_id=? AND quotation_id=? ORDER BY revision DESC LIMIT 1',(co,j)).fetchone()
    return dict(v) if v else {'revision':0,'state':'revoked'}

def resolved(c,co,h):
    return origin(c,co,h['prospect_id'],h['contact_id'])

def eligible(c,co,h):
    p=resolved(c,co,h)
    if not p['contact_active'] or latest(c,co,h['id'])['stage']=='perdida':
        raise HTTPException(409,'Se requiere una oportunidad no perdida y un cliente activo')
    return p['resolved_contact_id']

def document(c,co,j):
    return dict(one(c,'SELECT * FROM documents WHERE company_id=? AND id=?',(co,j)))

def amounts(c,j):
    return dict(c.execute('SELECT COALESCE(SUM(base),0) base_cents,COALESCE(SUM(tax_amount),0) tax_cents,COALESCE(SUM(base+tax_amount),0) total_cents FROM lines WHERE document_id=?',(j,)).fetchone())

def trace(c,co,j):
    v=document(c,co,j)
    if v['kind']!='presupuesto' or v['source_id'] is not None:raise HTTPException(409,'Raíz documental incompatible')
    result=[]
    customer=v['contact_id'];center=v['center_id']
    for k in KINDS:
        if v['kind']!=k or v['contact_id']!=customer or v['center_id']!=center:
            return result,False
        result.append({**{x:v[x] for x in ('id','kind','date','status','source_id','contact_id','center_id')},**amounts(c,v['id'])})
        children=rows(c,'SELECT * FROM documents WHERE company_id=? AND source_id=?',(co,v['id']))
        if not children:return result,True
        if len(children)!=1 or k==KINDS[-1]:return result,False
        v=children[0]
    return result,True

def options(co:int,i:int,r:Request,offset:int=0):
    if not 0<=offset<=100000:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');_,h=allowed(c,r,co,i,True);ct=eligible(c,co,h)
        sql=""" FROM documents d WHERE d.company_id=? AND d.contact_id=? AND d.kind='presupuesto' AND d.source_id IS NULL
          AND NOT EXISTS(SELECT 1 FROM crm_sales_links l WHERE l.company_id=d.company_id AND l.quotation_id=d.id
            AND l.state='linked' AND l.revision=(SELECT MAX(x.revision) FROM crm_sales_links x WHERE x.company_id=l.company_id AND x.quotation_id=l.quotation_id))"""
        args=[co,ct]
        n=c.execute('SELECT COUNT(*)'+sql,args).fetchone()[0]
        items=rows(c,'SELECT d.id,d.date,d.status,d.center_id'+sql+' ORDER BY d.id DESC LIMIT ? OFFSET ?',args+[PAGE,offset])
        for v in items:v.update(amounts(c,v['id']),link_revision=current(c,co,v['id'])['revision'])
        return {'items':items,'count':n,'offset':offset,'page_size':PAGE}

def check(d,keys):
    if set(d)!=keys or type(d['revision']) is not int or d['revision']<0:
        raise HTTPException(422,'Revisión incompatible')
    if not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:raise HTTPException(422,'Motivo obligatorio')

def write(c,u,co,i,j,rev,state,reason):
    c.execute('INSERT INTO crm_sales_links(company_id,quotation_id,revision,opportunity_id,state,reason,actor) VALUES(?,?,?,?,?,?,?)',
      (co,j,rev,i,state,reason.strip(),u['id']))
    audit(c,u,co,'crm.sales.link.'+state,f'{i}/{j}/{rev}')
    return {'id':j,'revision':rev}

def link(co:int,i:int,r:Request,d:dict):
    check(d,{'revision','quotation_id','reason'})
    j=d['quotation_id']
    if type(j) is not int or j<=0:raise HTTPException(422,'Presupuesto inválido')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u,h=allowed(c,r,co,i,True);ct=eligible(c,co,h);v=document(c,co,j)
        if v['kind']!='presupuesto' or v['source_id'] is not None or v['contact_id']!=ct:
            raise HTTPException(409,'El presupuesto no corresponde al cliente de la oportunidad')
        old=current(c,co,j)
        if old['revision']!=d['revision'] or old['state']=='linked':raise HTTPException(409,'Vínculo o revisión modificada')
        _,ok=trace(c,co,j)
        if not ok:raise HTTPException(409,'Cadena documental incompatible')
        return write(c,u,co,i,j,old['revision']+1,'linked',d['reason'])

def revoke(co:int,i:int,j:int,r:Request,d:dict):
    check(d,{'revision','reason'})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u,h=allowed(c,r,co,i,True);old=current(c,co,j)
        if old['state']!='linked' or old.get('opportunity_id')!=i:raise HTTPException(404,'Vínculo no encontrado')
        if old['revision']!=d['revision']:raise HTTPException(409,'Revisión modificada')
        return write(c,u,co,i,j,old['revision']+1,'revoked',d['reason'])

def listing(co:int,i:int,r:Request,offset:int=0):
    if not 0<=offset<=100000:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');u,h=allowed(c,r,co,i)
        sql=""" FROM crm_sales_links l WHERE l.company_id=? AND l.opportunity_id=? AND l.state='linked'
          AND l.revision=(SELECT MAX(x.revision) FROM crm_sales_links x WHERE x.company_id=l.company_id AND x.quotation_id=l.quotation_id)"""
        n=c.execute('SELECT COUNT(*)'+sql,(co,i)).fetchone()[0]
        items=rows(c,'SELECT l.*'+sql+' ORDER BY l.quotation_id DESC LIMIT ? OFFSET ?',(co,i,PAGE,offset))
        p=resolved(c,co,h)
        logistics_access=True
        try:permit(c,u,co,'almacen')
        except HTTPException as e:
            if e.status_code!=403:raise
            logistics_access=False
        permissions=capabilities(c,u,co)
        unknown=unknown_movements(c,co,permissions) if items else {}
        for v in items:
            docs,ok=trace(c,co,v['quotation_id'])
            v.update(documents=docs,consistent=ok and bool(docs) and docs[0]['contact_id']==p['resolved_contact_id'])
            v['logistics']=logistics(c,co,docs) if logistics_access and v['consistent'] else None
            v['finance']=trace_finance(c,co,docs,permissions,unknown) if v['consistent'] else None
        return {'items':items,'count':n,'offset':offset,'page_size':PAGE,'resolved_contact_id':p['resolved_contact_id'],'logistics_access':logistics_access,'financial_permissions':permissions,
          'note':'Trazabilidad de documentos comerciales existentes. Los importes de cada etapa no se suman entre sí. Una factura borrador no equivale a factura emitida, ingreso o cobro.'}

def history(co:int,i:int,r:Request,offset:int=0):
    if not 0<=offset<=100000:raise HTTPException(422,'Página inválida')
    with db() as c:
        c.execute('BEGIN');allowed(c,r,co,i)
        n=c.execute('SELECT COUNT(*) FROM crm_sales_links WHERE company_id=? AND opportunity_id=?',(co,i)).fetchone()[0]
        return {'items':rows(c,'SELECT * FROM crm_sales_links WHERE company_id=? AND opportunity_id=? ORDER BY created DESC,quotation_id DESC,revision DESC LIMIT ? OFFSET ?',(co,i,PAGE,offset)),
          'count':n,'offset':offset,'page_size':PAGE}


def convert_linked(co:int,i:int,j:int,r:Request,d:dict):
    """Advance a linked chain without duplicating conversion logic or changing CRM stage."""
    if set(d)!={'revision','source_id','reason'} or type(d['revision']) is not int or d['revision']<=0 or type(d['source_id']) is not int or d['source_id']<=0:
        raise HTTPException(422,'Selección incompatible')
    if not isinstance(d['reason'],str) or not 1<=len(d['reason'].strip())<=500:raise HTTPException(422,'Motivo obligatorio')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u,h=allowed(c,r,co,i,True);ct=eligible(c,co,h)
        l=current(c,co,j)
        if l['state']!='linked' or l.get('opportunity_id')!=i:raise HTTPException(404,'Vínculo no encontrado')
        if l['revision']!=d['revision']:raise HTTPException(409,'Vínculo modificado')
        docs,ok=trace(c,co,j)
        if not ok or not docs or docs[0]['contact_id']!=ct:raise HTTPException(409,'Cadena incompatible')
        pos=next((n for n,v in enumerate(docs) if v['id']==d['source_id']),None)
        if pos is None:raise HTTPException(404,'Documento ajeno a la cadena')
        if pos+1<len(docs):return {'id':docs[pos+1]['id'],'repeated':True}
        if docs[pos]['kind']==KINDS[-1]:raise HTTPException(422,'La cadena comercial termina en factura borrador')
        child=convert_document(c,u,co,docs[pos]['id'])
        audit(c,u,co,'crm.sales.convert',f"{i}/{j}/{docs[pos]['id']}/{child}: {d['reason'].strip()}")
        return {'id':child,'repeated':False}

def logistics(c,co,docs):
    """Read actual stock events, not inferred document statuses."""
    order=next((v for v in docs if v['kind']=='pedido'),None)
    delivery=next((v for v in docs if v['kind']=='albaran'),None)
    reservations=[]
    if order:
        reservations=rows(c,"""SELECT r.id,r.status,r.created,r.closed,r.warehouse_id,w.name warehouse
          FROM sale_reservations r JOIN warehouses w ON w.id=r.warehouse_id AND w.company_id=r.company_id
          WHERE r.company_id=? AND r.order_id=? ORDER BY r.id DESC LIMIT 100""",(co,order['id']))
    dispatch=None
    if delivery:
        b=c.execute("SELECT id,created FROM stock_batches WHERE company_id=? AND kind='expedicion' AND source_id=?",(co,delivery['id'])).fetchone()
        if b:
            dispatch={**dict(b),'movements':rows(c,"""SELECT m.id,m.product_id,p.name product,m.warehouse_id,w.name warehouse,
                -m.quantity dispatched_qty,COALESCE((SELECT SUM(rt.quantity) FROM stock_returns rt WHERE rt.company_id=m.company_id AND rt.original_movement_id=m.id),0) returned_qty
              FROM stock_movements m JOIN products p ON p.id=m.product_id AND p.company_id=m.company_id
              JOIN warehouses w ON w.id=m.warehouse_id AND w.company_id=m.company_id
              WHERE m.company_id=? AND m.batch_id=? AND m.quantity<0 ORDER BY m.id""",(co,b['id']))}
    return {'order_id':order['id'] if order else None,'delivery_id':delivery['id'] if delivery else None,
            'reservations':reservations,'active_reservation':any(v['status']=='activa' for v in reservations),
            'dispatch':dispatch}


def margin_detail(co:int,i:int,j:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u,h=allowed(c,r,co,i)
        for k in ('gestion','compras','almacen','facturacion','contabilidad'):permit(c,u,co,k)
        l=current(c,co,j)
        if l['state']!='linked' or l.get('opportunity_id')!=i:raise HTTPException(404,'Vínculo no encontrado')
        docs,ok=trace(c,co,j)
        if not ok or not docs or docs[0]['contact_id']!=resolved(c,co,h)['resolved_contact_id']:
            raise HTTPException(409,'Cadena incompatible')
        finance=trace_finance(c,co,docs,{'facturacion':True,'contabilidad':True,'tesoreria':False},{})
        return margin(c,co,docs,finance)
