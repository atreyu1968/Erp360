"""Opt-in encrypted PDF custody. Metadata is deliberately minimal."""
import argparse,secrets,sqlite3
from pathlib import Path
from contextlib import closing
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from cryptography.exceptions import InvalidTag
from fastapi import Request,HTTPException,Response
from hr_private import lab_key,master,check_key,access as private_access
from hr_portal import identity

MAX_BYTES=5*1024*1024
CATEGORIES=('contract','annex','communication','leave','certificate','prevention','other')
def register_documents(g):
    globals().update({k:g[k] for k in ('app','db','rows','one','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_documents(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,
          category TEXT NOT NULL CHECK(category IN ('contract','annex','communication','leave','certificate','prevention','other')),
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE(company_id,worker_id,id),FOREIGN KEY(company_id,worker_id) REFERENCES hr_workers(company_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_document_versions(
          company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,document_id INTEGER NOT NULL,version INTEGER NOT NULL CHECK(version>0),
          nonce BLOB NOT NULL CHECK(length(nonce)=12),ciphertext BLOB NOT NULL CHECK(length(ciphertext) BETWEEN 16 AND 5242896),
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,worker_id,document_id,version),
          FOREIGN KEY(company_id,worker_id,document_id) REFERENCES hr_documents(company_id,worker_id,id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_document_publications(
          company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,document_id INTEGER NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),
          version INTEGER,actor INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY(company_id,worker_id,document_id,revision),
          FOREIGN KEY(company_id,worker_id,document_id) REFERENCES hr_documents(company_id,worker_id,id),
          FOREIGN KEY(company_id,worker_id,document_id,version) REFERENCES hr_document_versions(company_id,worker_id,document_id,version))""")
        for table,col in [('hr_document_versions','version'),('hr_document_publications','revision')]:
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_sequence BEFORE INSERT ON {table}
              WHEN NEW.{col}<>(SELECT COALESCE(MAX({col}),0)+1 FROM {table}
                WHERE company_id=NEW.company_id AND worker_id=NEW.worker_id AND document_id=NEW.document_id)
              BEGIN SELECT RAISE(ABORT,'Secuencia documental inválida'); END""")
        for table in ('hr_documents','hr_document_versions','hr_document_publications'):
            for op in ('UPDATE','DELETE'):
                c.execute(f"""CREATE TRIGGER IF NOT EXISTS {table}_no_{op.lower()} BEFORE {op} ON {table}
                  BEGIN SELECT RAISE(ABORT,'Registro documental protegido'); END""")
        c.execute('PRAGMA user_version=71')
    g['migrate']=migrate
    base='/api/c/{co}/hr/workers/{i}/documents'
    for method,suffix,fn in [('GET','',listing),('POST','',create),('POST','/{j}/versions',add_version),
      ('GET','/{j}/versions',versions),('GET','/{j}/versions/{v}/pdf',download),('POST','/{j}/publication',publish)]:
        app.add_api_route(base+suffix,fn,methods=[method])
    app.add_api_route('/api/worker/documents',worker_list,methods=['GET'])
    app.add_api_route('/api/worker/documents/{j}/pdf',worker_download,methods=['GET'])
def document_key(c,initialize=False):
    master=lab_key()
    check_key(c,master,initialize)
    return derive(master)
def derive(key):
    return HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=b'ERP360/HR_DOCUMENTS/v1').derive(key)
def aad(co,i,j,v):
    return f'ERP360/HR_DOCUMENTS/v1/{co}/{i}/{j}/{v}'.encode('ascii')
def scope(c,co,i,j):
    return one(c,'SELECT * FROM hr_documents WHERE company_id=? AND worker_id=? AND id=?',(co,i,j))
def newest(c,co,i,j):
    return c.execute('SELECT COALESCE(MAX(version),0) FROM hr_document_versions WHERE company_id=? AND worker_id=? AND document_id=?',(co,i,j)).fetchone()[0]
def publication(c,co,i,j):
    x=c.execute('SELECT revision,version FROM hr_document_publications WHERE company_id=? AND worker_id=? AND document_id=? ORDER BY revision DESC LIMIT 1',(co,i,j)).fetchone()
    return dict(x) if x else {'revision':0,'version':None}
def validate_pdf(raw):
    # Signature/size check only, NOT malware scanning or PDF structural validation.
    if not raw.startswith(b'%PDF-') or not raw.rstrip().endswith(b'%%EOF'):raise HTTPException(422,'Se requiere un PDF')
    return raw
async def read_pdf(r):
    if r.headers.get('content-type','').split(';')[0].strip().lower()!='application/pdf':raise HTTPException(415,'Se requiere application/pdf')
    raw=bytearray()
    async for chunk in r.stream():
        if len(raw)+len(chunk)>MAX_BYTES:raise HTTPException(413,'PDF superior a 5 MiB')
        raw.extend(chunk)
    return validate_pdf(bytes(raw))
def insert(c,u,co,i,j,v,key,raw):
    nonce=secrets.token_bytes(12)
    cipher=AESGCM(key).encrypt(nonce,raw,aad(co,i,j,v))
    c.execute('INSERT INTO hr_document_versions(company_id,worker_id,document_id,version,nonce,ciphertext,created_by) VALUES(?,?,?,?,?,?,?)',(co,i,j,v,nonce,cipher,u['id']))
    audit(c,u,co,'hr.document.version',f'{j}/{v}')
def clear(c,co,i,j,v,key):
    x=one(c,'SELECT nonce,ciphertext FROM hr_document_versions WHERE company_id=? AND worker_id=? AND document_id=? AND version=?',(co,i,j,v))
    try:return validate_pdf(AESGCM(key).decrypt(x['nonce'],x['ciphertext'],aad(co,i,j,v)))
    except (InvalidTag,ValueError,HTTPException):raise HTTPException(503,'No se pudo verificar el documento cifrado')
def listing(co:int,i:int,r:Request,limit:int=50,offset:int=0):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');private_access(c,r,co,i)
        document_key(c)
        data=rows(c,'SELECT id,category,created FROM hr_documents WHERE company_id=? AND worker_id=? ORDER BY id DESC LIMIT ? OFFSET ?',(co,i,limit,offset))
        for x in data:
            x['latest_version']=newest(c,co,i,x['id']);x['publication']=publication(c,co,i,x['id'])
        return {'items':data,'total':c.execute('SELECT COUNT(*) FROM hr_documents WHERE company_id=? AND worker_id=?',(co,i)).fetchone()[0]}
async def create(co:int,i:int,r:Request,category:str):
    with db() as c:private_access(c,r,co,i,True);document_key(c)
    if category not in CATEGORIES:raise HTTPException(422,'Categoría inválida')
    raw=await read_pdf(r)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=private_access(c,r,co,i,True);key=document_key(c,True)
        j=c.execute('INSERT INTO hr_documents(company_id,worker_id,category,created_by) VALUES(?,?,?,?)',(co,i,category,u['id'])).lastrowid
        insert(c,u,co,i,j,1,key,raw)
        return {'id':j,'version':1}
async def add_version(co:int,i:int,j:int,r:Request,expected:int):
    with db() as c:private_access(c,r,co,i,True);scope(c,co,i,j);document_key(c)
    raw=await read_pdf(r)
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=private_access(c,r,co,i,True);scope(c,co,i,j);key=document_key(c)
        v=newest(c,co,i,j)
        if expected!=v:raise HTTPException(409,'Documento modificado')
        clear(c,co,i,j,v,key)
        insert(c,u,co,i,j,v+1,key,raw)
        return {'id':j,'version':v+1}
def versions(co:int,i:int,j:int,r:Request,limit:int=50,offset:int=0):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');private_access(c,r,co,i);scope(c,co,i,j);document_key(c)
        return {'items':rows(c,'SELECT version,created,created_by FROM hr_document_versions WHERE company_id=? AND worker_id=? AND document_id=? ORDER BY version DESC LIMIT ? OFFSET ?',(co,i,j,limit,offset)),
          'latest_version':newest(c,co,i,j),'publication':publication(c,co,i,j),
          'publication_history':rows(c,'SELECT revision,version,actor,created FROM hr_document_publications WHERE company_id=? AND worker_id=? AND document_id=? ORDER BY revision DESC LIMIT 100',(co,i,j))}
def publish(co:int,i:int,j:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=private_access(c,r,co,i,True);scope(c,co,i,j);key=document_key(c)
        if set(d)!={'revision','version'} or type(d['revision']) is not int or (d['version'] is not None and type(d['version']) is not int):raise HTTPException(422,'Publicación inválida')
        p=publication(c,co,i,j)
        if d['revision']!=p['revision']:raise HTTPException(409,'Publicación modificada')
        v=d['version']
        if v==p['version']:raise HTTPException(409,'Sin cambios de publicación')
        if v is not None:clear(c,co,i,j,v,key)
        rev=p['revision']+1
        c.execute('INSERT INTO hr_document_publications(company_id,worker_id,document_id,revision,version,actor) VALUES(?,?,?,?,?,?)',(co,i,j,rev,v,u['id']))
        audit(c,u,co,'hr.document.publication',f'{j}/{rev}')
        return {'revision':rev,'version':v}
def response(raw,j,v):
    return Response(raw,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="ERP360-DOC-{j}-V{v}.pdf"','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
def download(co:int,i:int,j:int,v:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=private_access(c,r,co,i);scope(c,co,i,j);raw=clear(c,co,i,j,v,document_key(c))
        audit(c,u,co,'hr.document.download',f'{j}/{v}')
        return response(raw,j,v)
def worker_list(r:Request,limit:int=50,offset:int=0):
    if not 1<=limit<=100 or offset<0:raise HTTPException(422,'Paginación inválida')
    with db() as c:
        c.execute('BEGIN');x=identity(c,r);co,i=x['company_id'],x['worker_id'];document_key(c)
        query=""" FROM hr_documents d JOIN hr_document_publications p ON p.company_id=d.company_id AND p.worker_id=d.worker_id AND p.document_id=d.id
          WHERE d.company_id=? AND d.worker_id=? AND p.version IS NOT NULL AND p.revision=(SELECT MAX(q.revision) FROM hr_document_publications q
          WHERE q.company_id=d.company_id AND q.worker_id=d.worker_id AND q.document_id=d.id)"""
        return {'items':rows(c,'SELECT d.id,d.category,p.version,p.created'+query+' ORDER BY d.id DESC LIMIT ? OFFSET ?',(co,i,limit,offset)),
          'total':c.execute('SELECT COUNT(*)'+query,(co,i)).fetchone()[0]}
def worker_download(j:int,r:Request,version:int):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');x=identity(c,r);co,i=x['company_id'],x['worker_id'];scope(c,co,i,j)
        v=publication(c,co,i,j)['version']
        if v is None or v!=version:raise HTTPException(404,'Documento no disponible')
        raw=clear(c,co,i,j,v,document_key(c))
        audit(c,{'id':x['actor_id']},co,'hr.document.worker_download',f'{j}/{v}')
        return response(raw,j,v)

def verify_database(path):
    p=Path(path)
    if not p.is_absolute() or not p.is_file():raise ValueError('Base de datos no encontrada')
    secret=master()
    with closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)) as c:
        c.row_factory=sqlite3.Row;c.execute('BEGIN')
        check_key(c,secret);key=derive(secret);count=0
        for x in c.execute('SELECT * FROM hr_document_versions'):
            try:validate_pdf(AESGCM(key).decrypt(x['nonce'],x['ciphertext'],aad(x['company_id'],x['worker_id'],x['document_id'],x['version'])))
            except (InvalidTag,ValueError,HTTPException):raise ValueError('Documento cifrado no verificable')
            count+=1
        return count
if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Verificar documentos cifrados sin extraer PDF ni modificar la base')
    parser.add_argument('command',choices=['verify']);parser.add_argument('--path',required=True)
    args=parser.parse_args()
    try:print('Versiones documentales verificadas:',verify_database(args.path))
    except (OSError,ValueError,sqlite3.Error,HTTPException):raise SystemExit('Verificación no completada; revisa clave, ruta y datos.')
