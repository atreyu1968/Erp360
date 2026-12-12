"""Persistent offline delivery simulator. No transport, certificates or real invoices."""
import hashlib,json,re
from datetime import datetime,timezone,timedelta
from fastapi import Request,HTTPException
from verifactu_xml import soap_bytes

SCENARIOS=('correcto','mixto','rechazado','sin_respuesta')
WAIT=60
MAX_ATTEMPTS=5

def now():return datetime.now(timezone.utc)
def stamp(t):return t.isoformat(timespec='microseconds')
def hash_bytes(b):return hashlib.sha256(b).hexdigest().upper()

def register_queue(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit','role')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS vf_lab_queue(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          request_key TEXT NOT NULL,created TEXT NOT NULL,created_by INTEGER NOT NULL REFERENCES users(id),
          payload BLOB NOT NULL,payload_hash TEXT NOT NULL,
          state TEXT NOT NULL CHECK(state IN ('pendiente','espera','correcto','parcial','incorrecto','revision_manual')),
          attempts INTEGER NOT NULL DEFAULT 0,next_attempt TEXT NOT NULL,
          UNIQUE(company_id,request_key))""")
        c.execute("""CREATE TABLE IF NOT EXISTS vf_lab_attempts(
          id INTEGER PRIMARY KEY,job_id INTEGER NOT NULL REFERENCES vf_lab_queue(id),
          attempt INTEGER NOT NULL,created TEXT NOT NULL,scenario TEXT NOT NULL,
          response TEXT NOT NULL,actor INTEGER NOT NULL REFERENCES users(id),
          UNIQUE(job_id,attempt))""")
        c.execute('CREATE INDEX IF NOT EXISTS vf_lab_queue_company ON vf_lab_queue(company_id,state,id)')
        c.execute("""CREATE TRIGGER IF NOT EXISTS vf_lab_payload_locked BEFORE UPDATE OF payload,payload_hash,company_id,request_key ON vf_lab_queue BEGIN SELECT RAISE(ABORT,'Mensaje de laboratorio fijo'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS vf_lab_attempt_no_update BEFORE UPDATE ON vf_lab_attempts BEGIN SELECT RAISE(ABORT,'Historial de ensayo'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS vf_lab_attempt_no_delete BEFORE DELETE ON vf_lab_attempts BEGIN SELECT RAISE(ABORT,'Historial de ensayo'); END""")
        c.execute('PRAGMA user_version=28')
    g['migrate']=migrate
    for method,path,fn in [('GET','billing/verifactu-queue',listing),('POST','billing/verifactu-queue',enqueue),('GET','billing/verifactu-queue/{i}',detail),('POST','billing/verifactu-queue/{i}/simulate',simulate)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);role(c,u,co,{'admin'});permit(c,u,co,'facturacion',write);return u

def listing(co:int,r:Request):
    with db() as c:
        access(c,r,co)
        return {'environment':'OFFLINE_SIMULATION','transmission':False,'now':stamp(now()),'jobs':rows(c,'SELECT id,created,payload_hash,state,attempts,next_attempt FROM vf_lab_queue WHERE company_id=? ORDER BY id DESC LIMIT 200',(co,))}

def enqueue(co:int,r:Request,d:dict):
    key=d.get('request_key')
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_-]{16,80}',key):raise HTTPException(422,'Identificador de petición inválido')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        old=c.execute('SELECT id FROM vf_lab_queue WHERE company_id=? AND request_key=?',(co,key)).fetchone()
        if old:return {'id':old[0],'replayed':True}
        payload=soap_bytes();t=stamp(now())
        i=c.execute("INSERT INTO vf_lab_queue(company_id,request_key,created,created_by,payload,payload_hash,state,next_attempt) VALUES(?,?,?,?,?,?,'pendiente',?)",(co,key,t,u['id'],payload,hash_bytes(payload),t)).lastrowid
        audit(c,u,co,'vf.lab.enqueue',i);return {'id':i,'replayed':False}

def mock_response(scenario):
    if scenario=='sin_respuesta':return {'source':'SIMULATED_LOCAL','received':False,'records':[],'wait_seconds':WAIT}
    statuses={'correcto':['Correcto']*3,'mixto':['Correcto','AceptadoConErrores','Incorrecto'],'rechazado':['Incorrecto']*3}[scenario]
    overall='Correcto' if all(x=='Correcto' for x in statuses) else 'Incorrecto' if all(x=='Incorrecto' for x in statuses) else 'ParcialmenteCorrecto'
    return {'source':'SIMULATED_LOCAL','received':True,'EstadoEnvio':overall,'wait_seconds':WAIT,'records':[{'position':i,'EstadoRegistro':s,'code':None if s=='Correcto' else 'LAB-WARNING' if s=='AceptadoConErrores' else 'LAB-REJECT','message':None if s=='Correcto' else 'Incidencia ficticia; no procede de la AEAT'} for i,s in enumerate(statuses,1)]}

def simulate(co:int,i:int,r:Request,d:dict):
    scenario=d.get('scenario');expected=d.get('attempts')
    if not isinstance(scenario,str) or scenario not in SCENARIOS or type(expected) is not int:raise HTTPException(422,'Escenario o intento inválido')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        x=one(c,'SELECT * FROM vf_lab_queue WHERE company_id=? AND id=?',(co,i))
        if x['attempts']!=expected:raise HTTPException(409,'El ensayo ha cambiado; vuelve a abrirlo')
        if x['state'] not in ('pendiente','espera'):raise HTTPException(409,'Ensayo finalizado; no repetir automáticamente')
        t=now()
        if t<datetime.fromisoformat(x['next_attempt']):raise HTTPException(409,'Respeta el intervalo de espera del ensayo')
        if hash_bytes(x['payload'])!=x['payload_hash']:raise HTTPException(409,'Mensaje inconsistente')
        n=expected+1;response=mock_response(scenario)
        state=('revision_manual' if n>=MAX_ATTEMPTS else 'espera') if not response['received'] else {'Correcto':'correcto','ParcialmenteCorrecto':'parcial','Incorrecto':'incorrecto'}[response['EstadoEnvio']]
        c.execute('INSERT INTO vf_lab_attempts(job_id,attempt,created,scenario,response,actor) VALUES(?,?,?,?,?,?)',(i,n,stamp(t),scenario,json.dumps(response,ensure_ascii=False),u['id']))
        c.execute('UPDATE vf_lab_queue SET state=?,attempts=?,next_attempt=? WHERE company_id=? AND id=?',(state,n,stamp(t+timedelta(seconds=WAIT)),co,i))
        audit(c,u,co,'vf.lab.simulate',f'{i}:{n}:{state}')
        return {'id':i,'state':state,'attempts':n,'response':response,'transmission':False}

def detail(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        x=dict(one(c,'SELECT id,created,payload_hash,state,attempts,next_attempt FROM vf_lab_queue WHERE company_id=? AND id=?',(co,i)))
        history=rows(c,'SELECT attempt,created,scenario,response FROM vf_lab_attempts WHERE job_id=? ORDER BY attempt DESC',(i,))
        for h in history:h['response']=json.loads(h['response'])
        return {**x,'history':history,'transmission':False,'environment':'OFFLINE_SIMULATION'}
