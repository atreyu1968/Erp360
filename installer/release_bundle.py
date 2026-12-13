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

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--incoming',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--source-sha',required=True)
    parser.add_argument('--run-id',required=True)
    parser.add_argument('--run-attempt',required=True)
    a=parser.parse_args()
    actual=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    if actual!=a.source_sha:raise ValueError('Checkout distinto de la revisión de la ejecución')
    version,schema=metadata(ROOT)
    print(json.dumps(assemble(a.incoming,a.output,version,schema,a.source_sha,a.run_id,a.run_attempt),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
