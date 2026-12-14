"""Offline planned update-key rotation, not recovery of a lost or compromised key."""
import argparse
import base64
import hashlib
import json
import sqlite3
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

import update_center as u
import update_store as s

DOMAIN=b'ERP360-LOCAL-KEY-ROTATION-V1\x00'
FIELDS={'format','product','channel','sequence','previous_fingerprint',
        'next_fingerprint','next_public_key','published_on','expires_on'}

def canonical(payload):
    return DOMAIN+json.dumps(payload,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')

def signature(value):
    if not u.matches(value,r'[A-Za-z0-9+/]{86}=='):
        raise u.UpdateError('Firma de transición inválida')
    raw=base64.b64decode(value,validate=True)
    if len(raw)!=64 or base64.b64encode(raw).decode('ascii')!=value:
        raise u.UpdateError('Firma de transición no canónica')
    return raw

def rotation(raw,state,old_key,expected_fingerprint,now):
    if not isinstance(raw,bytes) or not 1<=len(raw)<=u.MAX_MANIFEST:
        raise u.UpdateError('Documento de transición inválido')
    envelope=s.decode(raw)
    if not isinstance(envelope,dict) or set(envelope)!={'payload','previous_signature','next_signature'}:
        raise u.UpdateError('Sobre de transición inválido')
    p=envelope['payload']
    if (not isinstance(p,dict) or set(p)!=FIELDS or type(p['format']) is not int or
            p['format']!=1 or p['product']!='ERP360 Local' or p['channel']!='stable'):
        raise u.UpdateError('Campos de transición inválidos')
    if not isinstance(old_key,Ed25519PublicKey) or p['previous_fingerprint']!=state['fingerprint']:
        raise u.UpdateError('Clave anterior distinta de la confianza local')
    if not u.matches(expected_fingerprint,r'[0-9a-f]{64}') or p['next_fingerprint']!=expected_fingerprint:
        raise u.UpdateError('Huella nueva distinta de la obtenida independientemente')
    retired=state.get('retired_fingerprints',[])
    if expected_fingerprint==state['fingerprint'] or expected_fingerprint in retired:
        raise u.UpdateError('No se admite reutilizar una clave actual o retirada')
    if len(retired)>=s.MAX_ROTATIONS:
        raise u.UpdateError('Límite de historial alcanzado; requiere revisión autorizada')
    if u.integer(p['sequence'])<=state['sequence']:
        raise u.UpdateError('Secuencia de transición anterior o repetida')
    start,end=u.date_value(p['published_on']),u.date_value(p['expires_on'])
    if now<u.date_value(state['observed_on']) or not start<=now<=end or (end-start).days>30:
        raise u.UpdateError('Fecha de transición no admitida')
    if not isinstance(p['next_public_key'],str):
        raise u.UpdateError('Clave nueva inválida')
    new_key=u.trusted_key(p['next_public_key'].encode('utf-8'),expected_fingerprint)
    body=canonical(p)
    try:
        old_key.verify(signature(envelope['previous_signature']),body)
        new_key.verify(signature(envelope['next_signature']),body)
    except InvalidSignature as exc:
        raise u.UpdateError('No se verifican ambas firmas de transición') from exc
    return {**state,'format':2,'public_key':new_key.public_bytes(
                serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode('ascii'),
            'fingerprint':expected_fingerprint,'sequence':p['sequence'],
            'manifest_sha256':None,'observed_on':now.isoformat(),
            'retired_fingerprints':[*retired,state['fingerprint']],
            'rotation_sha256':hashlib.sha256(body).hexdigest()}

def rotate(root,document,expected_fingerprint,*,confirm=False,today=None):
    """Atomic planned transition under maintenance lock; never changes SQLite."""
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de rotación')
    now=s.current_date(today)
    with s.maintenance(root) as root:
        s.installation(root)
        state,key=s.load(root)
        updated=rotation(u.read_small(document),state,key,expected_fingerprint,now)
        s.save(root,updated)
        return {'previous_fingerprint':state['fingerprint'],'fingerprint':updated['fingerprint'],
                'sequence':updated['sequence'],'observed_version':updated['observed_version'],
                'rotation_sha256':updated['rotation_sha256'],
                'installation_authorized':False,'installed':False}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--document',type=Path,required=True)
    parser.add_argument('--fingerprint',required=True)
    parser.add_argument('--confirm',action='store_true')
    a=parser.parse_args()
    try:
        result=rotate(a.target,a.document,a.fingerprint,confirm=a.confirm)
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (OSError,ValueError,RuntimeError,sqlite3.Error) as exc:
        parser.exit(1,f'Rotación rechazada: {exc}\n')
    return 0

if __name__=='__main__':
    raise SystemExit(main())
