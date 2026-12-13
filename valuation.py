"""Operational FIFO and moving weighted-average estimates per warehouse.

Quantities are thousandths of a unit; costs are cents per unit.
Exact rational arithmetic is used until display rounding. Missing input costs
propagate as unknown, never as zero. This is not a financial ledger.
"""
from collections import defaultdict, deque
from fractions import Fraction
from fastapi import Request

def register_valuation(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        cols={x['name'] for x in c.execute('PRAGMA table_info(stock_movements)')}
        if 'unit_cost' not in cols:
            c.execute('ALTER TABLE stock_movements ADD COLUMN unit_cost INTEGER CHECK(unit_cost>=0)')
        c.execute('PRAGMA user_version=10')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/valuation',valuation,methods=['GET'])

def cents(v):
    if v is None:return None
    return (2*v.numerator+v.denominator)//(2*v.denominator)

def total(parts):
    if any(cost is None for q,cost in parts):return None
    return sum((q*cost for q,cost in parts),Fraction(0))

class Pool:
    def __init__(self):
        self.layers=deque();self.quantity=0;self.average_value=Fraction(0)
    def add(self,parts,avg):
        q=sum(n for n,v in parts)
        self.layers.extend(parts)
        self.quantity+=q
        self.average_value=None if self.average_value is None or avg is None else self.average_value+q*avg
    def remove(self,q):
        if q>self.quantity:raise ValueError('Historical negative stock')
        avg=None if self.average_value is None else self.average_value/self.quantity
        rem=q;parts=[]
        while rem:
            n,cost=self.layers.popleft();take=min(n,rem)
            parts.append((take,cost));rem-=take
            if n>take:self.layers.appendleft((n-take,cost))
        self.quantity-=q
        self.average_value=Fraction(0) if not self.quantity else None if avg is None else self.quantity*avg
        return parts,avg
    def values(self):
        return total(self.layers),self.average_value

def calculate(movements,include_outgoing=False):
    pools=defaultdict(Pool);transfers={};outgoing={}
    for m in movements:
        key=(m['warehouse_id'],m['product_id']);pool=pools[key];q=m['quantity']
        tk=(m['batch_id'],m['product_id'])
        transfer=m['kind'] in ('traspaso','traza_traspaso')
        if q<0:
            parts,avg=pool.remove(-q)
            fv=total(parts)
            outgoing[m['id']]=(None if fv is None else fv/(-q),avg)
            if transfer:transfers[tk]=(parts,avg)
        else:
            if transfer:
                parts,avg=transfers.pop(tk)
                if sum(n for n,v in parts)!=q:raise ValueError('Transfer quantity mismatch')
            else:
                cost=m['unit_cost']
                avg=None if cost is None else Fraction(cost,1000)
                fifo=avg
                if m['kind']=='devolucion_cliente':
                    # Original issue's mean consumed cost; not a specific returned FIFO layer.
                    fifo,avg=outgoing.get(m['original_movement_id'],(None,None))
                parts=[(q,fifo)]
            pool.add(parts,avg)
    if transfers:raise ValueError('Incomplete transfer')
    return (pools,outgoing) if include_outgoing else pools

def valuation(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');u=auth(c,r);permit(c,u,co,'almacen');permit(c,u,co,'compras')
        ms=rows(c,"""SELECT m.*,b.kind,rt.original_movement_id FROM stock_movements m
        JOIN stock_batches b ON b.id=m.batch_id AND b.company_id=m.company_id
        LEFT JOIN stock_returns rt ON rt.batch_id=b.id AND rt.company_id=b.company_id AND b.kind='devolucion_cliente'
        WHERE m.company_id=? ORDER BY m.id""",(co,))
        from fastapi import HTTPException
        try:pools=calculate(ms)
        except (ValueError,KeyError,ZeroDivisionError):raise HTTPException(409,'Histórico incompatible con la valoración; revisar movimientos')
        ws={x['id']:x['name'] for x in rows(c,'SELECT id,name FROM warehouses WHERE company_id=?',(co,))}
        ps={x['id']:x for x in rows(c,'SELECT id,sku,name FROM products WHERE company_id=?',(co,))}
        result=[];fv=Fraction(0);av=Fraction(0);fu=au=0
        for (w,p),pool in pools.items():
            if not pool.quantity:continue
            f,a=pool.values()
            if f is None:fu+=1
            else:fv+=f
            if a is None:au+=1
            else:av+=a
            result.append({'warehouse_id':w,'warehouse':ws[w],'product_id':p,'sku':ps[p]['sku'],'product':ps[p]['name'],'quantity':pool.quantity,'fifo_value':cents(f),'pmp_value':cents(a)})
        return {'rows':result,'fifo_known_total':cents(fv),'pmp_known_total':cents(av),'fifo_unknown_rows':fu,'pmp_unknown_rows':au,
                'fifo_total':None if fu else cents(fv),'pmp_total':None if au else cents(av)}
