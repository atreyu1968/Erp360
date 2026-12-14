"""Assemble an unsigned same-workflow-run ERP360 Local test candidate."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
GROUPS={'online':'ERP360-Local-Windows-Setup-online-unsigned',
        'offline':'ERP360-Local-Windows-Setup-offline-unsigned',
        'portable':'ERP360-Local-Portable-Windows-x64-unsigned'}

def sha256(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def metadata(root):
    version=re.search(r"version='([A-Za-z0-9._-]+)'",(root/'app.py').read_text(encoding='utf-8'))
    schema=re.search(r'(?m)^SCHEMA=([0-9]+)[ \t]*$',(root/'deploy.py').read_text(encoding='utf-8'))
    if not version or not schema:raise ValueError('Metadatos no encontrados')
    return version.group(1),int(schema.group(1))

def assemble(incoming,output,version,schema,source_sha,run_id,run_attempt):
    incoming=Path(incoming);output=Path(output)
    if not re.fullmatch(r'[0-9a-f]{40}',source_sha):raise ValueError('SHA inválido')
    if not re.fullmatch(r'[A-Za-z0-9._-]+',version):raise ValueError('Versión inválida')
    if not re.fullmatch(r'[0-9]+',str(run_id)) or not re.fullmatch(r'[0-9]+',str(run_attempt)):
        raise ValueError('Ejecución inválida')
    expected={'online':f'ERP360-Local-Setup-{version}.exe','offline':f'ERP360-Local-Setup-{version}-Offline.exe','portable':f'ERP360-Local-Portable-{version}-x64.zip'}
    verified=[]
    for edition,group in GROUPS.items():
        name=expected[edition];folder=incoming/group
        package=folder/name;checksum=folder/(name+'.sha256')
        if not package.is_file() or package.is_symlink() or not checksum.is_file() or checksum.is_symlink():
            raise ValueError('Falta el paquete o su suma: '+edition)
        if {p.name for p in folder.iterdir()}!={name,name+'.sha256'}:raise ValueError('Contenido inesperado: '+edition)
        fields=checksum.read_text(encoding='ascii').strip().split()
        actual=sha256(package)
        if len(fields)!=2 or fields[0].lower()!=actual or fields[1]!=name:raise ValueError('SHA-256 no coincide: '+edition)
        if package.stat().st_size==0:raise ValueError('Paquete vacío')
        verified.append((edition,package,actual))
    output.mkdir(parents=True,exist_ok=False)
    try:
        entries=[]
        for edition,package,digest in verified:
            dest=output/package.name;shutil.copyfile(package,dest)
            if sha256(dest)!=digest:raise ValueError('Error de copia: '+edition)
            entries.append({'edition':edition,'filename':dest.name,'sha256':digest,'bytes':dest.stat().st_size})
        manifest={'product':'ERP360 Local','version':version,'schema':schema,'source_commit':source_sha,
                  'workflow_run_id':str(run_id),'workflow_run_attempt':str(run_attempt),
                  'distribution':'unsigned-test-candidate','commercial_ready':False,'packages':entries}
        (output/'MANIFEST.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (output/'SHA256SUMS.txt').write_text(''.join(f"{e['sha256']}  {e['filename']}\n" for e in entries),encoding='ascii')
        return manifest
    except BaseException:
        shutil.rmtree(output);raise

def verify_candidate(folder, expected_commit):
    """Check a downloaded candidate against an independently obtained commit.

    This detects inconsistent or corrupted packages, not malicious replacements
    of both manifest and packages. It is not a digital signature check.
    """
    folder=Path(folder)
    if not re.fullmatch(r'[0-9a-f]{40}',expected_commit):
        raise ValueError('Revisión esperada inválida')
    def regular(name):
        p=folder/name
        if p.is_symlink() or not p.is_file():
            raise ValueError('Falta fichero regular: '+name)
        return p
    def unique_keys(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Clave JSON duplicada: '+key)
            result[key]=value
        return result
    manifest_path=regular('MANIFEST.json')
    if manifest_path.stat().st_size>65536:raise ValueError('Manifiesto demasiado grande')
    m=json.loads(manifest_path.read_text(encoding='utf-8'),object_pairs_hook=unique_keys)
    if not isinstance(m,dict) or set(m)!={'product','version','schema','source_commit','workflow_run_id','workflow_run_attempt','distribution','commercial_ready','packages'}:
        raise ValueError('Estructura de manifiesto inválida')
    if m['product']!='ERP360 Local' or m['distribution']!='unsigned-test-candidate' or m['commercial_ready'] is not False:
        raise ValueError('No es un candidato de ensayo Local sin firma')
    if m['source_commit']!=expected_commit:raise ValueError('Revisión distinta de la esperada')
    version=m['version']
    if not isinstance(version,str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,80}',version):
        raise ValueError('Versión inválida')
    if type(m['schema']) is not int or m['schema']<1:raise ValueError('Esquema inválido')
    for key in ('workflow_run_id','workflow_run_attempt'):
        if not isinstance(m[key],str) or not re.fullmatch(r'[0-9]{1,30}',m[key]):
            raise ValueError('Identificador de ejecución inválido')
    expected={'online':f'ERP360-Local-Setup-{version}.exe','offline':f'ERP360-Local-Setup-{version}-Offline.exe','portable':f'ERP360-Local-Portable-{version}-x64.zip'}
    if not isinstance(m['packages'],list) or len(m['packages'])!=3:
        raise ValueError('Se requieren exactamente tres paquetes')
    seen=set()
    lines=[]
    for e in m['packages']:
        if not isinstance(e,dict) or set(e)!={'edition','filename','sha256','bytes'}:
            raise ValueError('Entrada de paquete inválida')
        edition=e['edition']
        if not isinstance(edition,str) or edition not in expected or edition in seen or e['filename']!=expected[edition]:
            raise ValueError('Edición o nombre de paquete inválido')
        seen.add(edition)
        digest=e['sha256']
        if not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest) or type(e['bytes']) is not int or e['bytes']<=0:
            raise ValueError('Metadatos de paquete inválidos')
        p=regular(expected[edition])
        if p.stat().st_size!=e['bytes'] or sha256(p)!=digest:
            raise ValueError('Paquete alterado o incompleto: '+edition)
        lines.append(f"{digest}  {p.name}")
    checksum=regular('SHA256SUMS.txt')
    if checksum.stat().st_size>65536:raise ValueError('Listado de sumas demasiado grande')
    if sorted(checksum.read_text(encoding='ascii').splitlines())!=sorted(lines):
        raise ValueError('SHA256SUMS.txt no coincide con el manifiesto')
    if {p.name for p in folder.iterdir()}!={*expected.values(),'MANIFEST.json','SHA256SUMS.txt'}:
        raise ValueError('Contenido inesperado en candidato')
    return m

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify',type=Path,help='Verificar carpeta descargada sin ejecutar binarios')
    parser.add_argument('--incoming',type=Path)
    parser.add_argument('--output',type=Path)
    parser.add_argument('--source-sha',required=True)
    parser.add_argument('--run-id')
    parser.add_argument('--run-attempt')
    a=parser.parse_args()
    if a.verify is not None:
        if any(x is not None for x in (a.incoming,a.output,a.run_id,a.run_attempt)):
            parser.error('--verify no admite parámetros de ensamblado')
        print(json.dumps(verify_candidate(a.verify,a.source_sha),ensure_ascii=False,indent=2))
        print('Integridad comprobada; candidato sin firma, no autorizado para uso comercial.')
        return
    if any(x is None for x in (a.incoming,a.output,a.run_id,a.run_attempt)):
        parser.error('Faltan parámetros de ensamblado')
    actual=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if actual!=a.source_sha:raise ValueError('Checkout distinto de la revisión de la ejecución')
    version,schema=metadata(ROOT)
    assemble(a.incoming,a.output,version,schema,a.source_sha,a.run_id,a.run_attempt)
    print(json.dumps(verify_candidate(a.output,a.source_sha),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
