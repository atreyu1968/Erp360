"""AEAT pre-production TLS diagnostic; deliberately no HTTP or SOAP transmission."""
import argparse,json,os,secrets,socket,ssl,tempfile
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidTag
from fastapi import Request
from certificate_vault import master,open_bundle,now

HOSTS={'normal':'prewww1.aeat.es','sello':'prewww10.aeat.es'}
PATH='/wlpl/TIKE-CONT/ws/SistemaFacturacion/VerifactuSOAP'

def register_connection(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','role')})
    app.add_api_route('/api/c/{co}/billing/verifactu-connection',diagnostic,methods=['GET'])

def local_bundle(c,co):
    row=c.execute('SELECT * FROM company_certificates WHERE company_id=?',(co,)).fetchone()
    if row is None:raise ValueError('No hay certificado')
    private,cert,chain=open_bundle(co,row,master())
    if not cert.not_valid_before_utc<=now()<cert.not_valid_after_utc:raise ValueError('Certificado no vigente')
    return private,cert,chain

def local_report(c,co):
    result={'environment':'PREPRODUCTION_ONLY','endpoints':{k:'https://'+v+PATH for k,v in HOSTS.items()},'local_certificate':'not_ready','network_test':False,'soap_transmission':False,'production_enabled':False}
    try:
        local_bundle(c,co);result['local_certificate']='ready'
    except (ValueError,OSError,InvalidTag):
        result['local_certificate']='not_ready'
    return result

def diagnostic(co:int,r:Request):
    with db() as c:
        u=auth(c,r);role(c,u,co,{'admin'});permit(c,u,co,'facturacion');permit(c,u,co,'empresa')
        return local_report(c,co)

def make_context(bundle,folder):
    private,cert,chain=bundle
    # OpenSSL requires file paths for load_cert_chain. Temporary private material is
    # encrypted with a random password, kept only in the process, and removed immediately.
    password=secrets.token_urlsafe(48)
    ctx=ssl.create_default_context(ssl.Purpose.SERVER_AUTH)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.check_hostname=True
    ctx.verify_mode=ssl.CERT_REQUIRED
    with tempfile.TemporaryDirectory(prefix='erp360-tls-',dir=folder) as tmp:
        key=Path(tmp)/'client.key';crt=Path(tmp)/'client.crt'
        data=private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(password.encode('ascii')))
        for path,content in [(key,data),(crt,cert.public_bytes(serialization.Encoding.PEM)+b''.join(x.public_bytes(serialization.Encoding.PEM) for x in chain or []))]:
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'wb') as stream:stream.write(content)
        ctx.load_cert_chain(str(crt),str(key),password=password)
    return ctx

def probe(bundle,kind,folder):
    if kind not in HOSTS:raise ValueError('Destino no autorizado')
    host=HOSTS[kind]
    ctx=make_context(bundle,folder)
    with socket.create_connection((host,443),timeout=10) as raw:
        with ctx.wrap_socket(raw,server_hostname=host) as channel:
            # No HTTP request, no SOAP message, no invoice payload.
            return {'environment':'PREPRODUCTION_ONLY','host':host,'tls':channel.version(),'cipher':channel.cipher()[0],'server_certificate_verified':True,'client_identity_accepted':None,'soap_transmission':False,'production_enabled':False}

def cli():
    p=argparse.ArgumentParser(description='ERP360: diagnóstico TLS AEAT de preproducción sin remisión')
    p.add_argument('--company',type=int,required=True)
    p.add_argument('--type',choices=tuple(HOSTS),required=True)
    p.add_argument('--confirm-preprod',action='store_true',help='Autoriza la conexión TLS y la posible presentación del certificado público al servidor de pruebas')
    a=p.parse_args()
    if not a.confirm_preprod:raise ValueError('Se requiere confirmación explícita de preproducción')
    database=os.environ.get('ERP_DB','');keyfile=os.environ.get('ERP_CERT_KEY_FILE','')
    if not database or not Path(database).is_absolute() or not Path(database).is_file():raise ValueError('Configura ERP_DB con la ruta absoluta de la base instalada')
    if not keyfile or not Path(keyfile).is_absolute():raise ValueError('Configura ERP_CERT_KEY_FILE con ruta absoluta')
    import app as erp
    import verifactu_connection as transport
    with erp.db() as c:bundle=transport.local_bundle(c,a.company)
    result=transport.probe(bundle,a.type,Path(keyfile).parent)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    try:cli()
    except (ValueError,OSError,InvalidTag) as e:raise SystemExit('Diagnóstico no completado: '+str(e))
