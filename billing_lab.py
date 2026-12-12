"""Local simulation ledger. Not an AEAT billing record or fiscal issuance."""
import hashlib,json
from datetime import datetime,timezone
from fastapi import Request,HTTPException

def register_ledger(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','rows','audit')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS billing_lab_records(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          preparation_id INTEGER NOT NULL REFERENCES invoice_preparations(id),revision INTEGER NOT NULL,
          series_id INTEGER NOT NULL REFERENCES invoice_series(id),seq INTEGER NOT NULL,series_seq INTEGER NOT NULL,
          label TEXT NOT NULL,created TEXT NOT NULL,previous_hash TEXT NOT NULL,hash TEXT NOT NULL,
          payload TEXT NOT NULL,created_by INTEGER NOT NULL REFERENCES users(id),
          UNIQUE(company_id,seq),UNIQUE(company_id,series_id,series_seq),UNIQUE(company_id,preparation_id,revision))""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS billing_lab_no_update BEFORE UPDATE ON billing_lab_records BEGIN SELECT RAISE(ABORT,'Registro de simulación inmutable'); END""")
        c.execute("""CREATE TRIGGER IF NOT EXISTS billing_lab_no_delete BEFORE DELETE ON billing_lab_records BEGIN SELECT RAISE(ABORT,'Registro de simulación inmutable'); END""")
        c.execute('PRAGMA user_version=26')
    g['migrate']=migrate
    for method,path,fn in [('GET','billing/lab',listing),('GET','billing/lab/verify',verify),('GET','billing/lab/{i}',detail),('POST','billing/preparations/{i}/lab',append)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def canonical(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)

def digest(payload):
    return hashlib.sha256(payload.encode('utf-8')).hexdigest().upper()

def check(c,co):
    prior='';seq=0;last_date='';counts={};issues=[]
    for row in c.execute('SELECT * FROM billing_lab_records WHERE company_id=? ORDER BY seq',(co,)):
        seq+=1;sid=row['series_id'];counts[sid]=counts.get(sid,0)+1
        try:
            p=json.loads(row['payload'])
            fields=('company_id','preparation_id','revision','series_id','seq','series_seq','label','created','previous_hash','created_by')
            valid=all(p[k]==row[k] for k in fields) and p['environment']=='ERP360_LAB_ONLY' and p['snapshot']['number'] is None and p['snapshot']['status']=='borrador_no_fiscal'
            if not valid or canonical(p)!=row['payload'] or digest(row['payload'])!=row['hash']:issues.append({'seq':row['seq'],'problem':'Contenido o huella inconsistente'})
        except (ValueError,TypeError,KeyError):issues.append({'seq':row['seq'],'problem':'Contenido inválido'})
        if row['seq']!=seq or row['previous_hash']!=prior or row['series_seq']!=counts[sid]:issues.append({'seq':row['seq'],'problem':'Ruptura de secuencia o encadenamiento'})
        if row['created']<last_date:issues.append({'seq':row['seq'],'problem':'Orden temporal incorrecto'})
        prior=row['hash'];last_date=row['created']
    return {'ok':not issues,'count':seq,'head':prior,'issues':issues,'environment':'LAB_ONLY'}

def listing(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'facturacion')
        return rows(c,'SELECT id,preparation_id,revision,seq,label,created,previous_hash,hash FROM billing_lab_records WHERE company_id=? ORDER BY seq DESC LIMIT 200',(co,))

def verify(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');permit(c,auth(c,r),co,'facturacion');return check(c,co)

def detail(co:int,i:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'facturacion');x=one(c,'SELECT * FROM billing_lab_records WHERE company_id=? AND id=?',(co,i))
        return {**dict(x),'payload':json.loads(x['payload'])}

def append(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True)
        x=one(c,'SELECT * FROM invoice_preparations WHERE company_id=? AND id=?',(co,i))
        rev=d.get('revision')
        if type(rev) is not int or rev!=x['revision']:raise HTTPException(409,'Revisión obsoleta')
        s=json.loads(x['snapshot'])
        if s.get('number') is not None or s.get('status')!='borrador_no_fiscal':raise HTTPException(409,'Solo borradores no fiscales')
        if not check(c,co)['ok']:raise HTTPException(409,'Cadena de laboratorio inconsistente')
        old=c.execute('SELECT id FROM billing_lab_records WHERE company_id=? AND preparation_id=? AND revision=?',(co,i,rev)).fetchone()
        if old:return {'id':old[0],'replayed':True}
        previous=c.execute('SELECT seq,hash,created FROM billing_lab_records WHERE company_id=? ORDER BY seq DESC LIMIT 1',(co,)).fetchone()
        seq=previous['seq']+1 if previous else 1
        ordinal=c.execute('SELECT COALESCE(MAX(series_seq),0)+1 FROM billing_lab_records WHERE company_id=? AND series_id=?',(co,x['series_id'])).fetchone()[0]
        created=datetime.now(timezone.utc).isoformat(timespec='microseconds')
        if previous and created<previous['created']:raise HTTPException(409,'Reloj del servidor atrasado')
        label=f"LAB-{s['series']['code']}-{s['series']['year']}-{ordinal:06d}"
        p=dict(environment='ERP360_LAB_ONLY',company_id=co,preparation_id=i,revision=rev,series_id=x['series_id'],seq=seq,series_seq=ordinal,label=label,created=created,previous_hash=previous['hash'] if previous else '',created_by=u['id'],snapshot=s)
        payload=canonical(p);h=digest(payload)
        j=c.execute("""INSERT INTO billing_lab_records(company_id,preparation_id,revision,series_id,seq,series_seq,label,created,previous_hash,hash,payload,created_by) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(co,i,rev,x['series_id'],seq,ordinal,label,created,p['previous_hash'],h,payload,u['id'])).lastrowid
        audit(c,u,co,'billing.lab.append',j);return {'id':j,'replayed':False}
