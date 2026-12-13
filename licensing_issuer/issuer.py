"""Publisher-only experimental license issuer. Never include in client distributions."""
import argparse
import base64
import datetime as dt
import getpass
import json
import os
import sys
import uuid
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from license_verify import EDITIONS,canonical,verify,read_limited

def write_new(path,data,mode=0o600):
    """Exclusive creation, never overwrite a key or issued license."""
    path=Path(path)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,mode)
    try:
        with os.fdopen(fd,'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        path.unlink(missing_ok=True)
        raise

def generate_key(private_path,public_path,passphrase):
    private_path=Path(private_path)
    public_path=Path(public_path)
    if private_path.resolve()==public_path.resolve():
        raise ValueError('Las rutas de clave privada y pública deben ser diferentes')
    if private_path.exists() or public_path.exists() or private_path.is_symlink() or public_path.is_symlink():
        raise FileExistsError('No se sobrescriben claves existentes')
    if not isinstance(passphrase,bytes) or len(passphrase)<16:
        raise ValueError('La frase de protección debe tener al menos 16 bytes')
    key=Ed25519PrivateKey.generate()
    private=key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.BestAvailableEncryption(passphrase))
    public=key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
    write_new(private_path,private)
    try:
        write_new(public_path,public)
    except BaseException:
        private_path.unlink(missing_ok=True)
        raise
    return key.public_key()

def load_private(path,passphrase):
    key=serialization.load_pem_private_key(read_limited(path),password=passphrase)
    if not isinstance(key,Ed25519PrivateKey):
        raise ValueError('La clave privada debe ser Ed25519')
    return key

def issue(key,edition,not_before,expires_on,license_id=None):
    if not isinstance(key,Ed25519PrivateKey):
        raise ValueError('Se requiere clave privada Ed25519')
    payload={'format':1,'product':'ERP360 Local','license_id':license_id or uuid.uuid4().hex,
             'edition':edition,'not_before':not_before,'expires_on':expires_on}
    signature=base64.b64encode(key.sign(canonical(payload))).decode('ascii')
    raw=json.dumps({'payload':payload,'signature':signature},ensure_ascii=True,indent=2).encode('ascii')+b'\n'
    # Verify exactly the bytes to be delivered, including all claim constraints.
    verify(raw,key.public_key())
    return raw

def main():
    parser=argparse.ArgumentParser(description='ERP360 Licensing Center · herramienta del emisor')
    commands=parser.add_subparsers(dest='action',required=True)
    g=commands.add_parser('generate-key',help='Generar par de claves cifrado')
    g.add_argument('--private',type=Path,required=True)
    g.add_argument('--public',type=Path,required=True)
    s=commands.add_parser('issue',help='Firmar una licencia nueva')
    s.add_argument('--private',type=Path,required=True)
    s.add_argument('--edition',choices=sorted(EDITIONS),required=True)
    s.add_argument('--not-before',default=dt.datetime.now(dt.timezone.utc).date().isoformat())
    e=s.add_mutually_exclusive_group(required=True)
    e.add_argument('--expires-on')
    e.add_argument('--perpetual',action='store_true')
    s.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    try:
        phrase=getpass.getpass('Frase de protección de la clave privada: ').encode('utf-8')
        if a.action=='generate-key':
            if phrase!=getpass.getpass('Repita la frase: ').encode('utf-8'):
                raise ValueError('Las frases no coinciden')
            generate_key(a.private,a.public,phrase)
            print('Par de claves generado. Custodie la clave privada y distribuya solo la pública.')
        else:
            key=load_private(a.private,phrase)
            raw=issue(key,a.edition,a.not_before,a.expires_on)
            write_new(a.output,raw)
            print('Licencia emitida:',json.loads(raw)['payload']['license_id'])
    except (OSError,ValueError,TypeError) as exc:
        print('Emisión no completada:',exc,file=sys.stderr)
        return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
