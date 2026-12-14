"""Bounded catalogue pages with company-scoped filters and stable ordering."""
import unicodedata
import os
from fastapi import Request,HTTPException

CATALOGUE_JOIN="""FROM products p
          LEFT JOIN product_classifications pc ON pc.product_id=p.id AND pc.company_id=p.company_id
          LEFT JOIN product_families f ON f.id=pc.family_id AND f.company_id=p.company_id
          LEFT JOIN product_families parent ON parent.id=f.parent_id AND parent.company_id=p.company_id
          LEFT JOIN product_trace_policy t ON t.product_id=p.id AND t.company_id=p.company_id"""
CATALOGUE_BODY="""erp_fold(p.sku||' '||p.name||' '||p.barcode||' '||p.category||' '||COALESCE(pc.brand,'')||' '||COALESCE(f.name,'')||' '||COALESCE(parent.name,'')||' '||COALESCE(t.mode,'voluntaria'))"""

def fold(v):
    return ''.join(ch for ch in unicodedata.normalize('NFD',str(v or '')).casefold() if unicodedata.category(ch)!='Mn')

def register_paging(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        for sql in (
          'CREATE INDEX IF NOT EXISTS ix_products_company_name ON products(company_id,name COLLATE NOCASE,id)',
          'CREATE INDEX IF NOT EXISTS ix_stock_company_wh_product ON stock_movements(company_id,warehouse_id,product_id,id)',
          'CREATE INDEX IF NOT EXISTS ix_trace_company_wh_unit ON trace_events(company_id,warehouse_id,trace_id)',
          'CREATE INDEX IF NOT EXISTS ix_purchase_company_status ON purchase_orders(company_id,status,warehouse_id)',
          'CREATE INDEX IF NOT EXISTS ix_purchase_lines_order ON purchase_lines(order_id,product_id)',
          'CREATE INDEX IF NOT EXISTS ix_lines_document ON lines(document_id)',
          'CREATE INDEX IF NOT EXISTS ix_reservations_company_status ON sale_reservations(company_id,status,warehouse_id)'
        ):c.execute(sql)
        c.execute('PRAGMA user_version=20')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/products-page',products_page,methods=['GET'])
    # Laboratory opt-in. The existing startup handler runs init() first.
    def start_lab_worker():
        app.state.lab_search_worker=None
        app.state.lab_search_preflight={'status':'disabled'}
        if os.environ.get('ERP360_LAB_FTS5') != '1':
            return
        from lab_catalogue_search import SyncWorker, startup_check
        worker=SyncWorker(g['DB'],CATALOGUE_JOIN,CATALOGUE_BODY,fold)
        result=startup_check(worker)
        app.state.lab_search_preflight=result
        if result['status']!='ok' or os.environ.get('ERP360_LAB_FTS5_SYNC') != '1':
            return
        app.state.lab_search_worker=worker
        worker.start()
    def stop_lab_worker():
        worker=getattr(app.state,'lab_search_worker',None)
        if worker is not None:
            worker.stop()
    app.on_event('startup')(start_lab_worker)
    app.on_event('shutdown')(stop_lab_worker)

def products_page(co:int,r:Request,page:int=1,size:int=25,q:str='',local:str='',status:str='all'):
    if not 1<=page<=1000000 or size not in (25,50,100) or len(q)>150 or len(local)>150 or status not in ('all','active','archived'):
        raise HTTPException(422,'Filtro o página inválidos')
    with db() as c:
        c.execute('BEGIN');permit(c,auth(c,r),co,'articulos')
        c.create_function('erp_fold',1,fold,deterministic=True)
        join=CATALOGUE_JOIN
        where=' WHERE p.company_id=?';args=[co]
        if status!='all':
            where+=' AND p.active=?';args.append(int(status=='active'))
        searchable=CATALOGUE_BODY
        # Experimental, opt-in and never installed by normal migrations.
        if os.environ.get('ERP360_LAB_FTS5') == '1':
            from lab_catalogue_search import candidates
            ids=candidates(c, [fold(t.strip()) for t in (q,local) if t.strip()])
            if ids is not None:
                if ids:
                    where+=' AND p.id IN ('+','.join('?' for _ in ids)+')';args.extend(ids)
                else:
                    where+=' AND 0'
        for term in (q,local):
            if term.strip():where+=' AND instr('+searchable+',?)>0';args.append(fold(term.strip()))
        total=c.execute('SELECT COUNT(*) '+join+where,args).fetchone()[0]
        page=min(page,max(1,(total+size-1)//size))
        items=rows(c,"""SELECT p.*,COALESCE(t.mode,'voluntaria') AS trace_mode,
          pc.family_id,pc.brand,pc.manufacturer,pc.pack_qty,f.name AS family_name,parent.name AS parent_name
          """+join+where+' ORDER BY p.name COLLATE NOCASE,p.id LIMIT ? OFFSET ?',(*args,size,(page-1)*size))
        return {'items':items,'total':total,'page':page,'size':size}
