"""Expected payment schedules on non-fiscal drafts. No actual receivables or payments."""
import json
from datetime import date
from fastapi import Request,HTTPException

METHODS=('transferencia','efectivo','tarjeta','domiciliacion','cheque','otro')

def register_payment_plan(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','audit','value','scaled')})
    app.add_api_route('/api/c/{co}/billing/preparations/{i}/payment-plan',update_plan,methods=['PUT'])

def update_plan(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True)
        x=one(c,'SELECT * FROM invoice_preparations WHERE company_id=? AND id=?',(co,i))
        if type(d.get('revision')) is not int or d['revision']!=x['revision']:raise HTTPException(409,'El borrador ha cambiado; vuelve a abrirlo')
        snap=json.loads(x['snapshot'])
        if snap.get('status')!='borrador_no_fiscal' or snap.get('number') is not None:raise HTTPException(409,'Solo se editan borradores no fiscales')
        if snap.get('correction'):raise HTTPException(409,'La simulación de reversión no tiene vencimientos de cobro')
        reason=value(d,'reason',300);note=value(d,'note',500,False)
        entries=d.get('installments')
        if not isinstance(entries,list) or len(entries)>24:raise HTTPException(422,'Introduce hasta 24 vencimientos')
        due=[]
        for entry in entries:
            if not isinstance(entry,dict):raise HTTPException(422,'Vencimiento inválido')
            raw=entry.get('date')
            try:
                dt=date.fromisoformat(raw)
                if dt.isoformat()!=raw or dt<date.fromisoformat(snap['document_date']):raise ValueError()
            except (TypeError,ValueError):raise HTTPException(422,'Fecha inválida o anterior al documento')
            amount=scaled(entry.get('amount'),100,10**16)
            method=entry.get('method')
            if not amount or method not in METHODS:raise HTTPException(422,'Importe positivo y forma de pago obligatorios')
            due.append(dict(date=raw,amount=amount,method=method))
        payable=snap['totals'].get('payable',snap['totals']['total'])
        if due and sum(e['amount'] for e in due)!=payable:raise HTTPException(422,'Los vencimientos deben sumar el líquido del borrador')
        due.sort(key=lambda e:e['date'])
        snap['payment_plan']={'status':'previsto' if due else 'sin_plan','installments':due,'note':note}
        c.execute('INSERT INTO invoice_draft_revisions(preparation_id,revision,snapshot,changed_by,reason) VALUES(?,?,?,?,?)',(i,x['revision'],x['snapshot'],u['id'],reason))
        c.execute('UPDATE invoice_preparations SET snapshot=?,revision=revision+1 WHERE company_id=? AND id=?',(json.dumps(snap,ensure_ascii=False),co,i))
        audit(c,u,co,'billing.payment_plan',f'{i}:{x["revision"]+1}')
        return {'id':i,'revision':x['revision']+1,'payment_plan':snap['payment_plan']}
