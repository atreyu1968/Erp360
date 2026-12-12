"""Export and offline verification of synthetic issuance evidence; no database import."""
import argparse,io,json,re,zipfile
from pathlib import Path
from fastapi import Request,Response,HTTPException
from fiscal_issuance_lab import access,check,canonical,digest,hash_fields,xml_bytes
from fiscal_lab_pdf import archive_check
from verifactu_test import fingerprint

LIMIT=500
MAX_BYTES=64*1024*1024
FORMAT='ERP360-LAB-ARCHIVE-1'

def register_export(g):
    globals().update({k:g[k] for k in ('app','db')})
    # Two segments after issuance-lab: no collision with /{i}.
    app.add_api_route('/api/c/{co}/billing/issuance-lab/archive/zip',export_zip,methods=['GET'])

def make_zip(c,co):
    count=c.execute('SELECT COUNT(*) FROM fiscal_lab_issues WHERE company_id=?',(co,)).fetchone()[0]
    if count>LIMIT:raise HTTPException(413,'El expediente supera 500 registros; usa la copia de seguridad local')
    result=check(c,co)
    if not result['ok'] or archive_check(c,co):raise HTTPException(409,'Expediente de ensayo inconsistente')
    out=io.BytesIO()
    manifest={'format':FORMAT,'environment':'SYNTHETIC_ISSUANCE_ONLY','transmission':False,'count':count,'head':result['head'],'records':[]}
    size=0
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for x in c.execute("""SELECT i.*,a.pdf,a.sha256 AS pdf_hash,a.origin,a.renderer,a.archived
          FROM fiscal_lab_issues i JOIN fiscal_lab_pdf_archive a ON a.issue_id=i.id
          WHERE i.company_id=? ORDER BY i.seq""",(co,)):
            prefix=f"records/{x['seq']:06d}"
            blobs={'json':x['payload'].encode('utf-8'),'xml':x['xml'],'pdf':x['pdf']}
            size+=sum(len(v) for v in blobs.values())
            if size>MAX_BYTES:raise HTTPException(413,'Expediente demasiado grande; usa la copia local')
            hashes={}
            for ext,data in blobs.items():
                z.writestr(prefix+'.'+ext,data);hashes[ext]=digest(data)
            manifest['records'].append({'seq':x['seq'],'id':x['id'],'kind':x['kind'],'number':x['number'],'hash':x['hash'],'previous_hash':x['previous_hash'],'files':hashes,'pdf_origin':x['origin'],'renderer':x['renderer'],'archived':x['archived']})
        z.writestr('manifest.json',canonical(manifest).encode('utf-8'))
    return out.getvalue()

def export_zip(co:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co);data=make_zip(c,co)
    return Response(data,media_type='application/zip',headers={'Content-Disposition':'attachment; filename="ERP360-EXPEDIENTE-LAB-NO-FISCAL.zip"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

def verify_zip(source):
    """Read bounded members directly, never extract or execute files."""
    try:
        with zipfile.ZipFile(source) as z:
            infos=z.infolist();names=[x.filename for x in infos]
            if len(names)!=len(set(names)) or len(names)>LIMIT*3+1 or sum(x.file_size for x in infos)>MAX_BYTES+1024*1024:raise ValueError('Archivo demasiado grande o duplicado')
            if 'manifest.json' not in names or z.getinfo('manifest.json').file_size>1024*1024:raise ValueError('Manifiesto no válido')
            m=json.loads(z.read('manifest.json'))
            if m['format']!=FORMAT or m['environment']!='SYNTHETIC_ISSUANCE_ONLY' or m['transmission'] is not False:raise ValueError('Formato ajeno al laboratorio')
            records=m['records']
            if not isinstance(records,list) or len(records)!=m['count'] or len(records)>LIMIT:raise ValueError('Recuento incorrecto')
            expected={'manifest.json'};prev=None;originals={};cancelled=set();counts={};last=''
            for seq,x in enumerate(records,1):
                prefix=f'records/{seq:06d}'
                paths={ext:prefix+'.'+ext for ext in ('json','xml','pdf')};expected.update(paths.values())
                blobs={ext:z.read(path) for ext,path in paths.items()}
                if x['seq']!=seq or {k:digest(v) for k,v in blobs.items()}!=x['files'] or not blobs['pdf'].startswith(b'%PDF-'):raise ValueError(f'Fichero alterado en secuencia {seq}')
                p=json.loads(blobs['json']);ident=p['identity'];kind=p['kind'];number=ident['number']
                if p['environment']!='SYNTHETIC_ISSUANCE_ONLY' or kind not in ('alta','anulacion') or canonical(p).encode('utf-8')!=blobs['json'] or kind!=x['kind'] or number!=x['number'] or p['previous']!=prev or p['created']<last or x['previous_hash']!=(prev['hash'] if prev else '') or fingerprint(kind,hash_fields(p))!=x['hash'] or xml_bytes(p,x['hash'])!=blobs['xml']:raise ValueError(f'Cadena inconsistente en secuencia {seq}')
                if type(x['id']) is not int or x['id']<=0:raise ValueError('Identificador no válido')
                if kind=='alta':
                    if p['region'] not in ('IVA','IGIC') or p['rate']!=(7 if p['region']=='IGIC' else 21) or type(p['base_cents']) is not int or not 1<=p['base_cents']<=100000000 or p['tax_cents']!=(p['base_cents']*p['rate']+50)//100:raise ValueError('Importe inconsistente')
                    series=number.rsplit('-',1)[0];counts[series]=counts.get(series,0)+1
                    if number!=f"{series}-{counts[series]:06d}" or not re.fullmatch(r'LAB-(IVA|IGIC)-[0-9]{4}',series) or x['id'] in originals:raise ValueError('Numeración inconsistente')
                    originals[x['id']]=ident
                else:
                    oid=p['original_id']
                    if oid not in originals or oid in cancelled or originals[oid]!=ident:raise ValueError('Anulación inconsistente')
                    cancelled.add(oid)
                prev={'number':number,'issued':ident['issued'],'hash':x['hash']};last=p['created']
            if set(names)!=expected or m['head']!=(prev['hash'] if prev else ''):raise ValueError('Contenido o cabeza de cadena inconsistente')
            return {'ok':True,'count':len(records),'head':m['head'],'authenticity_proven':False,'environment':'LAB_ONLY'}
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError,zipfile.BadZipFile,NotImplementedError) as ex:
        return {'ok':False,'error':str(ex)[:250],'authenticity_proven':False,'environment':'LAB_ONLY'}

if __name__=='__main__':
    p=argparse.ArgumentParser(description='Verificación local de expediente de ensayo; sin extracción ni importación')
    p.add_argument('archive',type=Path);args=p.parse_args()
    result=verify_zip(args.archive);print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(0 if result['ok'] else 1)
