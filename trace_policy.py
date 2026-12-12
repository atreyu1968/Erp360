"""Opt-in mandatory trace policy. Changes require zero physical stock."""
from fastapi import Request, HTTPException

def register_trace_policy(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS product_trace_policy(
            company_id INTEGER NOT NULL REFERENCES companies(id),product_id INTEGER PRIMARY KEY REFERENCES products(id),
            mode TEXT NOT NULL CHECK(mode IN ('lote','serie')))""")
        c.execute('PRAGMA user_version=19')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/products/{i}/trace-policy',save_policy,methods=['PUT'])

def mode(c,co,p):
    x=c.execute('SELECT mode FROM product_trace_policy WHERE company_id=? AND product_id=?',(co,p)).fetchone()
    return x['mode'] if x else 'voluntaria'

def require_kind(c,co,p,k):
    m=mode(c,co,p)
    if m!='voluntaria' and m!=k:raise HTTPException(409,'El artículo exige identificación por '+m)

def require_complete(c,co,p,q,identified):
    if mode(c,co,p)!='voluntaria' and q!=identified:raise HTTPException(409,'El artículo requiere identificación completa por lote o serie')

def save_policy(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'articulos',True);permit(c,u,co,'almacen',True)
        one(c,'SELECT id FROM products WHERE company_id=? AND id=?',(co,i))
        m=value(d,'mode')
        if m not in ('voluntaria','lote','serie'):raise HTTPException(422,'Modo inválido')
        if m==mode(c,co,i):return {'ok':True}
        if c.execute('SELECT 1 FROM stock_movements WHERE company_id=? AND product_id=? GROUP BY warehouse_id HAVING SUM(quantity)!=0',(co,i)).fetchone():raise HTTPException(409,'El cambio de política requiere saldo cero en todos los almacenes')
        if m=='voluntaria':c.execute('DELETE FROM product_trace_policy WHERE company_id=? AND product_id=?',(co,i))
        else:c.execute('INSERT INTO product_trace_policy(company_id,product_id,mode) VALUES(?,?,?) ON CONFLICT(product_id) DO UPDATE SET mode=excluded.mode WHERE product_trace_policy.company_id=excluded.company_id',(co,i,m))
        audit(c,u,co,'trace.policy',f'{i}:{m}');return {'ok':True}
