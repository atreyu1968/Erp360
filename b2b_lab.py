"""Local synthetic B2B lifecycle. No official messages, payment execution or posting."""
import json
from datetime import date,datetime,timezone
from fastapi import Request,HTTPException
from fiscal_issuance_lab import access,check,key_of,canonical,now
from fiscal_lab_pdf import archive_check

EVENTS=('aceptada','rechazada','pago_parcial','pago_completo')
ENV='SYNTHETIC_ONLY'

def register_b2b(g):
    globals().update({k:g[k] for k in ('app','db','one','rows','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS b2b_lab_events(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          issue_id INTEGER NOT NULL REFERENCES fiscal_lab_issues(id),
          revision INTEGER NOT NULL CHECK(revision>0),request_key TEXT NOT NULL,request_data TEXT NOT NULL,
          kind TEXT NOT NULL CHECK(kind IN ('aceptada','rechazada','pago_parcial','pago_completo')),
          effective_date TEXT NOT NULL,amount_cents INTEGER NOT NULL CHECK(amount_cents>=0),
          reason TEXT NOT NULL,created TEXT NOT NULL,user_id INTEGER NOT NULL REFERENCES users(id),
          UNIQUE(company_id,request_key),UNIQUE(company_id,issue_id,revision))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS b2b_lab_tenant BEFORE INSERT ON b2b_lab_events
          WHEN NOT EXISTS(SELECT 1 FROM fiscal_lab_issues x WHERE x.id=NEW.issue_id AND x.company_id=NEW.company_id AND x.kind='alta')
          BEGIN SELECT RAISE(ABORT,'Alta de otra empresa o no válida'); END""")
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS b2b_lab_no_{action.lower()} BEFORE {action} ON b2b_lab_events
            BEGIN SELECT RAISE(ABORT,'Evento B2B de ensayo inmutable'); END""")
        c.execute('PRAGMA user_version=33')
    g['migrate']=migrate
    path='/api/c/{co}/billing/issuance-lab/{i}/b2b'
    app.add_api_route(path,report,methods=['GET'])
    app.add_api_route(path,record,methods=['POST'])

def transition(commercial,paid,total,kind,amount):
    if kind=='aceptada':
        if commercial!='pendiente' or amount!=0:raise ValueError('Transición comercial no permitida')
        return 'aceptada',paid
    if kind=='rechazada':
        if commercial!='pendiente' or paid or amount!=0:raise ValueError('No se puede rechazar tras decisión o pago')
        return 'rechazada',paid
    if commercial=='rechazada' or paid>=total:raise ValueError('Factura rechazada o saldo agotado')
    if kind=='pago_parcial' and 0<amount<total-paid:return commercial,paid+amount
    if kind=='pago_completo' and amount==total-paid:return commercial,total
    raise ValueError('Importe incompatible con el saldo pendiente')

def state(c,co,i):
    x=one(c,"SELECT * FROM fiscal_lab_issues WHERE company_id=? AND id=? AND kind='alta'",(co,i))
    if not check(c,co)['ok'] or archive_check(c,co):raise HTTPException(409,'Expediente de ensayo inconsistente')
    p=json.loads(x['payload'])
    total=p['base_cents']+p['tax_cents']
    issued=datetime.strptime(x['issued'],'%d-%m-%Y').date().isoformat()
    cancelled=bool(c.execute('SELECT 1 FROM fiscal_lab_issues WHERE company_id=? AND original_id=?',(co,i)).fetchone())
    events=rows(c,"SELECT id,revision,kind,effective_date,amount_cents,reason,created,user_id FROM b2b_lab_events WHERE company_id=? AND issue_id=? ORDER BY revision",(co,i))
    commercial='pendiente';paid=0;last=issued
    for rev,event in enumerate(events,1):
        try:
            if event['revision']!=rev or date.fromisoformat(event['effective_date']).isoformat()!=event['effective_date'] or event['effective_date']<last or event['kind'] not in EVENTS:raise ValueError()
            commercial,paid=transition(commercial,paid,total,event['kind'],event['amount_cents'])
            last=event['effective_date']
        except (ValueError,TypeError):raise HTTPException(409,'Historial B2B inconsistente')
    allowed=[]
    if not cancelled:
        if commercial=='pendiente':
            allowed.append('aceptada')
            if not paid:allowed.append('rechazada')
        if commercial!='rechazada' and paid<total:
            if total-paid>1:allowed.append('pago_parcial')
            allowed.append('pago_completo')
    return {'environment':ENV,'issue_id':i,'number':x['number'],'region':p['region'],'currency':'EUR',
            'issued':issued,'last_effective_date':last,'revision':len(events),'commercial_status':commercial,
            'payment_status':'pagada' if paid==total else 'parcial' if paid else 'pendiente',
            'total_cents':total,'paid_cents':paid,'outstanding_cents':total-paid,
            'cancelled':cancelled,'allowed_events':allowed,'events':events,
            'official_validation':False,'transmission':False,'accounting_posted':False}

def report(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return state(c,co,i)

def record(co:int,i:int,r:Request,d:dict):
    key=key_of(d);kind=d.get('kind');rev=d.get('revision');effective=d.get('effective_date')
    reason=d.get('reason','');amount=d.get('amount_cents',0)
    if kind not in EVENTS or type(rev) is not int or rev<0 or type(amount) is not int or amount<0 or amount>121000000:
        raise HTTPException(422,'Evento, revisión o importe inválido')
    if not isinstance(reason,str) or len(reason)>300:raise HTTPException(422,'Motivo inválido')
    reason=reason.strip()
    if (kind=='rechazada' and not reason) or (kind!='rechazada' and reason):raise HTTPException(422,'Indica motivo solo para el rechazo')
    if not isinstance(effective,str):raise HTTPException(422,'Fecha inválida')
    try:
        if date.fromisoformat(effective).isoformat()!=effective or effective>datetime.now(timezone.utc).date().isoformat():raise ValueError()
    except ValueError:raise HTTPException(422,'Fecha efectiva inválida o futura')
    request=canonical({'issue_id':i,'revision':rev,'kind':kind,'effective_date':effective,'amount_cents':amount,'reason':reason})
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        s=state(c,co,i)
        old=c.execute('SELECT id,request_data FROM b2b_lab_events WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:
            if old['request_data']!=request:raise HTTPException(409,'Identificador reutilizado con otros datos')
            return {'id':old['id'],'replayed':True,'state':s}
        if s['cancelled'] or rev!=s['revision']:raise HTTPException(409,'Alta anulada o revisión desactualizada')
        if effective<s['last_effective_date']:raise HTTPException(422,'Fecha anterior al alta o último evento')
        if kind not in s['allowed_events']:raise HTTPException(409,'Transición no permitida')
        try:transition(s['commercial_status'],s['paid_cents'],s['total_cents'],kind,amount)
        except ValueError as ex:raise HTTPException(422,str(ex))
        eid=c.execute("""INSERT INTO b2b_lab_events(company_id,issue_id,revision,request_key,request_data,kind,effective_date,amount_cents,reason,created,user_id)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(co,i,rev+1,key,request,kind,effective,amount,reason,now().isoformat(),u['id'])).lastrowid
        audit(c,u,co,'b2b.lab.'+kind,eid)
        return {'id':eid,'replayed':False,'state':state(c,co,i)}
