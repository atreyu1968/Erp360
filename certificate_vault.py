"""Encrypted company certificate vault. Local provisioning only; no network or private-key export."""
import argparse,base64,getpass,json,os,secrets
from datetime import datetime,timezone
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.x509.oid import ExtendedKeyUsageOID
from cryptography.exceptions import InvalidTag
from fastapi import Request,HTTPException

def register_vault(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','audit','role')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS company_certificates(
          company_id INTEGER PRIMARY KEY REFERENCES companies(id),nonce BLOB NOT NULL,
          ciphertext BLOB NOT NULL,fingerprint TEXT NOT NULL,not_before TEXT NOT NULL,
          not_after TEXT NOT NULL,imported TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS certificate_events(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          action TEXT NOT NULL,fingerprint TEXT NOT NULL,created TEXT NOT NULL,actor TEXT NOT NULL)""")
        c.execute('PRAGMA user_version=27')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/billing/certificate',status,methods=['GET'])
    app.add_api_route('/api/c/{co}/billing/certificate',remove,methods=['DELETE'])

def now():return datetime.now(timezone.utc)
def stamp():return now().isoformat()
def master():
    path=os.environ.get('ERP_CERT_KEY_FILE')
    if not path:raise ValueError('ERP_CERT_KEY_FILE no configurado')
    p=Path(path)
    if os.name!='nt' and p.stat().st_mode & 0o077:raise ValueError('La clave maestra requiere permisos 0600')
    with p.open('rb') as f:key=f.read(33)
    if len(key)!=32:raise ValueError('Clave maestra inválida: se requieren 32 bytes')
    return key

def init_key(path):
    p=Path(path)
    if not p.is_absolute():raise ValueError('Usa ruta absoluta fuera del repositorio y de las copias de base de datos')
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(secrets.token_bytes(32))

def aad(co):return ('ERP360/CERTIFICATE/v1/'+str(co)).encode('ascii')

def seal(co,data,password,key):
    if len(data)>2_000_000:raise ValueError('Certificado demasiado grande')
    private,cert,chain=pkcs12.load_key_and_certificates(data,password)
    if private is None or cert is None:raise ValueError('El PKCS12 debe contener certificado y clave privada')
    if cert.not_valid_before_utc>now() or cert.not_valid_after_utc<=now():raise ValueError('Certificado no vigente')
    try:
        if ExtendedKeyUsageOID.CLIENT_AUTH not in cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value:raise ValueError('El certificado no permite autenticación de cliente')
    except x509.ExtensionNotFound:pass
    try:
        if not cert.extensions.get_extension_for_class(x509.KeyUsage).value.digital_signature:raise ValueError('El certificado no permite firma digital')
    except x509.ExtensionNotFound:pass
    normalized=pkcs12.serialize_key_and_certificates(b'ERP360',private,cert,chain,serialization.NoEncryption())
    nonce=secrets.token_bytes(12);encrypted=AESGCM(key).encrypt(nonce,normalized,aad(co))
    return dict(nonce=nonce,ciphertext=encrypted,fingerprint=cert.fingerprint(hashes.SHA256()).hex().upper(),not_before=cert.not_valid_before_utc.isoformat(),not_after=cert.not_valid_after_utc.isoformat(),imported=stamp())

def open_bundle(co,row,key):
    raw=AESGCM(key).decrypt(row['nonce'],row['ciphertext'],aad(co))
    private,cert,chain=pkcs12.load_key_and_certificates(raw,None)
    if private is None or cert is None or cert.fingerprint(hashes.SHA256()).hex().upper()!=row['fingerprint']:raise ValueError('Huella del certificado inconsistente')
    return private,cert,chain

def event(c,co,action,fingerprint,actor):
    c.execute('INSERT INTO certificate_events(company_id,action,fingerprint,created,actor) VALUES(?,?,?,?,?)',(co,action,fingerprint,stamp(),actor))

def provision(c,co,data,password,key,replace=False):
    c.execute('BEGIN IMMEDIATE')
    one(c,'SELECT id FROM companies WHERE id=?',(co,))
    previous=c.execute('SELECT fingerprint FROM company_certificates WHERE company_id=?',(co,)).fetchone()
    if previous and not replace:raise ValueError('Ya existe certificado; utiliza --replace para sustituirlo')
    x=seal(co,data,password,key)
    c.execute("""INSERT INTO company_certificates(company_id,nonce,ciphertext,fingerprint,not_before,not_after,imported) VALUES(?,?,?,?,?,?,?)
      ON CONFLICT(company_id) DO UPDATE SET nonce=excluded.nonce,ciphertext=excluded.ciphertext,fingerprint=excluded.fingerprint,not_before=excluded.not_before,not_after=excluded.not_after,imported=excluded.imported""",(co,x['nonce'],x['ciphertext'],x['fingerprint'],x['not_before'],x['not_after'],x['imported']))
    if previous:event(c,co,'replace_previous',previous['fingerprint'],'local_operator')
    event(c,co,'import',x['fingerprint'],'local_operator')
    return x['fingerprint']

def status(co:int,r:Request):
    with db() as c:
        u=auth(c,r);role(c,u,co,{'admin'});permit(c,u,co,'facturacion');permit(c,u,co,'empresa')
        x=c.execute('SELECT fingerprint,not_before,not_after,imported FROM company_certificates WHERE company_id=?',(co,)).fetchone()
        try:master();configured=True
        except (ValueError,OSError):configured=False
        if not x:return {'present':False,'master_configured':configured,'transmission':False}
        days=(datetime.fromisoformat(x['not_after'])-now()).total_seconds()/86400
        return {'present':True,'master_configured':configured,'transmission':False,**dict(x),'days_remaining':int(days),'valid_dates':datetime.fromisoformat(x['not_before'])<=now()<datetime.fromisoformat(x['not_after']),'renewal_warning':days<=30}

def remove(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);role(c,u,co,{'admin'});permit(c,u,co,'facturacion',True);permit(c,u,co,'empresa',True)
        x=one(c,'SELECT fingerprint FROM company_certificates WHERE company_id=?',(co,))
        c.execute('DELETE FROM company_certificates WHERE company_id=?',(co,))
        event(c,co,'remove',x['fingerprint'],'user:'+str(u['id']));audit(c,u,co,'certificate.remove',co)
        return {'ok':True}

def cli():
    p=argparse.ArgumentParser(description='ERP360: gestión local de certificados')
    sub=p.add_subparsers(dest='command',required=True)
    k=sub.add_parser('init-key');k.add_argument('--path',required=True)
    i=sub.add_parser('import');i.add_argument('--company',type=int,required=True);i.add_argument('--file',required=True);i.add_argument('--replace',action='store_true')
    v=sub.add_parser('verify');v.add_argument('--company',type=int,required=True)
    a=p.parse_args()
    if a.command=='init-key':
        init_key(a.path);print('Clave creada. Protege sus permisos y copia de recuperación.');return
    import app as erp
    # The same ERP_DB environment must point to the installed server database.
    if not os.environ.get('ERP_DB') or not Path(os.environ['ERP_DB']).is_file():raise ValueError('Define ERP_DB con la ruta absoluta de la base instalada')
    if not Path(os.environ['ERP_DB']).is_absolute():raise ValueError('ERP_DB debe ser una ruta absoluta')
    # When run as __main__, registration happens in the imported module instance.
    import certificate_vault as vault
    key=vault.master()
    with erp.db() as c:
        if a.command=='import':
            with open(a.file,'rb') as stream:data=stream.read(2_000_001)
            password=getpass.getpass('Contraseña del PKCS12: ').encode('utf-8')
            try:fp=vault.provision(c,a.company,data,password or None,key,a.replace)
            except ValueError:raise ValueError('Importación rechazada: comprueba contraseña, formato, vigencia o certificado existente')
            print('Importado. Huella SHA-256:',fp)
        else:
            row=erp.one(c,'SELECT * FROM company_certificates WHERE company_id=?',(a.company,))
            _,cert,_=vault.open_bundle(a.company,row,key)
            print('Descifrado correcto. Vigente por fechas:',cert.not_valid_before_utc<=now()<cert.not_valid_after_utc)
if __name__=='__main__':
    try:cli()
    except (ValueError,OSError,InvalidTag) as e:raise SystemExit('Operación no completada: '+str(e))
