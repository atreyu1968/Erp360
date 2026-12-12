"""Local DIR3 routing profiles and FACe draft readiness; no live directory or submission."""
import json,re,hashlib
from datetime import date,datetime,timezone
from fastapi import Request,HTTPException
from facturae_inbox import nif

def register_face(g):
    globals().update({k:g[k] for k in ('app','db','auth','role','permit','one','rows','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS face_routes(
          id INTEGER PRIMARY KEY,company_id INTEGER NOT NULL REFERENCES companies(id),
          contact_id INTEGER NOT NULL REFERENCES contacts(id),label TEXT NOT NULL,
          office TEXT NOT NULL,manager TEXT NOT NULL,unit TEXT NOT NULL,
          reviewed TEXT NOT NULL DEFAULT '',active INTEGER NOT NULL DEFAULT 1,
          revision INTEGER NOT NULL DEFAULT 0,reviewed_by INTEGER REFERENCES users(id),
          UNIQUE(company_id,contact_id,office,manager,unit))""")
        c.execute('CREATE INDEX IF NOT EXISTS face_routes_company ON face_routes(company_id,contact_id,active)')
        c.execute('PRAGMA user_version=32')
    g['migrate']=migrate
    for method,path,fn in [('GET','billing/face-routes',listing),('POST','billing/face-routes',create),('PUT','billing/face-routes/{i}',update),('POST','billing/face-check',readiness)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def access(c,r,co,write=False):
    u=auth(c,r);role(c,u,co,{'admin'});permit(c,u,co,'facturacion',write);permit(c,u,co,'clientes',write);return u

def get_fields(d):
    label=value(d,'label',100)
    codes=[value(d,k,9).upper() for k in ('office','manager','unit')]
    if any(not re.fullmatch(r'[A-Z0-9]{9}',x) for x in codes):raise HTTPException(422,'Cada código DIR3 debe tener nueve caracteres alfanuméricos')
    reviewed=value(d,'reviewed',10,False)
    if reviewed:
        try:
            if date.fromisoformat(reviewed).isoformat()!=reviewed or date.fromisoformat(reviewed)>date.today():raise ValueError()
        except ValueError:raise HTTPException(422,'Fecha de revisión manual inválida')
    active=d.get('active',True)
    if type(active) is not bool:raise HTTPException(422,'Estado inválido')
    return label,*codes,reviewed,int(active)

def contact(c,co,i):
    return one(c,"SELECT id,name,tax_id FROM contacts WHERE company_id=? AND id=? AND kind='cliente' AND active=1",(co,i))

def listing(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        return {'routes':rows(c,"""SELECT x.*,t.name AS customer,t.active AS customer_active FROM face_routes x JOIN contacts t ON t.id=x.contact_id AND t.company_id=x.company_id WHERE x.company_id=? ORDER BY t.name,x.label""",(co,)),
                'customers':rows(c,"SELECT id,name,tax_id FROM contacts WHERE company_id=? AND kind='cliente' AND active=1 ORDER BY name",(co,)),
                'drafts':rows(c,"""SELECT p.id,p.revision,d.contact_id,s.code,s.year FROM invoice_preparations p JOIN documents d ON d.id=p.source_id AND d.company_id=p.company_id JOIN invoice_series s ON s.id=p.series_id AND s.company_id=p.company_id WHERE p.company_id=? ORDER BY p.id DESC LIMIT 200""",(co,)),
                'directory':'https://face.gob.es/es/directorio/administraciones','official_verification':False}

def create(co:int,r:Request,d:dict):
    cid=d.get('contact_id')
    if type(cid) is not int:raise HTTPException(422,'Cliente inválido')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True);contact(c,co,cid)
        fields=get_fields(d)
        if c.execute('SELECT 1 FROM face_routes WHERE company_id=? AND contact_id=? AND office=? AND manager=? AND unit=?',(co,cid,*fields[1:4])).fetchone():raise HTTPException(409,'Relación ya existente')
        i=c.execute('INSERT INTO face_routes(company_id,contact_id,label,office,manager,unit,reviewed,active,reviewed_by) VALUES(?,?,?,?,?,?,?,?,?)',(co,cid,*fields,u['id'] if fields[4] else None)).lastrowid
        audit(c,u,co,'face.route.create',i);return {'id':i}

def update(co:int,i:int,r:Request,d:dict):
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co,True)
        x=one(c,'SELECT * FROM face_routes WHERE company_id=? AND id=?',(co,i))
        if type(d.get('revision')) is not int or d['revision']!=x['revision']:raise HTTPException(409,'La relación ha cambiado')
        fields=get_fields(d)
        if fields[5]:contact(c,co,x['contact_id'])
        if c.execute('SELECT 1 FROM face_routes WHERE company_id=? AND contact_id=? AND office=? AND manager=? AND unit=? AND id<>?',(co,x['contact_id'],*fields[1:4],i)).fetchone():raise HTTPException(409,'Relación duplicada')
        if tuple(fields[1:4])!=(x['office'],x['manager'],x['unit']):
            # Changed route requires a fresh explicit manual review, not an inherited date.
            fields=(*fields[:4],'',fields[5])
        c.execute('UPDATE face_routes SET label=?,office=?,manager=?,unit=?,reviewed=?,active=?,reviewed_by=?,revision=revision+1 WHERE company_id=? AND id=?',(*fields,u['id'] if fields[4] else None,co,i))
        audit(c,u,co,'face.route.update',i);return {'ok':True,'revision':x['revision']+1}

def readiness(co:int,r:Request,d:dict):
    rid=d.get('route_id');pid=d.get('preparation_id');rev=d.get('revision')
    if any(type(x) is not int for x in (rid,pid,rev)):raise HTTPException(422,'Selección inválida')
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        route=one(c,'SELECT * FROM face_routes WHERE company_id=? AND id=? AND active=1',(co,rid))
        ct=contact(c,co,route['contact_id'])
        p=one(c,"""SELECT p.*,d.contact_id FROM invoice_preparations p JOIN documents d ON d.id=p.source_id AND d.company_id=p.company_id WHERE p.company_id=? AND p.id=?""",(co,pid))
        if p['revision']!=rev:raise HTTPException(409,'Borrador modificado')
        if p['contact_id']!=ct['id']:raise HTTPException(422,'La relación DIR3 pertenece a otro cliente')
        snap=json.loads(p['snapshot']);warnings=[]
        if snap.get('status')!='borrador_no_fiscal' or snap.get('number') is not None:raise HTTPException(409,'Estado no admitido')
        if not route['reviewed']:warnings.append('RELACION_SIN_REVISION_MANUAL')
        elif (date.today()-date.fromisoformat(route['reviewed'])).days>90:warnings.append('REVISION_MANUAL_ANTIGUA')
        if not ct['tax_id'] or nif(ct['tax_id'])!=nif(snap['customer'].get('tax_id','')):warnings.append('NIF_CLIENTE_CAMBIADO_O_AUSENTE')
        for party in ('issuer','customer'):
            for field in ('name','tax_id','address','city','postcode'):
                if not snap[party].get(field):warnings.append(party.upper()+'_FALTA_'+field.upper())
        if snap['series']['kind']!='ordinaria':warnings.append('TIPO_FACTURA_REQUIERE_REVISION')
        warnings.extend(str(x) for x in snap.get('warnings',[]))
        return {'environment':'DRAFT_ONLY','preparation_id':pid,'revision':rev,'route_id':rid,'route_revision':route['revision'],'customer':ct['name'],'dir3':{'office':route['office'],'manager':route['manager'],'unit':route['unit']},'manual_review':route['reviewed'],'draft_sha256':hashlib.sha256(p['snapshot'].encode('utf-8')).hexdigest().upper(),'warnings':warnings,'blockers':['EMISION_FISCAL_DESHABILITADA','RELACION_NO_VERIFICADA_EN_FACE','FIRMA_OFICIAL_NO_IMPLEMENTADA','XSD_Y_REGLAS_OFICIALES_PENDIENTES'],'submission_ready':False,'transmission':False}
