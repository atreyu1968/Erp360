"""Opt-in confidential HR laboratory. Never use real employee data in alpha."""
import argparse,json,os,secrets,stat,sqlite3
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
from fastapi import Request,HTTPException

FIELDS={'document_type':20,'document_number':40,'social_security':30,'address':300,'iban':40}

def register_private(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_private_records(
          company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,
          revision INTEGER NOT NULL CHECK(revision>=1),nonce BLOB NOT NULL CHECK(length(nonce)=12),
          ciphertext BLOB NOT NULL CHECK(length(ciphertext)>=16),
          updated_by INTEGER NOT NULL REFERENCES users(id),updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,worker_id),
          FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_private_identity BEFORE UPDATE ON hr_private_records
          WHEN NEW.company_id<>OLD.company_id OR NEW.worker_id<>OLD.worker_id OR NEW.revision<>OLD.revision+1
          BEGIN SELECT RAISE(ABORT,'Identidad o revisión privada inválida'); END""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_private_key_check(
          id INTEGER PRIMARY KEY CHECK(id=1),nonce BLOB NOT NULL CHECK(length(nonce)=12),
          ciphertext BLOB NOT NULL CHECK(length(ciphertext)>=16))""")
        c.execute('PRAGMA user_version=61')
    g['migrate']=migrate
    for method,suffix,fn in [('GET','/status',status),('GET','',read),('PUT','',write)]:
        app.add_api_route('/api/c/{co}/hr/workers/{i}/private'+suffix,fn,methods=[method])

def key_path():
    p=Path(os.environ.get('ERP_HR_KEY_FILE',''))
    if not p.is_absolute():raise ValueError('Ruta de clave absoluta requerida')
    return p

def master():
    p=key_path()
    with p.open('rb') as f:
        mode=os.fstat(f.fileno()).st_mode
        if not stat.S_ISREG(mode) or (os.name!='nt' and mode & 0o077):raise ValueError('Permisos de clave inválidos')
        k=f.read(33)
    if len(k)!=32:raise ValueError('Clave inválida')
    return k

def lab_key():
    if os.getenv('ERP_HR_PRIVATE_LAB')!='1':raise HTTPException(503,'Expediente de prueba deshabilitado')
    try:return master()
    except (OSError,ValueError):raise HTTPException(503,'Clave de expediente no disponible')

CHECK_AAD=b'ERP360/HR_PRIVATE/KEY_CHECK/v1'
CHECK_VALUE=b'ERP360 HR PRIVATE KEY v1'

def check_key(c,key,initialize=False):
    x=c.execute('SELECT nonce,ciphertext FROM hr_private_key_check WHERE id=1').fetchone()
    if x:
        try:
            if AESGCM(key).decrypt(x['nonce'],x['ciphertext'],CHECK_AAD)!=CHECK_VALUE:raise ValueError()
        except (InvalidTag,ValueError):raise HTTPException(503,'Clave de expediente no coincide con esta base')
    elif (c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hr_portal_mfa'").fetchone() and c.execute('SELECT 1 FROM hr_portal_mfa LIMIT 1').fetchone()) or c.execute('SELECT 1 FROM hr_private_records LIMIT 1').fetchone() or (c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='hr_document_versions'").fetchone() and c.execute('SELECT 1 FROM hr_document_versions LIMIT 1').fetchone()):
        # An interrupted or inconsistent deployment must never bind a new key.
        raise HTTPException(503,'Falta la comprobación de clave de esta base')
    elif initialize:
        nonce=secrets.token_bytes(12)
        c.execute('INSERT INTO hr_private_key_check VALUES(1,?,?)',(nonce,AESGCM(key).encrypt(nonce,CHECK_VALUE,CHECK_AAD)))

def aad(co,i,rev):
    return f'ERP360/HR_PRIVATE/v1/{co}/{i}/{rev}'.encode('ascii')

def access(c,r,co,i,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);permit(c,u,co,'rrhh_privado',write)
    one(c,'SELECT id FROM hr_workers WHERE company_id=? AND id=?',(co,i))
    return u

def existing(c,co,i):
    return c.execute('SELECT * FROM hr_private_records WHERE company_id=? AND worker_id=?',(co,i)).fetchone()

def status(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co,i)
        x=existing(c,co,i)
        try:check_key(c,lab_key());enabled=True
        except HTTPException:enabled=False
        return {'configured':enabled,'present':x is not None,'revision':x['revision'] if x else 0,'laboratory':True}

def payload(d):
    if not isinstance(d,dict) or set(d)!=set(FIELDS):raise HTTPException(422,'Campos privados inválidos')
    result={}
    for k,maxlen in FIELDS.items():
        v=d[k]
        if not isinstance(v,str) or len(v)>maxlen or any(ord(ch)<32 for ch in v):raise HTTPException(422,'Campo privado inválido')
        result[k]=v.strip()
    if result['document_type'] not in ('','DNI','NIE','PASAPORTE','OTRO'):raise HTTPException(422,'Tipo de documento inválido')
    if bool(result['document_type'])!=bool(result['document_number']):raise HTTPException(422,'Completa tipo y número de documento')
    return result

def decrypt(co,i,x,key):
    try:
        raw=AESGCM(key).decrypt(x['nonce'],x['ciphertext'],aad(co,i,x['revision']))
        return payload(json.loads(raw))
    except (InvalidTag,ValueError,TypeError,HTTPException):
        raise HTTPException(503,'No se pudo verificar el expediente cifrado')

def read(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,i);key=lab_key();check_key(c,key);x=existing(c,co,i)
        data=decrypt(co,i,x,key) if x else {k:'' for k in FIELDS}
        audit(c,u,co,'hr.private.read',i)
        return {'revision':x['revision'] if x else 0,'data':data}

def write(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,i,True);key=lab_key();x=existing(c,co,i)
        rev=x['revision'] if x else 0
        if type(d.get('revision')) is not int or d['revision']!=rev:raise HTTPException(409,'Expediente modificado; vuelve a cargarlo')
        if x:decrypt(co,i,x,key) # Never overwrite undecryptable records with a wrong key.
        data=payload(d.get('data'))
        check_key(c,key,initialize=True)
        nonce=secrets.token_bytes(12);rev+=1
        encrypted=AESGCM(key).encrypt(nonce,json.dumps(data,ensure_ascii=False,separators=(',',':')).encode('utf-8'),aad(co,i,rev))
        c.execute("""INSERT INTO hr_private_records(company_id,worker_id,revision,nonce,ciphertext,updated_by)
          VALUES(?,?,?,?,?,?) ON CONFLICT(company_id,worker_id) DO UPDATE SET revision=excluded.revision,
          nonce=excluded.nonce,ciphertext=excluded.ciphertext,updated_by=excluded.updated_by,updated=CURRENT_TIMESTAMP""",
          (co,i,rev,nonce,encrypted,u['id']))
        audit(c,u,co,'hr.private.write',i)
        return {'revision':rev}

def init_key(path):
    p=Path(path)
    if not p.is_absolute():raise ValueError('Usa ruta absoluta externa al repositorio y las copias')
    fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(secrets.token_bytes(32))

def verify_database(path):
    p=Path(path)
    if not p.is_absolute() or not p.is_file():raise ValueError('Base de datos no encontrada')
    key=master()
    with sqlite3.connect(p.as_uri()+'?mode=ro',uri=True) as c:
        c.row_factory=sqlite3.Row
        c.execute('BEGIN')
        check_key(c,key)
        count=0
        for row in c.execute('SELECT * FROM hr_private_records'):
            decrypt(row['company_id'],row['worker_id'],row,key)
            count+=1
        return count

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Clave independiente para laboratorio RRHH')
    parser.add_argument('command',choices=['init-key','verify']);parser.add_argument('--path',required=True)
    args=parser.parse_args()
    try:
        if args.command=='init-key':
            init_key(args.path);print('Clave creada. Protege permisos y copia de recuperación separada.')
        else:
            print('Expedientes verificados:',verify_database(args.path))
    except (OSError,ValueError,sqlite3.Error,HTTPException):
        raise SystemExit('Operación no completada; revisa ruta, clave, permisos e integridad.')
