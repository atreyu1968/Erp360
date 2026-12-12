"""Draft invoice revisions, monetary calculation and manual withholding. Not fiscal issuance."""
import json
from decimal import Decimal
from fastapi import Request,HTTPException
from fiscal import classify,group,warnings as fiscal_warnings

def register_billing_edit(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','value','scaled','roundint')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        if 'revision' not in {x['name'] for x in c.execute('PRAGMA table_info(invoice_preparations)')}:
            c.execute('ALTER TABLE invoice_preparations ADD COLUMN revision INTEGER NOT NULL DEFAULT 0')
        c.execute("""CREATE TABLE IF NOT EXISTS invoice_draft_revisions(
          preparation_id INTEGER NOT NULL REFERENCES invoice_preparations(id),revision INTEGER NOT NULL,
          snapshot TEXT NOT NULL,changed_by INTEGER NOT NULL REFERENCES users(id),
          reason TEXT NOT NULL,created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(preparation_id,revision))""")
        c.execute('PRAGMA user_version=22')
    g['migrate']=migrate
    for method,path,fn in [('PUT','billing/preparations/{i}',edit),('GET','billing/preparations/{i}/revisions',history),('GET','billing/preparations/{i}/revisions/{v}',revision_detail)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def calculate(d,region):
    ls=d.get('lines')
    if not isinstance(ls,list) or not 1<=len(ls)<=100:raise HTTPException(422,'Añade entre 1 y 100 líneas')
    rate=scaled(d.get('withholding_rate',0),100,10000)
    lines=[]
    for l in ls:
        if not isinstance(l,dict):raise HTTPException(422,'Línea inválida')
        desc=value(l,'description',500)
        q=scaled(l.get('quantity'),1000,100000000);price=scaled(l.get('price'));tax=scaled(l.get('tax'),100,10000)
        discount=scaled(l.get('discount',0),100,10000);subject=l.get('withholding',False)
        if not q or type(subject) is not bool:raise HTTPException(422,'Cantidad o indicador de retención inválido')
        surcharge=scaled(l.get('surcharge_rate',0),100,10000)
        reference=value(l,'fiscal_reference',500,False)
        treatment=classify(l,tax,surcharge,region,reference)
        gross=roundint(Decimal(q)*price/1000)
        base=roundint(Decimal(q)*price*(10000-discount)/10000000)
        quota=roundint(Decimal(base)*tax/10000)
        lines.append(dict(description=desc,quantity=q,price=price,tax=tax,discount=discount,gross=gross,discount_amount=gross-base,base=base,tax_amount=quota,withholding=subject,treatment=treatment,fiscal_reference=reference,surcharge_rate=surcharge,surcharge_amount=roundint(Decimal(base)*surcharge/10000)))
    base=sum(x['base'] for x in lines);tax=sum(x['tax_amount'] for x in lines);gross=sum(x['gross'] for x in lines)
    wb=sum(x['base'] for x in lines if x['withholding'])
    if rate and not wb:raise HTTPException(422,'Selecciona las líneas sujetas a retención')
    retained=roundint(Decimal(wb)*rate/10000)
    surcharge=sum(x['surcharge_amount'] for x in lines)
    return dict(lines=lines,taxes=group(lines),totals=dict(base=base,tax=tax,surcharge=surcharge,total=base+tax+surcharge,gross=gross,discount=gross-base,withholding_base=wb,withholding_rate=rate,withholding=retained,payable=base+tax+surcharge-retained))

def edit(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True)
        x=one(c,'SELECT * FROM invoice_preparations WHERE company_id=? AND id=?',(co,i))
        if type(d.get('revision')) is not int or d['revision']!=x['revision']:raise HTTPException(409,'El borrador ha cambiado; vuelve a abrirlo')
        reason=value(d,'reason',300);snap=json.loads(x['snapshot'])
        if snap.get('status')!='borrador_no_fiscal' or snap.get('number') is not None:raise HTTPException(409,'Solo se editan borradores no fiscales')
        if snap.get('correction'):raise HTTPException(409,'La simulación de reversión conserva el original y no se edita')
        old_payable=snap['totals'].get('payable',snap['totals']['total'])
        calc=calculate(d,snap['issuer']['region']);snap.update(calc)
        if old_payable!=calc['totals']['payable'] and snap.get('payment_plan',{}).get('installments'):
            snap['payment_plan']={'status':'requiere_revision','installments':[],'note':'El líquido ha cambiado. Configura de nuevo los vencimientos.'}
        snap['warnings']=[w for w in snap['warnings'] if not w.startswith(('Revisar el motivo','Retención:','Fiscal:'))]
        snap['warnings'].extend(fiscal_warnings(snap['lines']))
        if calc['totals']['withholding_rate']:snap['warnings'].append('Retención: tipo y líneas sujetos a validación fiscal manual')
        c.execute('INSERT INTO invoice_draft_revisions(preparation_id,revision,snapshot,changed_by,reason) VALUES(?,?,?,?,?)',(i,x['revision'],x['snapshot'],u['id'],reason))
        c.execute('UPDATE invoice_preparations SET snapshot=?,revision=revision+1 WHERE company_id=? AND id=?',(json.dumps(snap,ensure_ascii=False),co,i))
        audit(c,u,co,'billing.revise',f'{i}:{x["revision"]+1}')
        return {'id':i,'revision':x['revision']+1}

def history(co:int,i:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'facturacion')
        one(c,'SELECT id FROM invoice_preparations WHERE company_id=? AND id=?',(co,i))
        return rows(c,'SELECT revision,reason,created,changed_by FROM invoice_draft_revisions WHERE preparation_id=? ORDER BY revision DESC',(i,))

def revision_detail(co:int,i:int,v:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'facturacion')
        one(c,'SELECT id FROM invoice_preparations WHERE company_id=? AND id=?',(co,i))
        x=one(c,'SELECT * FROM invoice_draft_revisions WHERE preparation_id=? AND revision=?',(i,v))
        return {'id':i,'revision':v,**json.loads(x['snapshot'])}
