"""Build a factual redistribution inventory; not a legal licence determination."""
import argparse
import email
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

def sha256(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def inventory(requirements, edition, wheels=None, runtime=None):
    if edition not in ('online','offline','portable'):
        raise ValueError('Edición desconocida')
    direct={}
    for line in Path(requirements).read_text(encoding='utf-8').splitlines():
        line=line.strip()
        if not line or line.startswith('#'):
            continue
        match=re.fullmatch(r'([A-Za-z0-9_.-]+)==([^\s;]+)',line)
        if not match:
            raise ValueError('Dependencia directa no fijada: '+line)
        name=re.sub(r'[-_.]+','-',match[1]).lower()
        if name in direct:raise ValueError('Dependencia directa duplicada')
        direct[name]=match[2]
    items=[]
    seen={}
    runtime_info=None
    if edition!='online':
        if wheels is None or runtime is None:
            raise ValueError('Faltan ruedas o runtime')
        for path in sorted(Path(wheels).glob('*.whl')):
            with zipfile.ZipFile(path) as z:
                metadata=[n for n in z.namelist() if re.fullmatch(r'[^/]+\.dist-info/METADATA',n)]
                if len(metadata)!=1:raise ValueError('METADATA ambiguo: '+path.name)
                m=email.message_from_bytes(z.read(metadata[0]))
                name=m.get('Name')
                version=m.get('Version')
                if not name or not version:raise ValueError('Rueda sin identidad')
                canonical=re.sub(r'[-_.]+','-',name).lower()
                if canonical in seen:raise ValueError('Ruedas duplicadas: '+name)
                seen[canonical]=version
                prefix=metadata[0].rsplit('/',1)[0]+'/'
                notices=sorted(n for n in z.namelist() if not n.endswith('/') and n.startswith(prefix) and (
                    n[len(prefix):].lower().startswith('licenses/') or
                    re.match(r'(?i)^(licen[cs]e|copying|notice|copyright|authors)([._-]|$)',n[len(prefix):])))
                items.append({'name':name,'version':version,'direct':canonical in direct,
                    'wheel':path.name,'sha256':sha256(path),
                    'declared_license_expression':m.get('License-Expression'),
                    'declared_license':m.get('License'),
                    'license_classifiers':[c for c in m.get_all('Classifier',[]) if c.startswith('License ::')],
                    'declared_license_files':m.get_all('License-File',[]),
                    'notice_paths_in_wheel':notices})
        if any(seen.get(k)!=v for k,v in direct.items()):
            raise ValueError('Ruedas no cubren dependencias directas fijadas')
        license_path=Path(runtime)/'LICENSE.txt'
        if not license_path.is_file():raise ValueError('Falta licencia del runtime')
        runtime_info={'python_version':sys.version.split()[0],
            'license_path':'LICENSE.txt','license_sha256':sha256(license_path),
            'scope':'CPython privado; revisar también Tcl/Tk, SQLite, OpenSSL, pip/ensurepip y bibliotecas nativas'}
    elif wheels is not None or runtime is not None:
        raise ValueError('Online no incluye runtime ni ruedas')
    return {'format_version':1,'product':'ERP360 Local','edition':edition,
        'direct_requirements':direct,'wheel_components':items,'private_runtime':runtime_info,
        'resolution':'install-time' if edition=='online' else 'bundled-wheel-inputs',
        'review_required':True,'commercial_clearance':False,
        'limitations':['Metadatos declarados por proveedores, no dictamen jurídico.',
          'No es SBOM completa: revisar componentes nativos, fuentes, recursos, instalador y activos.',
          'Online: dependencias transitivas se resuelven al instalar; inventariar entorno final.',
          'Offline/Portable: inventario de ruedas de entrada; verificar avisos y bibliotecas del paquete final.']}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--requirements',required=True,type=Path)
    p.add_argument('--edition',required=True,choices=('online','offline','portable'))
    p.add_argument('--wheels',type=Path)
    p.add_argument('--runtime',type=Path)
    p.add_argument('--output',required=True,type=Path)
    a=p.parse_args()
    result=inventory(a.requirements,a.edition,a.wheels,a.runtime)
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
        f.write('\n')

if __name__=='__main__':main()
