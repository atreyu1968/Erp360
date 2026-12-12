"""Isolated synthetic issuance engine. Never issues fiscal invoices or sends data."""
import json,re,hashlib
from datetime import datetime,timezone
from fastapi import Request,HTTPException,Response
from verifactu_test import fingerprint
from verifactu_xml import ISSUER,LR,SI,node,fields,system
from lxml import etree as E

def register_issuance(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','role','one','rows','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS fiscal_lab_issues(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          request_key TEXT NOT NULL,request_data TEXT NOT NULL,seq INTEGER NOT NULL,
          kind TEXT NOT NULL CHECK(kind IN ('alta','anulacion')),series TEXT NOT NULL,
          ordinal INTEGER NOT NULL,number TEXT NOT NULL,issued TEXT NOT NULL,created TEXT NOT NULL,
          previous_hash TEXT NOT NULL,hash TEXT NOT NULL,original_id INTEGER REFERENCES fiscal_lab_issues(id),
          payload TEXT NOT NULL,payload_hash TEXT NOT NULL,xml BLOB NOT NULL,xml_hash TEXT NOT NULL,
          created_by INTEGER NOT NULL REFERENCES users(id),UNIQUE(company_id,seq),UNIQUE(company_id,request_key),
          UNIQUE(original_id))""")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS fiscal_lab_number ON fiscal_lab_issues(company_id,series,ordinal) WHERE kind='alta'")
        for action in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS fiscal_lab_no_{action.lower()} BEFORE {action} ON fiscal_lab_issues
            BEGIN SELECT RAISE(ABORT,'Registro de ensayo inmutable'); END""")
        c.execute('PRAGMA user_version=29')
    g['migrate']=migrate
    for method,path,fn in [('GET','billing/issuance-lab',listing),('GET','billing/issuance-lab/verify',verify),('POST','billing/issuance-lab',issue),('GET','billing/issuance-lab/{i}',detail),('POST','billing/issuance-lab/{i}/cancel',cancel),('GET','billing/issuance-lab/{i}/xml',download)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def canonical(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
def digest(b):return hashlib.sha256(b).hexdigest().upper()
def money(n):return f'{n//100}.{n%100:02d}'
def now():return datetime.now(timezone.utc).replace(microsecond=0)
def access(c,r,co,write=False):
    u=auth(c,r);role(c,u,co,{'admin'});permit(c,u,co,'facturacion',write);return u

def hash_fields(p):
    ident=p['identity'];common={'IDEmisorFactura':ISSUER,'NumSerieFactura':ident['number'],'FechaExpedicionFactura':ident['issued']}
    if p['kind']=='alta':
        common.update(TipoFactura='F1',CuotaTotal=money(p['tax_cents']),ImporteTotal=money(p['base_cents']+p['tax_cents']))
    else:common={k+'Anulada':v for k,v in common.items()}
    return {**common,'Huella':p['previous']['hash'] if p['previous'] else '', 'FechaHoraHusoGenRegistro':p['created']}

def xml_bytes(p,h):
    root=E.Element('{'+LR+'}RegFactuSistemaFacturacion',nsmap={'sum':LR,'sum1':SI})
    root.addprevious(E.Comment(' ERP360 ENSAYO SINTETICO - NO REMITIR - NO ES FACTURA '))
    header=node(root,'Cabecera',ns=LR)
    fields(node(header,'ObligadoEmision'),[('NombreRazon','EMISOR FICTICIO - NO REMITIR'),('NIF',ISSUER)])
    parent=node(root,'RegistroFactura',ns=LR)
    r=node(parent,'RegistroAlta' if p['kind']=='alta' else 'RegistroAnulacion')
    node(r,'IDVersion','1.0');data=hash_fields(p)
    ident=node(r,'IDFactura')
    fields(ident,[(k,v) for k,v in data.items() if k.startswith(('IDEmisorFactura','NumSerieFactura','FechaExpedicionFactura'))])
    if p['kind']=='alta':
        fields(r,[('NombreRazonEmisor','EMISOR FICTICIO - NO REMITIR'),('TipoFactura','F1'),('DescripcionOperacion','Servicio ficticio de ensayo')])
        fields(node(node(r,'Destinatarios'),'IDDestinatario'),[('NombreRazon','CLIENTE FICTICIO'),('NIF','00000000Y')])
        d=node(node(r,'Desglose'),'DetalleDesglose')
        fields(d,[('Impuesto','03' if p['region']=='IGIC' else '01'),('ClaveRegimen','01'),('CalificacionOperacion','S1'),('TipoImpositivo',str(p['rate'])),('BaseImponibleOimporteNoSujeto',money(p['base_cents'])),('CuotaRepercutida',money(p['tax_cents']))])
        fields(r,[('CuotaTotal',data['CuotaTotal']),('ImporteTotal',data['ImporteTotal'])])
    chain=node(r,'Encadenamiento')
    if p['previous']:
        prev=p['previous'];fields(node(chain,'RegistroAnterior'),[('IDEmisorFactura',ISSUER),('NumSerieFactura',prev['number']),('FechaExpedicionFactura',prev['issued']),('Huella',prev['hash'])])
    else:node(chain,'PrimerRegistro','S')
    system(r);node(r,'FechaHoraHusoGenRegistro',p['created']);node(r,'TipoHuella','01');node(r,'Huella',h)
    return E.tostring(root.getroottree(),encoding='UTF-8',xml_declaration=True,pretty_print=True)

def check(c,co):
    prev=None;seq=0;counts={};issues=[];originals={};cancelled=set();last=''
    for x in c.execute('SELECT * FROM fiscal_lab_issues WHERE company_id=? ORDER BY seq',(co,)):
        seq+=1
        try:
            p=json.loads(x['payload'])
            valid=p['environment']=='SYNTHETIC_ISSUANCE_ONLY' and p['kind']==x['kind'] and p['identity']=={'number':x['number'],'issued':x['issued']} and p['created']==x['created'] and p['previous']==prev
            valid=valid and x['seq']==seq and x['created']>=last and x['previous_hash']==(prev['hash'] if prev else '')
            valid=valid and canonical(p)==x['payload'] and digest(x['payload'].encode('utf-8'))==x['payload_hash'] and fingerprint(x['kind'],hash_fields(p))==x['hash'] and digest(x['xml'])==x['xml_hash'] and xml_bytes(p,x['hash'])==x['xml']
            if x['kind']=='alta':
                s=x['series'];counts[s]=counts.get(s,0)+1
                valid=valid and x['ordinal']==counts[s] and x['number']==f"{s}-{x['ordinal']:06d}" and x['original_id'] is None and p['region'] in ('IVA','IGIC') and p['rate']==(7 if p['region']=='IGIC' else 21) and type(p['base_cents']) is int and 1<=p['base_cents']<=100000000 and p['tax_cents']==(p['base_cents']*p['rate']+50)//100
                originals[x['id']]=(x['number'],x['issued'],x['series'],x['ordinal'])
            else:
                orig=x['original_id'];valid=valid and orig in originals and orig not in cancelled and originals.get(orig)==(x['number'],x['issued'],x['series'],x['ordinal']) and p['original_id']==orig
                cancelled.add(orig)
            if not valid:issues.append({'seq':seq,'problem':'Registro, secuencia o huella inconsistente'})
        except (ValueError,TypeError,KeyError,AttributeError):issues.append({'seq':seq,'problem':'Registro inválido'})
        prev={'number':x['number'],'issued':x['issued'],'hash':x['hash']};last=x['created']
    return {'ok':not issues,'count':seq,'head':prev['hash'] if prev else '', 'issues':issues,'transmission':False}

def key_of(d):
    k=d.get('request_key')
    if not isinstance(k,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',k):raise HTTPException(422,'Identificador de petición inválido')
    return k

def append(c,co,u,key,request,original=None):
    old=c.execute('SELECT id,request_data FROM fiscal_lab_issues WHERE company_id=? AND request_key=?',(co,key)).fetchone()
    if old:
        if old['request_data']!=canonical(request):raise HTTPException(409,'Identificador reutilizado con otros datos')
        return {'id':old['id'],'replayed':True}
    from fiscal_lab_pdf import archive_check
    if not check(c,co)['ok'] or archive_check(c,co):raise HTTPException(409,'Cadena o archivo de ensayo inconsistente')
    prev=c.execute('SELECT * FROM fiscal_lab_issues WHERE company_id=? ORDER BY seq DESC LIMIT 1',(co,)).fetchone()
    t=now();created=t.isoformat()
    if prev and created<prev['created']:raise HTTPException(409,'Reloj del servidor atrasado')
    seq=prev['seq']+1 if prev else 1
    if original is None:
        kind='alta';region=request['region'];series=f'LAB-{region}-{t.year}'
        ordinal=c.execute("SELECT COALESCE(MAX(ordinal),0)+1 FROM fiscal_lab_issues WHERE company_id=? AND series=? AND kind='alta'",(co,series)).fetchone()[0]
        number=f'{series}-{ordinal:06d}';issued=t.strftime('%d-%m-%Y');oid=None
        rate=7 if region=='IGIC' else 21;base=request['base_cents'];extra={'region':region,'rate':rate,'base_cents':base,'tax_cents':(base*rate+50)//100}
    else:
        kind='anulacion';series=original['series'];ordinal=original['ordinal'];number=original['number'];issued=original['issued'];oid=original['id']
        if c.execute('SELECT 1 FROM fiscal_lab_issues WHERE company_id=? AND original_id=?',(co,oid)).fetchone():raise HTTPException(409,'Alta ya anulada en laboratorio')
        extra={'original_id':oid,'reason':request['reason']}
    p=dict(environment='SYNTHETIC_ISSUANCE_ONLY',kind=kind,identity={'number':number,'issued':issued},created=created,previous={'number':prev['number'],'issued':prev['issued'],'hash':prev['hash']} if prev else None,**extra)
    h=fingerprint(kind,hash_fields(p));payload=canonical(p);xml=xml_bytes(p,h)
    i=c.execute("""INSERT INTO fiscal_lab_issues(company_id,request_key,request_data,seq,kind,series,ordinal,number,issued,created,previous_hash,hash,original_id,payload,payload_hash,xml,xml_hash,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",(co,key,canonical(request),seq,kind,series,ordinal,number,issued,created,p['previous']['hash'] if p['previous'] else '',h,oid,payload,digest(payload.encode('utf-8')),xml,digest(xml),u['id'])).lastrowid
    from fiscal_lab_pdf import store_archive
    store_archive(c,one(c,'SELECT * FROM fiscal_lab_issues WHERE id=?',(i,)))
    audit(c,u,co,'fiscal.lab.'+kind,i);return {'id':i,'replayed':False}

def issue(co:int,r:Request,d:dict):
    k=key_of(d);region=d.get('region');base=d.get('base_cents')
    if region not in ('IVA','IGIC') or type(base) is not int or not 1<=base<=100000000:raise HTTPException(422,'Región o importe ficticio inválido')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        return append(c,co,u,k,{'kind':'alta','region':region,'base_cents':base})

def cancel(co:int,i:int,r:Request,d:dict):
    k=key_of(d);reason=d.get('reason')
    if reason not in ('error_simulado','duplicidad_simulada','prueba_anulacion'):raise HTTPException(422,'Selecciona un motivo de ensayo')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        original=one(c,"SELECT * FROM fiscal_lab_issues WHERE company_id=? AND id=? AND kind='alta'",(co,i))
        return append(c,co,u,k,{'kind':'anulacion','original_id':i,'reason':reason.strip()},original)

def listing(co:int,r:Request):
    with db() as c:
        access(c,r,co)
        return {'transmission':False,'items':rows(c,"""SELECT x.id,x.seq,x.kind,x.number,x.created,x.hash,x.original_id,EXISTS(SELECT 1 FROM fiscal_lab_issues a WHERE a.company_id=x.company_id AND a.original_id=x.id) cancelled FROM fiscal_lab_issues x WHERE x.company_id=? ORDER BY x.seq DESC LIMIT 200""",(co,))}

def verify(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);return check(c,co)

def detail(co:int,i:int,r:Request):
    with db() as c:
        access(c,r,co);x=one(c,'SELECT * FROM fiscal_lab_issues WHERE company_id=? AND id=?',(co,i))
        return {'id':i,'seq':x['seq'],'hash':x['hash'],'xml_hash':x['xml_hash'],'payload':json.loads(x['payload']),'transmission':False}

def download(co:int,i:int,r:Request):
    with db() as c:
        access(c,r,co);x=one(c,'SELECT xml,xml_hash FROM fiscal_lab_issues WHERE company_id=? AND id=?',(co,i))
        if digest(x['xml'])!=x['xml_hash']:raise HTTPException(409,'XML inconsistente')
        return Response(x['xml'],media_type='application/xml',headers={'Content-Disposition':f'attachment; filename="ERP360-LAB-{i}-NO-REMITIR.xml"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
