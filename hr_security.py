"""Portal MFA, one-time recovery codes and security controls (laboratory)."""
import base64,hashlib,hmac,os,re,secrets,struct,time
from urllib.parse import quote
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from cryptography.exceptions import InvalidTag
from fastapi import Request,HTTPException
from fastapi.responses import JSONResponse
from hr_private import lab_key,check_key
import hr_portal as portal

def clock():return int(time.time())
def register_security(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit','password','validate_password')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_portal_mfa(
          company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,nonce BLOB NOT NULL CHECK(length(nonce)=12),
          ciphertext BLOB NOT NULL,enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
          pending_until INTEGER NOT NULL,last_step INTEGER NOT NULL DEFAULT -1,
          PRIMARY KEY(company_id,worker_id),FOREIGN KEY(company_id,worker_id) REFERENCES hr_portal_accounts(company_id,worker_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_portal_recovery(
          company_id INTEGER NOT NULL,worker_id INTEGER NOT NULL,code_hash TEXT NOT NULL,used INTEGER NOT NULL DEFAULT 0 CHECK(used IN (0,1)),
          PRIMARY KEY(company_id,worker_id,code_hash),FOREIGN KEY(company_id,worker_id) REFERENCES hr_portal_mfa(company_id,worker_id))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_portal_rate(
          bucket TEXT PRIMARY KEY,window INTEGER NOT NULL,hits INTEGER NOT NULL)""")
        c.execute('PRAGMA user_version=72')
    g['migrate']=migrate
    for method,path,fn in [('GET','/api/worker/security',status),('POST','/api/worker/security/enroll',enroll),
      ('POST','/api/worker/security/confirm',confirm),('POST','/api/worker/security/password',change_password),
      ('POST','/api/worker/security/revoke',revoke),('POST','/api/worker/security/disable-mfa',disable),
      ('POST','/api/c/{co}/hr/workers/{i}/portal/revoke',admin_revoke)]:
        app.add_api_route(path,fn,methods=[method])
def key(c,initialize=False):
    k=lab_key();check_key(c,k,initialize)
    return HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=b'ERP360/HR_PORTAL_MFA/v1').derive(k)
def aad(co,i):return f'ERP360/HR_PORTAL_MFA/v1/{co}/{i}'.encode()
def mfa(c,co,i):
    return c.execute('SELECT * FROM hr_portal_mfa WHERE company_id=? AND worker_id=?',(co,i)).fetchone()
def seed(c,x):
    try:return AESGCM(key(c)).decrypt(x['nonce'],x['ciphertext'],aad(x['company_id'],x['worker_id']))
    except (InvalidTag,ValueError):raise HTTPException(503,'No se pudo verificar el segundo factor')
def totp(secret,step):
    mac=hmac.new(secret,struct.pack('>Q',step),hashlib.sha1).digest()
    n=mac[-1]&15
    return str((struct.unpack('>I',mac[n:n+4])[0]&0x7fffffff)%1000000).zfill(6)
def match(secret,code,last):
    if not isinstance(code,str) or not re.fullmatch(r'[0-9]{6}',code):return None
    step=clock()//30
    for s in (step,step-1,step+1):
        if s>=0 and s>last and hmac.compare_digest(totp(secret,s),code):return s
    return None
def recovery_hash(code):
    return hashlib.sha256(('ERP360/recovery/v1/'+code).encode()).hexdigest()
def verify_factor(c,x,code):
    if not x or not x['enabled']:return True
    # Fail closed even for recovery when the master key is unavailable.
    secret=seed(c,x)
    args=(x['company_id'],x['worker_id'])
    step=match(secret,code,x['last_step'])
    if step is not None:
        c.execute('UPDATE hr_portal_mfa SET last_step=? WHERE company_id=? AND worker_id=?',(step,*args))
        return True
    if isinstance(code,str) and re.fullmatch(r'[A-F0-9]{32}',code):
        n=c.execute('UPDATE hr_portal_recovery SET used=1 WHERE company_id=? AND worker_id=? AND code_hash=? AND used=0',(*args,recovery_hash(code))).rowcount
        if n:return True
    return False
def rate(c,bucket,maximum,seconds):
    now=clock();window=now//seconds
    c.execute("""INSERT INTO hr_portal_rate VALUES(?,?,1) ON CONFLICT(bucket) DO UPDATE SET
      hits=CASE WHEN window=excluded.window THEN MIN(hits+1,1000000) ELSE 1 END,window=excluded.window""",(bucket,window))
    return c.execute('SELECT hits FROM hr_portal_rate WHERE bucket=?',(bucket,)).fetchone()[0]<=maximum
def login_limit(c):
    return rate(c,'login_global',120,60)
def sensitive_limit(c,co,i):
    return rate(c,f'security/{co}/{i}',8,300)
def failure(status=401):
    return JSONResponse({'detail':'Credenciales o segundo factor incorrectos, o acceso temporalmente limitado'},status_code=status)
def account(c,x):
    return one(c,'SELECT * FROM hr_portal_accounts WHERE company_id=? AND worker_id=?',(x['company_id'],x['worker_id']))
def password_ok(a,p):
    return isinstance(p,str) and len(p)<=128 and hmac.compare_digest(password(p,a['password_hash'].split(':')[0]),a['password_hash'])
def revoke_all(c,co,i):
    c.execute('DELETE FROM hr_portal_sessions WHERE company_id=? AND worker_id=?',(co,i))
def status(r:Request):
    with db() as c:
        x=portal.identity(c,r);co,i=x['company_id'],x['worker_id'];m=mfa(c,co,i)
        n=c.execute('SELECT COUNT(*) FROM hr_portal_recovery WHERE company_id=? AND worker_id=? AND used=0',(co,i)).fetchone()[0]
        return {'mfa_enabled':bool(m and m['enabled']),'enrollment_pending':bool(m and not m['enabled'] and m['pending_until']>clock()),'recovery_remaining':n}
def enroll(r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');x=portal.identity(c,r);co,i=x['company_id'],x['worker_id'];a=account(c,x)
        if not sensitive_limit(c,co,i):return failure(429)
        if not password_ok(a,d.get('password')):return failure()
        m=mfa(c,co,i)
        if m and m['enabled']:raise HTTPException(409,'Segundo factor ya habilitado')
        secret=secrets.token_bytes(20);nonce=secrets.token_bytes(12)
        encrypted=AESGCM(key(c,True)).encrypt(nonce,secret,aad(co,i))
        c.execute("""INSERT INTO hr_portal_mfa VALUES(?,?,?,?,0,?,-1) ON CONFLICT(company_id,worker_id)
          DO UPDATE SET nonce=excluded.nonce,ciphertext=excluded.ciphertext,pending_until=excluded.pending_until,last_step=-1""",(co,i,nonce,encrypted,clock()+600))
        encoded=base64.b32encode(secret).decode()
        audit(c,{'id':x['actor_id']},co,'hr.portal.mfa.enroll',i)
        return {'secret':encoded,'expires_in':600,'uri':'otpauth://totp/ERP360:'+quote(a['username'],safe='')+'?secret='+encoded+'&issuer=ERP360&algorithm=SHA1&digits=6&period=30'}
def confirm(r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');x=portal.identity(c,r);co,i=x['company_id'],x['worker_id']
        if not sensitive_limit(c,co,i):return failure(429)
        m=mfa(c,co,i)
        if not m or m['enabled'] or m['pending_until']<=clock():raise HTTPException(409,'Configuración no disponible o caducada')
        if not password_ok(account(c,x),d.get('password')):return failure()
        step=match(seed(c,m),d.get('code'),-1)
        if step is None:return failure()
        codes=[secrets.token_hex(16).upper() for _ in range(8)]
        c.execute('UPDATE hr_portal_mfa SET enabled=1,pending_until=0,last_step=? WHERE company_id=? AND worker_id=?',(step,co,i))
        c.execute('DELETE FROM hr_portal_recovery WHERE company_id=? AND worker_id=?',(co,i))
        c.executemany('INSERT INTO hr_portal_recovery(company_id,worker_id,code_hash) VALUES(?,?,?)',[(co,i,recovery_hash(code)) for code in codes])
        revoke_all(c,co,i);audit(c,{'id':x['actor_id']},co,'hr.portal.mfa.enable',i)
        return {'recovery_codes':codes,'reauthenticate':True}
def change_password(r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');x=portal.identity(c,r);co,i=x['company_id'],x['worker_id'];a=account(c,x)
        if not sensitive_limit(c,co,i):return failure(429)
        if not password_ok(a,d.get('password')):return failure()
        new=validate_password(d.get('new_password'))
        if password_ok(a,new):raise HTTPException(422,'La contraseña debe ser diferente')
        if not verify_factor(c,mfa(c,co,i),d.get('code')):return failure()
        c.execute('UPDATE hr_portal_accounts SET password_hash=?,revision=revision+1,failures=0,locked_until=0 WHERE company_id=? AND worker_id=?',(password(new),co,i))
        c.execute('DELETE FROM hr_portal_mfa WHERE company_id=? AND worker_id=? AND enabled=0',(co,i))
        revoke_all(c,co,i);audit(c,{'id':x['actor_id']},co,'hr.portal.password.change',i)
        return {'reauthenticate':True}
def revoke(r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');x=portal.identity(c,r);revoke_all(c,x['company_id'],x['worker_id'])
        audit(c,{'id':x['actor_id']},x['company_id'],'hr.portal.sessions.revoke',x['worker_id'])
        return {'reauthenticate':True}
def disable(r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');x=portal.identity(c,r);co,i=x['company_id'],x['worker_id'];m=mfa(c,co,i)
        if not sensitive_limit(c,co,i):return failure(429)
        if not m or not m['enabled']:raise HTTPException(409,'Segundo factor no habilitado')
        if not password_ok(account(c,x),d.get('password')) or not verify_factor(c,m,d.get('code')):return failure()
        c.execute('DELETE FROM hr_portal_recovery WHERE company_id=? AND worker_id=?',(co,i))
        c.execute('DELETE FROM hr_portal_mfa WHERE company_id=? AND worker_id=?',(co,i))
        revoke_all(c,co,i);audit(c,{'id':x['actor_id']},co,'hr.portal.mfa.disable',i)
        return {'reauthenticate':True}
def admin_revoke(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=portal.access(c,r,co,i,True)
        revoke_all(c,co,i);audit(c,u,co,'hr.portal.admin.revoke',i)
        return {'ok':True}
