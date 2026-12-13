"""Experimental offline license store. Advisory only; no ERP data or access changes."""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from license_verify import verify,read_limited,MAX_BYTES,LicenseError
import deploy

TRUST='license-trust.pem'
DOCUMENT='license.json'

def public(raw):
    if len(raw)>MAX_BYTES:raise LicenseError('Clave pública demasiado grande')
    key=serialization.load_pem_public_key(raw)
    if not isinstance(key,Ed25519PublicKey):raise LicenseError('Se requiere clave pública Ed25519')
    return key

def fingerprint(key):
    return hashlib.sha256(key.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()

def trust(root,source,expected,confirm=False):
    if not confirm:raise LicenseError('Se requiere confirmación explícita')
    root=Path(root).resolve()
    if not isinstance(expected,str) or not re.fullmatch(r'[0-9a-fA-F]{64}',expected):raise LicenseError('Huella SHA-256 inválida')
    key=public(read_limited(source))
    if fingerprint(key)!=expected.lower():raise LicenseError('La huella de clave pública no coincide')
    with deploy.locked(root):
        deploy.active(root)
        dest=root/TRUST
        if dest.exists() or dest.is_symlink():raise LicenseError('Ya existe una clave fijada; no se permite sustituirla')
        fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        try:
            with os.fdopen(fd,'wb') as stream:
                stream.write(key.public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
                stream.flush();os.fsync(stream.fileno())
        except BaseException:
            dest.unlink(missing_ok=True);raise
    return fingerprint(key)

def status(root,today=None):
    root=Path(root).resolve()
    dest=root/DOCUMENT
    anchor=root/TRUST
    if not anchor.exists():return {'state':'untrusted' if dest.exists() else 'no_trust','enforced':False}
    try:
        key=public(read_limited(anchor))
        f=fingerprint(key)
        if not dest.exists():return {'state':'no_license','key_sha256':f,'enforced':False}
        return {**verify(read_limited(dest),key,today),'key_sha256':f,'enforced':False}
    except (OSError,ValueError,TypeError):
        return {'state':'invalid','enforced':False}

def install_license(root,source,confirm=False,today=None):
    if not confirm:raise LicenseError('Se requiere confirmación explícita')
    root=Path(root).resolve()
    raw=read_limited(source)
    with deploy.locked(root):
        deploy.active(root)
        key=public(read_limited(root/TRUST))
        result=verify(raw,key,today)
        if result['state']!='valid':raise LicenseError('Solo se puede importar una licencia vigente; se conserva la existente')
        dest=root/DOCUMENT
        if dest.is_symlink():raise LicenseError('Destino de licencia no válido')
        fd,name=tempfile.mkstemp(prefix='license-',suffix='.tmp',dir=root)
        tmp=Path(name)
        try:
            with os.fdopen(fd,'wb') as stream:
                stream.write(raw);stream.flush();os.fsync(stream.fileno())
            os.replace(tmp,dest)
        finally:tmp.unlink(missing_ok=True)
    return {**result,'key_sha256':fingerprint(key),'enforced':False}

def main():
    parser=argparse.ArgumentParser(description='ERP360 licencia offline experimental')
    parser.add_argument('action',choices=['status','trust','import'])
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--source',type=Path)
    parser.add_argument('--fingerprint')
    parser.add_argument('--confirm',action='store_true')
    a=parser.parse_args()
    try:
        if a.action=='status':result=status(a.target)
        elif a.action=='trust':
            if not a.source:raise LicenseError('Falta la clave pública')
            result={'key_sha256':trust(a.target,a.source,a.fingerprint,a.confirm),'enforced':False}
        else:
            if not a.source:raise LicenseError('Falta la licencia')
            result=install_license(a.target,a.source,a.confirm)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,TypeError,RuntimeError) as exc:
        print('Licencia:',exc,file=sys.stderr);return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
