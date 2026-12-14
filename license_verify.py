"""Offline Ed25519 license validation prototype. No enforcement or production trust anchor."""
import argparse
import base64
import binascii
import datetime as dt
import json
import re
from pathlib import Path
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

EDITIONS = frozenset({'trial','desktop','professional','server'})
FIELDS = frozenset({'format','product','license_id','edition','not_before','expires_on'})
MAX_BYTES = 16384

class LicenseError(ValueError):
    pass

def unique_object(items):
    result = {}
    for key,value in items:
        if key in result:
            raise LicenseError('Campo duplicado')
        result[key] = value
    return result

def canonical(payload):
    return json.dumps(payload,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')

def date_value(value):
    if not isinstance(value,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',value):
        raise LicenseError('Fecha inválida')
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise LicenseError('Fecha inválida') from exc

def verify(raw,public_key,today=None):
    """Return verified claims and state; caller supplies a trusted public key.
    Dates are inclusive UTC calendar dates. Expiry is advisory only.
    """
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:
        raise LicenseError('Licencia demasiado grande o inválida')
    if not isinstance(public_key,Ed25519PublicKey):
        raise LicenseError('Se requiere una clave pública Ed25519 de confianza')
    try:
        envelope=json.loads(raw.decode('utf-8'),object_pairs_hook=unique_object)
        if not isinstance(envelope,dict) or set(envelope)!={'payload','signature'}:
            raise LicenseError('Formato de licencia inválido')
        payload=envelope['payload']
        if not isinstance(payload,dict) or set(payload)!=FIELDS:
            raise LicenseError('Campos de licencia inválidos')
        if type(payload['format']) is not int or payload['format']!=1 or payload['product']!='ERP360 Local':
            raise LicenseError('Producto o formato no admitido')
        if not isinstance(payload['license_id'],str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',payload['license_id']):
            raise LicenseError('Identificador inválido')
        if not isinstance(payload['edition'],str) or payload['edition'] not in EDITIONS:
            raise LicenseError('Edición no admitida')
        start=date_value(payload['not_before'])
        end=date_value(payload['expires_on']) if payload['expires_on'] is not None else None
        if end is not None and end<start:
            raise LicenseError('Periodo inválido')
        if payload['edition']=='trial' and end is None:
            raise LicenseError('La evaluación requiere vencimiento')
        signature=base64.b64decode(envelope['signature'],validate=True)
        if len(signature)!=64:
            raise LicenseError('Firma inválida')
        public_key.verify(signature,canonical(payload))
    except InvalidSignature as exc:
        raise LicenseError('Firma no válida') from exc
    except (UnicodeError,TypeError,KeyError,binascii.Error,ValueError,RecursionError) as exc:
        if isinstance(exc,LicenseError):raise
        raise LicenseError('Licencia inválida') from exc
    now=today if today is not None else dt.datetime.now(dt.timezone.utc).date()
    state='not_yet_valid' if now<start else 'expired' if end is not None and now>end else 'valid'
    return {'state':state,**payload}

def read_limited(path):
    with Path(path).open('rb') as stream:
        return stream.read(MAX_BYTES+1)

def main():
    parser=argparse.ArgumentParser(description='ERP360 verificador de licencia experimental (sin bloqueo)')
    parser.add_argument('license',type=Path)
    parser.add_argument('--trusted-key',type=Path,required=True,help='Clave pública verificada por el operador')
    args=parser.parse_args()
    try:
        key=serialization.load_pem_public_key(read_limited(args.trusted_key))
        result=verify(read_limited(args.license),key)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 0 if result['state']=='valid' else 2
    except (OSError,ValueError,TypeError) as exc:
        print('Licencia no verificada:',exc)
        return 1

if __name__=='__main__':raise SystemExit(main())
