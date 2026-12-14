"""Experimental offline update verification; never installs or executes a package."""
import argparse
import base64
import binascii
import datetime as dt
import hashlib
import json
import os
import re
import stat
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

DOMAIN=b'ERP360-LOCAL-UPDATE-V1\x00'
MAX_MANIFEST=65536
MAX_PACKAGE=2*1024**3
FIELDS=frozenset({'format','product','channel','sequence','version','source_commit',
                  'published_on','expires_on','min_schema','max_schema','target_schema','packages'})
EDITIONS={'online','offline','portable'}

class UpdateError(ValueError):
    pass

def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise UpdateError('Campo JSON duplicado')
        result[key]=value
    return result

def canonical(payload):
    return DOMAIN+json.dumps(payload,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')

def integer(value,minimum=1,maximum=2**53-1):
    if type(value) is not int or not minimum<=value<=maximum:
        raise UpdateError('Entero fuera de rango')
    return value

def matches(value,pattern):
    return isinstance(value,str) and re.fullmatch(pattern,value) is not None

def version_key(value):
    if not isinstance(value,str):
        raise UpdateError('Versión inválida')
    m=re.fullmatch(r'(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})\.(0|[1-9][0-9]{0,5})(?:-(alpha|beta|rc)\.(0|[1-9][0-9]{0,5}))?',value)
    if not m:
        raise UpdateError('Versión no admitida')
    return (*map(int,m.group(1,2,3)),{'alpha':0,'beta':1,'rc':2,None:3}[m[4]],int(m[5] or 0))

def date_value(value):
    if not matches(value,r'[0-9]{4}-[0-9]{2}-[0-9]{2}'):
        raise UpdateError('Fecha inválida')
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise UpdateError('Fecha inválida') from exc

def expected_names(version):
    return {'online':f'ERP360-Local-Setup-{version}.exe',
            'offline':f'ERP360-Local-Setup-{version}-Offline.exe',
            'portable':f'ERP360-Local-Portable-{version}-x64.zip'}

def trusted_key(raw,expected_fingerprint):
    if not isinstance(raw,bytes) or len(raw)>MAX_MANIFEST or not matches(expected_fingerprint,r'[0-9a-f]{64}'):
        raise UpdateError('Clave o huella inválida')
    try:
        key=serialization.load_pem_public_key(raw)
    except (ValueError,TypeError) as exc:
        raise UpdateError('Clave inválida') from exc
    if not isinstance(key,Ed25519PublicKey):
        raise UpdateError('Se requiere Ed25519')
    actual=hashlib.sha256(key.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
    if actual!=expected_fingerprint:
        raise UpdateError('Huella de confianza distinta')
    return key

def verify(raw,key,*,installed_version,installed_schema,last_sequence,today=None):
    """Verify signed claims and compatibility. Caller supplies trusted local state.
    
    Sequence floor must survive reinstalls; this prototype does not persist it.
    Date and version checks are not a secure time source or anti-tamper guarantee.
    """
    if not isinstance(raw,bytes) or not 1<=len(raw)<=MAX_MANIFEST:
        raise UpdateError('Manifiesto demasiado grande o vacío')
    if not isinstance(key,Ed25519PublicKey):
        raise UpdateError('Clave pública no admitida')
    try:
        envelope=json.loads(raw.decode('utf-8'),object_pairs_hook=unique)
        if not isinstance(envelope,dict) or set(envelope)!={'payload','signature'}:
            raise UpdateError('Sobre inválido')
        p=envelope['payload']
        if not isinstance(p,dict) or set(p)!=FIELDS:
            raise UpdateError('Campos inválidos')
        if type(p['format']) is not int or p['format']!=1 or p['product']!='ERP360 Local' or p['channel']!='stable':
            raise UpdateError('Formato, producto o canal no admitido')
        if not matches(envelope['signature'],r'[A-Za-z0-9+/]{86}=='):
            raise UpdateError('Firma inválida')
        signature=base64.b64decode(envelope['signature'],validate=True)
        if len(signature)!=64 or base64.b64encode(signature).decode('ascii')!=envelope['signature']:
            raise UpdateError('Firma no canónica')
        key.verify(signature,canonical(p))
        if version_key(p['version'])[3]!=3:
            raise UpdateError('El canal estable exige versión final')
        if version_key(p['version'])<=version_key(installed_version):
            raise UpdateError('No es una versión posterior')
        if integer(p['sequence'])<=integer(last_sequence,minimum=0):
            raise UpdateError('Secuencia repetida o anterior')
        if not matches(p['source_commit'],r'[0-9a-f]{40}'):
            raise UpdateError('Revisión inválida')
        start,end=date_value(p['published_on']),date_value(p['expires_on'])
        now=today if today is not None else dt.datetime.now(dt.timezone.utc).date()
        if type(now) is not dt.date or not start<=now<=end or (end-start).days>90:
            raise UpdateError('Vigencia no admitida')
        low,high,target=(integer(p[k],maximum=2147483647) for k in ('min_schema','max_schema','target_schema'))
        current=integer(installed_schema,maximum=2147483647)
        if not low<=current<=high<=target:
            raise UpdateError('Esquema incompatible o regresivo')
        packages=p['packages']
        if not isinstance(packages,list) or len(packages)!=3:
            raise UpdateError('Se requieren exactamente tres paquetes')
        names=expected_names(p['version'])
        seen=set()
        for item in packages:
            if not isinstance(item,dict) or set(item)!={'edition','filename','bytes','sha256'}:
                raise UpdateError('Paquete inválido')
            edition=item['edition']
            if not isinstance(edition,str) or edition not in EDITIONS or edition in seen or item['filename']!=names[edition]:
                raise UpdateError('Edición o nombre inválido')
            seen.add(edition)
            integer(item['bytes'],maximum=MAX_PACKAGE)
            if not matches(item['sha256'],r'[0-9a-f]{64}'):
                raise UpdateError('Hash inválido')
        return p
    except InvalidSignature as exc:
        raise UpdateError('Firma no válida') from exc
    except (UnicodeError,TypeError,KeyError,binascii.Error,ValueError,RecursionError) as exc:
        if isinstance(exc,UpdateError):
            raise
        raise UpdateError('Manifiesto inválido') from exc

def regular(path):
    s=path.lstat()
    if not stat.S_ISREG(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:
        raise UpdateError('Se requiere archivo regular sin enlaces')
    return s

def read_small(path):
    path=Path(path)
    regular(path)
    with path.open('rb') as f:
        return f.read(MAX_MANIFEST+1)

def verify_package(folder,payload,edition):
    """Check selected package bytes; no extraction or execution.
    
    Use a private local directory inaccessible to untrusted writers. The return
    value is only a point-in-time observation, not an authorization to execute.
    """
    if edition not in EDITIONS:
        raise UpdateError('Edición inválida')
    folder=Path(folder)
    s=folder.lstat()
    if not stat.S_ISDIR(s.st_mode) or getattr(s,'st_file_attributes',0)&0x400:
        raise UpdateError('Directorio no admitido')
    item=next(e for e in payload['packages'] if e['edition']==edition)
    name=expected_names(payload['version'])[edition]
    if item['filename']!=name:
        raise UpdateError('Nombre inesperado')
    path=folder/name
    before=regular(path)
    if before.st_size!=item['bytes']:
        raise UpdateError('Tamaño distinto')
    digest=hashlib.sha256()
    remaining=item['bytes']
    with path.open('rb') as f:
        opened=os.fstat(f.fileno())
        if not os.path.samestat(before,opened) or opened.st_size!=before.st_size:
            raise UpdateError('Archivo sustituido')
        while remaining:
            block=f.read(min(1024*1024,remaining))
            if not block:
                raise UpdateError('Archivo incompleto')
            digest.update(block)
            remaining-=len(block)
        if f.read(1):
            raise UpdateError('Archivo ampliado')
        after=os.fstat(f.fileno())
    final=regular(path)
    if not os.path.samestat(before,final) or before.st_size!=after.st_size or before.st_mtime_ns!=after.st_mtime_ns or before.st_mtime_ns!=final.st_mtime_ns:
        raise UpdateError('Archivo cambiado durante comprobación')
    if digest.hexdigest()!=item['sha256']:
        raise UpdateError('SHA-256 distinto')
    return {'filename':name,'sha256':digest.hexdigest(),'bytes':item['bytes'],
            'sequence':payload['sequence'],'version':payload['version'],
            'manifest_verified':True,'package_hash_verified':True,
            'authenticode_verified':False,'installation_authorized':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--key',type=Path,required=True)
    parser.add_argument('--fingerprint',required=True)
    parser.add_argument('--installed-version',required=True)
    parser.add_argument('--installed-schema',type=int,required=True)
    parser.add_argument('--last-sequence',type=int,required=True)
    parser.add_argument('--folder',type=Path,required=True)
    parser.add_argument('--edition',choices=sorted(EDITIONS),required=True)
    a=parser.parse_args()
    try:
        key=trusted_key(read_small(a.key),a.fingerprint)
        payload=verify(read_small(a.manifest),key,installed_version=a.installed_version,
                       installed_schema=a.installed_schema,last_sequence=a.last_sequence)
        print(json.dumps(verify_package(a.folder,payload,a.edition),ensure_ascii=False,indent=2))
    except (UpdateError,OSError) as exc:
        parser.exit(1,f'Actualización rechazada: {exc}\n')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
