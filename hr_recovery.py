"""Read-only aggregate HR recovery verification, intended for a consistent restored copy."""
import argparse,hashlib,json,sqlite3
from pathlib import Path
from contextlib import closing
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from hr_private import master,check_key,decrypt
from hr_documents import derive,aad as document_aad,validate_pdf
from hr_security import aad as mfa_aad
from integrity_report import inspect

def verify(path):
    path=Path(path).resolve()
    if not path.is_file():raise ValueError('Copia no encontrada')
    report=inspect(path)
    if not report['ok']:raise ValueError('Integridad estructural no superada')
    counts={}
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as c:
        c.row_factory=sqlite3.Row;c.execute('BEGIN')
        for t in ('hr_private_records','hr_document_versions','hr_portal_mfa','hr_period_events'):
            counts[t]=c.execute('SELECT COUNT(*) FROM '+t).fetchone()[0]
        if any(counts[t] for t in ('hr_private_records','hr_document_versions','hr_portal_mfa')) or c.execute('SELECT 1 FROM hr_private_key_check').fetchone():
            k=master();check_key(c,k)
            for x in c.execute('SELECT * FROM hr_private_records'):decrypt(x['company_id'],x['worker_id'],x,k)
            dk=derive(k)
            for x in c.execute('SELECT * FROM hr_document_versions'):
                validate_pdf(AESGCM(dk).decrypt(x['nonce'],x['ciphertext'],document_aad(x['company_id'],x['worker_id'],x['document_id'],x['version'])))
            mk=HKDF(algorithm=hashes.SHA256(),length=32,salt=None,info=b'ERP360/HR_PORTAL_MFA/v1').derive(k)
            for x in c.execute('SELECT * FROM hr_portal_mfa'):
                if len(AESGCM(mk).decrypt(x['nonce'],x['ciphertext'],mfa_aad(x['company_id'],x['worker_id'])))!=20:raise ValueError('Segundo factor incoherente')
        for x in c.execute("SELECT snapshot,digest,month,revision FROM hr_period_events WHERE state='closed'"):
            if hashlib.sha256(x['snapshot'].encode()).hexdigest()!=x['digest']:raise ValueError('Cierre no verificable')
            d=json.loads(x['snapshot'])
            if d['month']!=x['month'] or d['revision']!=x['revision']:raise ValueError('Metadatos de cierre incoherentes')
    return {'ok':True,'schema':report['schema'],'verified':counts,'production_ready':False}
if __name__=='__main__':
    p=argparse.ArgumentParser(description='Verificar copia restaurada sin extraer secretos ni documentos')
    p.add_argument('database',type=Path);a=p.parse_args()
    try:print(json.dumps(verify(a.database),ensure_ascii=False))
    except Exception:raise SystemExit('Verificación no superada; revisar integridad, versión y clave externa.')
