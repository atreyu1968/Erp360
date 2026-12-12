"""Read-only extended billing integrity checks. Never grants production readiness."""
import json,re
from datetime import date,datetime,timezone
from decimal import Decimal,ROUND_HALF_UP
from fastapi import HTTPException
from lxml import etree
from fiscal import group
from payment_plan import METHODS
from accounting_bridge import digest,verify_saved,proposal
from b2b_lab import EVENTS,transition
from fiscal_issuance_lab import canonical
from facturae_inbox import parse

def integer(x):
    if type(x) is not int or abs(x)>10**16:raise ValueError('Importe inválido')
    return x

def rounded(x):return int(x.quantize(Decimal('1'),rounding=ROUND_HALF_UP))

def iso(s):
    d=date.fromisoformat(s)
    if d.isoformat()!=s:raise ValueError('Fecha inválida')
    return d

def validate_snapshot(s):
    """Recompute monetary and schedule invariants; no tax-rate determination."""
    if s['status']!='borrador_no_fiscal' or s['number'] is not None:raise ValueError('Estado')
    if s['issuer']['region'] not in ('IVA','IGIC'):raise ValueError('Régimen')
    doc_date=iso(s['document_date']);ls=s['lines'];t=s['totals']
    if not isinstance(ls,list) or not 1<=len(ls)<=100:raise ValueError('Líneas')
    sign=-1 if s.get('correction') else 1
    base=tax=extra=gross=wb=0
    for l in ls:
        q=integer(l['quantity']);price=integer(l['price']);rate=integer(l['tax'])
        discount=integer(l.get('discount',0));sr=integer(l.get('surcharge_rate',0))
        if q*sign<=0 or price<0 or any(not 0<=n<=10000 for n in (rate,discount,sr)):raise ValueError('Magnitudes')
        if type(l.get('withholding',False)) is not bool:raise ValueError('Retención')
        g=rounded(Decimal(q)*price/1000);b=rounded(Decimal(q)*price*(10000-discount)/10000000)
        v=rounded(Decimal(b)*rate/10000);e=rounded(Decimal(b)*sr/10000)
        if (integer(l['base']),integer(l['tax_amount']),integer(l.get('surcharge_amount',0)),integer(l.get('gross',g)),integer(l.get('discount_amount',g-b)))!=(b,v,e,g,g-b):raise ValueError('Cálculo de línea')
        mode=l.get('treatment','sujeta' if rate else 'pendiente')
        if mode not in ('sujeta','exenta','no_sujeta','inversion','pendiente'):raise ValueError('Tratamiento')
        if mode!='sujeta' and (rate or sr):raise ValueError('Repercusión incompatible')
        if sr and (s['issuer']['region']!='IVA' or not rate):raise ValueError('Recargo incompatible')
        base+=b;tax+=v;extra+=e;gross+=g
        if l.get('withholding'):wb+=b
    wr=integer(t.get('withholding_rate',0));w=rounded(Decimal(wb)*wr/10000)
    if not 0<=wr<=10000:raise ValueError('Tipo retención')
    expected={'base':base,'tax':tax,'surcharge':extra,'total':base+tax+extra,'gross':gross,'discount':gross-base,'withholding_base':wb,'withholding':w,'payable':base+tax+extra-w}
    for k,v in expected.items():
        if k in ('base','tax','total') or k in t:
            if integer(t[k])!=v:raise ValueError('Total '+k)
        elif k in ('surcharge','withholding') and v:raise ValueError('Total ausente')
    if s['taxes']!=group(ls):raise ValueError('Agrupación fiscal')
    plan=s.get('payment_plan')
    if plan is not None:
        due=plan['installments']
        if not isinstance(due,list) or len(due)>24 or plan['status'] not in ('previsto','sin_plan','requiere_revision'):raise ValueError('Plan inválido')
        if bool(due)!=(plan['status']=='previsto') or (due and sign<0):raise ValueError('Estado de plan')
        last=doc_date;total=0
        for e in due:
            when=iso(e['date']);amount=integer(e['amount'])
            if when<last or amount<=0 or e['method'] not in METHODS:raise ValueError('Vencimiento')
            last=when;total+=amount
        if due and total!=expected['payable']:raise ValueError('Suma de vencimientos')

def check_extended(c,co):
    counts={k:0 for k in ('calculo_borradores','calculo_revisiones','origenes_snapshot','serie_snapshot','propuestas_contables','eventos_b2b','facturae_recibidas','dir3_empresa')}
    drafts={}
    for x in c.execute('SELECT * FROM invoice_preparations WHERE company_id=?',(co,)):
        drafts[x['id']]=x
        try:
            s=json.loads(x['snapshot']);validate_snapshot(s)
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):counts['calculo_borradores']+=1
        try:
            s=json.loads(x['snapshot'])
            ids=[r[0] for r in c.execute('SELECT source_id FROM invoice_source_links WHERE preparation_id=? ORDER BY source_id',(x['id'],))]
            given=s.get('source_ids',[s['source_id']])
            if not isinstance(given,list) or any(type(i) is not int for i in given) or sorted(given)!=ids or s['source_id']!=x['source_id']:raise ValueError()
        except (ValueError,TypeError,KeyError,AttributeError):counts['origenes_snapshot']+=1
        try:
            s=json.loads(x['snapshot']);series=c.execute('SELECT code,kind,year FROM invoice_series WHERE id=? AND company_id=?',(x['series_id'],co)).fetchone()
            if series is None or s['series']!=dict(series) or iso(s['document_date']).year!=series['year']:raise ValueError()
        except (ValueError,TypeError,KeyError,AttributeError):counts['serie_snapshot']+=1
        for h in c.execute('SELECT snapshot FROM invoice_draft_revisions WHERE preparation_id=?',(x['id'],)):
            try:validate_snapshot(json.loads(h['snapshot']))
            except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):counts['calculo_revisiones']+=1
    for row in c.execute('SELECT * FROM accounting_proposals WHERE company_id=?',(co,)):
        try:
            p=verify_saved(row);x=dict(drafts[row['preparation_id']])
            if row['revision']!=x['revision']:
                h=c.execute('SELECT snapshot FROM invoice_draft_revisions WHERE preparation_id=? AND revision=?',(x['id'],row['revision'])).fetchone()
                if h is None:raise ValueError()
                x.update(snapshot=h['snapshot'],revision=row['revision'])
            s=json.loads(x['snapshot']);validate_snapshot(s)
            if digest(x['snapshot'])!=row['snapshot_hash'] or canonical(proposal(c,co,x,s,p['accounts']))!=row['proposal']:raise ValueError()
            if row['request_data']!=canonical({'preparation_id':x['id'],'revision':x['revision'],'accounts':p['accounts']}):raise ValueError()
        except (HTTPException,ValueError,TypeError,KeyError,AttributeError,ArithmeticError):counts['propuestas_contables']+=1
    states={}
    for e in c.execute('SELECT * FROM b2b_lab_events WHERE company_id=? ORDER BY issue_id,revision',(co,)):
        try:
            i=e['issue_id'];x=c.execute("SELECT * FROM fiscal_lab_issues WHERE id=? AND company_id=? AND kind='alta'",(i,co)).fetchone()
            if x is None:raise ValueError()
            p=json.loads(x['payload']);total=integer(p['base_cents'])+integer(p['tax_cents'])
            commercial,paid,last,rev=states.get(i,('pendiente',0,datetime.strptime(x['issued'],'%d-%m-%Y').date(),0))
            effective=iso(e['effective_date']);created=datetime.fromisoformat(e['created'])
            if created.tzinfo is None or effective<last or effective>created.astimezone(timezone.utc).date() or e['revision']!=rev+1 or e['kind'] not in EVENTS:raise ValueError()
            reason=e['reason'];amount=integer(e['amount_cents'])
            if (e['kind']=='rechazada')!=bool(reason.strip()) or len(reason)>300 or amount<0:raise ValueError()
            request=canonical({'issue_id':i,'revision':rev,'kind':e['kind'],'effective_date':e['effective_date'],'amount_cents':amount,'reason':reason})
            if request!=e['request_data'] or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',e['request_key']):raise ValueError()
            commercial,paid=transition(commercial,paid,total,e['kind'],amount)
            states[i]=(commercial,paid,effective,rev+1)
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):counts['eventos_b2b']+=1
    for row in c.execute('SELECT * FROM facturae_inbox WHERE company_id=?',(co,)):
        try:
            p=parse(row['xml']);s=json.loads(row['summary'])
            if any(row[k]!=p[k] for k in ('seller_nif','buyer_nif','series','number','issued','sha256')) or any(s.get(k)!=v for k,v in p.items()) or s.get('posting') is not False or s.get('state')!='pendiente_revision':raise ValueError()
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,etree.LxmlError):counts['facturae_recibidas']+=1
    counts['dir3_empresa']=c.execute("SELECT COUNT(*) FROM face_routes r LEFT JOIN contacts t ON t.id=r.contact_id WHERE r.company_id=? AND (t.id IS NULL OR t.company_id<>r.company_id OR t.kind<>'cliente')",(co,)).fetchone()[0]
    return counts

def register_billing_audit(g):
    previous=g['migrate']
    def migrate(c):
        previous(c)
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS invoice_revision_no_{action.lower()} BEFORE {action} ON invoice_draft_revisions
                BEGIN SELECT RAISE(ABORT,'Revisión histórica inmutable'); END""")
        c.execute('PRAGMA user_version=35')
    g['migrate']=migrate
