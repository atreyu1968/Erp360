"""Non-fiscal full reversal simulations, linked to a frozen original revision."""
import json
from datetime import date
from fastapi import Request,HTTPException
from recurring import save
from fiscal import group

def register_special(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS draft_reversals(
            original_id INTEGER NOT NULL REFERENCES invoice_preparations(id),
            original_revision INTEGER NOT NULL,
            reversal_id INTEGER NOT NULL UNIQUE REFERENCES invoice_preparations(id),
            PRIMARY KEY(original_id,original_revision))""")
        c.execute('PRAGMA user_version=25')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/billing/preparations/{i}/reverse',reverse,methods=['POST'])

def reverse(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True);permit(c,u,co,'ventas')
        x=one(c,'SELECT * FROM invoice_preparations WHERE company_id=? AND id=?',(co,i))
        rev=d.get('revision');sid=d.get('series_id')
        if type(rev) is not int or type(sid) is not int:raise HTTPException(422,'Revisión y serie obligatorias')
        reason=value(d,'reason',300)
        old=json.loads(x['snapshot'])
        if rev!=x['revision']:raise HTTPException(409,'El borrador ha cambiado')
        if old.get('status')!='borrador_no_fiscal' or old.get('number') is not None or old['series']['kind']=='rectificativa':raise HTTPException(422,'Solo se simula la reversión de un borrador ordinario o simplificado')
        series=one(c,"SELECT * FROM invoice_series WHERE company_id=? AND id=? AND kind='rectificativa' AND year=?",(co,sid,date.today().year))
        prev=c.execute('SELECT reversal_id FROM draft_reversals WHERE original_id=? AND original_revision=?',(i,rev)).fetchone()
        if prev:
            previous=json.loads(one(c,'SELECT snapshot FROM invoice_preparations WHERE company_id=? AND id=?',(co,prev[0]))['snapshot'])
            if previous['series']['code']!=series['code'] or previous['correction']['reason']!=reason:raise HTTPException(409,'Ya existe una reversión para esta revisión')
            return {'id':prev[0],'replayed':True}
        original=one(c,'SELECT contact_id,center_id FROM documents WHERE company_id=? AND id=?',(co,x['source_id']))
        source=c.execute("INSERT INTO documents(company_id,kind,contact_id,date,created_by,center_id) VALUES(?,'factura_borrador',?,?,?,?)",(co,original['contact_id'],date.today().isoformat(),u['id'],original['center_id'])).lastrowid
        lines=[]
        for l in old['lines']:
            l=dict(l)
            for k in ('quantity','base','tax_amount','gross','discount_amount','surcharge_amount'):
                if k in l:l[k]=-l[k]
            lines.append(l)
        c.executemany('INSERT INTO lines(document_id,description,quantity,price,tax,base,tax_amount) VALUES(?,?,?,?,?,?,?)',[(source,l['description'],l['quantity'],l['price'],l['tax'],l['base'],l['tax_amount']) for l in lines])
        totals={k:(v if k=='withholding_rate' else -v) for k,v in old['totals'].items()}
        s=dict(source_id=source,source_ids=[source],document_date=date.today().isoformat(),prepared_date=date.today().isoformat(),issuer=old['issuer'],customer=old['customer'],series={k:series[k] for k in ('code','kind','year')},lines=lines,taxes=group(lines),totals=totals,number=None,status='borrador_no_fiscal',correction={'original_id':i,'original_revision':rev,'reason':reason,'mode':'reversion_total_simulada'},warnings=old['warnings']+['Simulación de reversión total de un borrador no emitido. No rectifica una factura fiscal ni genera devolución de dinero.'])
        j=save(c,co,u,s,series,[source]);c.execute('INSERT INTO draft_reversals VALUES(?,?,?)',(i,rev,j));audit(c,u,co,'billing.reverse',f'{i}:{rev}>{j}')
        return {'id':j,'replayed':False}
