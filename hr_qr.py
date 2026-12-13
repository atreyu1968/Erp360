"""Laboratory QR terminal, independent credential and per-worker redemption."""
import secrets,time,hashlib,base64,io,re
from urllib.parse import urlsplit
import qrcode
from qrcode.image.svg import SvgPathImage
from fastapi import Request,HTTPException,Response
from functools import lru_cache
import struct,zlib,math
from fastapi.responses import FileResponse
from hr_portal import identity
import hr_attendance as attendance

def digest(s):return hashlib.sha256(s.encode()).hexdigest()
def clock():return int(time.time())
def register_qr(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','audit','value','ROOT')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS hr_qr_terminals(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),center_id INTEGER NOT NULL REFERENCES centers(id),
          label TEXT NOT NULL,secret_hash TEXT NOT NULL UNIQUE,active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
          created_by INTEGER NOT NULL REFERENCES users(id),created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_qr_challenges(
          id INTEGER PRIMARY KEY,terminal_id INTEGER NOT NULL REFERENCES hr_qr_terminals(id),token_hash TEXT NOT NULL UNIQUE,
          issued INTEGER NOT NULL,expires INTEGER NOT NULL CHECK(expires>issued))""")
        c.execute("""CREATE TABLE IF NOT EXISTS hr_qr_redemptions(
          challenge_id INTEGER NOT NULL REFERENCES hr_qr_challenges(id),worker_id INTEGER NOT NULL REFERENCES hr_workers(id),
          event_id INTEGER NOT NULL UNIQUE REFERENCES hr_attendance_events(id),PRIMARY KEY(challenge_id,worker_id))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS hr_qr_redemption_scope BEFORE INSERT ON hr_qr_redemptions
          WHEN NOT EXISTS(SELECT 1 FROM hr_qr_challenges q JOIN hr_qr_terminals t ON t.id=q.terminal_id
            JOIN hr_attendance_events e ON e.id=NEW.event_id AND e.worker_id=NEW.worker_id
            AND e.company_id=t.company_id AND e.center_id=t.center_id AND e.source='worker'
            WHERE q.id=NEW.challenge_id)
          BEGIN SELECT RAISE(ABORT,'Origen de fichaje QR incompatible'); END""")
        for op in ('UPDATE','DELETE'):
            c.execute(f"""CREATE TRIGGER IF NOT EXISTS hr_qr_redemption_no_{op.lower()} BEFORE {op} ON hr_qr_redemptions
              BEGIN SELECT RAISE(ABORT,'Fichaje QR protegido'); END""")
        c.execute('CREATE INDEX IF NOT EXISTS hr_qr_expiry ON hr_qr_challenges(terminal_id,expires)')
        c.execute('PRAGMA user_version=70')
    g['migrate']=migrate
    for method,path,fn in [('GET','/api/c/{co}/hr/qr-terminals',listing),('POST','/api/c/{co}/hr/qr-terminals',create),
      ('POST','/api/c/{co}/hr/qr-terminals/{i}/revoke',revoke),('POST','/api/terminal/challenge',challenge),
      ('POST','/api/worker/qr-punch',punch)]:
        app.add_api_route(path,fn,methods=[method])
    app.add_api_route('/terminal',lambda:FileResponse(ROOT/'static'/'terminal.html'),methods=['GET'])
    app.add_api_route('/worker-icon/{size}.png',icon,methods=['GET'])
    app.add_api_route('/worker-sw.js',lambda:FileResponse(ROOT/'static'/'worker-sw.js',media_type='application/javascript'),methods=['GET'])
def access(c,r,co,write=False):
    u=auth(c,r);permit(c,u,co,'rrhh',write);return u
def listing(co:int,r:Request):
    with db() as c:
        access(c,r,co);return rows(c,'SELECT t.id,t.center_id,t.label,t.active,z.name center_name FROM hr_qr_terminals t JOIN centers z ON z.company_id=t.company_id AND z.id=t.center_id WHERE t.company_id=? ORDER BY t.id DESC LIMIT 200',(co,))
def create(co:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        z=d.get('center_id')
        if type(z) is not int:raise HTTPException(422,'Centro inválido')
        if not one(c,'SELECT active FROM centers WHERE company_id=? AND id=?',(co,z))['active']:raise HTTPException(409,'Centro inactivo')
        if c.execute('SELECT COUNT(*) FROM hr_qr_terminals WHERE company_id=? AND active=1',(co,)).fetchone()[0]>=100:raise HTTPException(409,'Límite de terminales activos')
        secret=secrets.token_urlsafe(32)
        i=c.execute('INSERT INTO hr_qr_terminals(company_id,center_id,label,secret_hash,created_by) VALUES(?,?,?,?,?)',(co,z,value(d,'label',80),digest(secret),u['id'])).lastrowid
        audit(c,u,co,'hr.qr.create',i);return {'id':i,'secret':secret}
def revoke(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        one(c,'SELECT id FROM hr_qr_terminals WHERE company_id=? AND id=?',(co,i))
        c.execute('UPDATE hr_qr_terminals SET active=0 WHERE company_id=? AND id=?',(co,i))
        audit(c,u,co,'hr.qr.revoke',i);return {'ok':True}
def challenge(r:Request):
    origin=r.headers.get('origin') or str(r.base_url).rstrip('/')
    try:
        u=urlsplit(origin)
        if u.scheme not in ('http','https') or not u.hostname or u.username or u.password or u.path or u.query or u.fragment:raise ValueError()
    except ValueError:raise HTTPException(422,'Origen del terminal inválido')
    secret=r.headers.get('x-terminal-key','')
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}',secret):raise HTTPException(401,'Terminal no autorizado')
    with db() as c:
        c.execute('BEGIN IMMEDIATE')
        x=c.execute("""SELECT t.*,z.name center_name FROM hr_qr_terminals t JOIN centers z ON z.company_id=t.company_id AND z.id=t.center_id
          WHERE t.secret_hash=? AND t.active=1 AND z.active=1""",(digest(secret),)).fetchone()
        if not x:raise HTTPException(401,'Terminal no autorizado')
        now=clock()
        if c.execute('SELECT 1 FROM hr_qr_challenges WHERE terminal_id=? AND issued>?',(x['id'],now-10)).fetchone():raise HTTPException(429,'Renovación demasiado frecuente')
        c.execute('DELETE FROM hr_qr_challenges WHERE expires<=? AND NOT EXISTS(SELECT 1 FROM hr_qr_redemptions a WHERE a.challenge_id=hr_qr_challenges.id)',(now,))
        token=secrets.token_urlsafe(32)
        c.execute('INSERT INTO hr_qr_challenges(terminal_id,token_hash,issued,expires) VALUES(?,?,?,?)',(x['id'],digest(token),now,now+45))
        url=origin+'/worker#qr='+token
        img=qrcode.make(url,image_factory=SvgPathImage);buf=io.BytesIO();img.save(buf)
        return {'token':token,'qr_svg':base64.b64encode(buf.getvalue()).decode('ascii'),'expires_in':45,'center':x['center_name']}
def punch(r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');x=identity(c,r)
        if set(d)!={'token','kind','ordinal','request_key'} or not isinstance(d['token'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',d['token']):raise HTTPException(422,'Código inválido')
        co,i=x['company_id'],x['worker_id']
        t=c.execute("""SELECT q.id,t.center_id FROM hr_qr_challenges q JOIN hr_qr_terminals t ON t.id=q.terminal_id
          JOIN centers z ON z.id=t.center_id AND z.company_id=t.company_id WHERE q.token_hash=? AND q.expires>? AND t.active=1 AND z.active=1 AND t.company_id=?""",(digest(d['token']),clock(),co)).fetchone()
        if not t:raise HTTPException(409,'Código caducado o no autorizado')
        last=attendance.latest(c,co,i)
        center=x['center_id'] if d['kind']=='in' or not last else last['center_id']
        if center!=t['center_id']:raise HTTPException(403,'Centro no autorizado')
        if c.execute('SELECT 1 FROM hr_qr_redemptions WHERE challenge_id=? AND worker_id=?',(t['id'],i)).fetchone():raise HTTPException(409,'Código ya utilizado por este trabajador')
        result=attendance.record_event(c,{'id':x['actor_id']},co,i,x,{k:d[k] for k in ('kind','ordinal','request_key')},'worker')
        if result['replayed']:raise HTTPException(409,'Solicitud ya registrada; consulta historial')
        c.execute('INSERT INTO hr_qr_redemptions VALUES(?,?,?)',(t['id'],i,result['event']['id']))
        audit(c,{'id':x['actor_id']},co,'hr.qr.punch',result['event']['id'])
        return {'event':{k:result['event'][k] for k in ('ordinal','kind','occurred','source')},'qr':True}

@lru_cache(maxsize=2)
def png_icon(size):
    # Self-contained RGB clock mark; no external asset or binary dependency.
    def chunk(tag,data):
        return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
    pixels=bytearray()
    for y in range(size):
        pixels.append(0)
        for x in range(size):
            a,b=(x+.5)/size-.5,(y+.5)/size-.5
            ring=abs(math.hypot(a,b)-.29)<.025
            hand=(abs(a)<.018 and -.19<b<.01) or (0<=a<.15 and abs(b-a*.55)<.022)
            pixels.extend((255,255,255) if ring else (96,165,250) if hand else (23,37,84))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',size,size,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(bytes(pixels)))+chunk(b'IEND',b'')
def icon(size:int):
    if size not in (192,512):raise HTTPException(404,'Icono no disponible')
    return Response(png_icon(size),media_type='image/png')
