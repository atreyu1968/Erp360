"""Publisher-only commercial register. Separate SQLite database, no ERP business data."""
import argparse
import contextlib
import datetime as dt
import getpass
import hashlib
import json
import os
import sqlite3
import sys
import uuid
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from license_verify import verify,EDITIONS
from licensing_issuer.issuer import issue,load_private,write_new

APP_ID=0x45523336
VERSION=1

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()

def initialize(path):
    path=Path(path)
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with contextlib.closing(sqlite3.connect(path)) as c:
            c.executescript(f"""
                PRAGMA application_id={APP_ID};
                PRAGMA user_version={VERSION};
                PRAGMA foreign_keys=ON;
                CREATE TABLE customers(
                    id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL);
                CREATE TABLE licenses(
                    id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id),
                    edition TEXT NOT NULL, not_before TEXT NOT NULL, expires_on TEXT,
                    key_sha256 TEXT NOT NULL, document BLOB NOT NULL,
                    document_sha256 TEXT NOT NULL, renewed_from TEXT UNIQUE REFERENCES licenses(id),
                    issued_at TEXT NOT NULL);
                CREATE INDEX licenses_customer ON licenses(customer_id);
                CREATE TABLE events(
                    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, subject TEXT NOT NULL,
                    created_at TEXT NOT NULL);
            """)
    except BaseException:
        path.unlink(missing_ok=True)
        raise

@contextlib.contextmanager
def connect(path,write=False):
    uri=Path(path).resolve().as_uri()+'?mode='+('rw' if write else 'ro')
    with contextlib.closing(sqlite3.connect(uri,uri=True,timeout=10)) as c:
        c.row_factory=sqlite3.Row
        if c.execute('PRAGMA application_id').fetchone()[0]!=APP_ID or c.execute('PRAGMA user_version').fetchone()[0]!=VERSION:
            raise ValueError('No es un registro comercial ERP360 compatible')
        c.execute('PRAGMA foreign_keys=ON')
        with c:
            if write:c.execute('BEGIN IMMEDIATE')
            yield c

def event(c,kind,subject):
    c.execute('INSERT INTO events(kind,subject,created_at) VALUES(?,?,?)',(kind,subject,now()))

def add_customer(path,name):
    if not isinstance(name,str) or not 1<=len(name.strip())<=150:
        raise ValueError('Nombre comercial requerido (máximo 150 caracteres)')
    ident=uuid.uuid4().hex
    with connect(path,True) as c:
        c.execute('INSERT INTO customers VALUES(?,?,?)',(ident,name.strip(),now()))
        event(c,'customer.create',ident)
    return ident

def register_license(path,key,customer,edition,not_before,expires_on,renewed_from=None):
    raw=issue(key,edition,not_before,expires_on)
    public=key.public_key()
    claims=verify(raw,public)
    fingerprint=hashlib.sha256(public.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
    ident=claims['license_id']
    with connect(path,True) as c:
        if not c.execute('SELECT 1 FROM customers WHERE id=?',(customer,)).fetchone():
            raise ValueError('Cliente desconocido')
        if renewed_from:
            previous=c.execute('SELECT * FROM licenses WHERE id=? AND customer_id=?',(renewed_from,customer)).fetchone()
            if previous is None:
                raise ValueError('La licencia anterior no pertenece a este cliente')
            if previous['expires_on'] is None:
                raise ValueError('Una licencia perpetua no requiere renovación')
            if not_before<=previous['expires_on']:
                raise ValueError('La renovación debe comenzar después del vencimiento anterior')
            if c.execute('SELECT 1 FROM licenses WHERE renewed_from=?',(renewed_from,)).fetchone():
                raise ValueError('La licencia anterior ya tiene una renovación registrada')
        c.execute('INSERT INTO licenses VALUES(?,?,?,?,?,?,?,?,?,?)',(ident,customer,edition,not_before,expires_on,fingerprint,raw,hashlib.sha256(raw).hexdigest(),renewed_from,now()))
        event(c,'license.renew' if renewed_from else 'license.issue',ident)
    return ident

def list_customers(path):
    with connect(path) as c:
        return [dict(row) for row in c.execute('SELECT id,name,created_at FROM customers ORDER BY name,id')]

def list_licenses(path,customer=None):
    with connect(path) as c:
        fields='id,customer_id,edition,not_before,expires_on,key_sha256,document_sha256,renewed_from,issued_at'
        where=' WHERE customer_id=?' if customer is not None else ''
        return [dict(row) for row in c.execute('SELECT '+fields+' FROM licenses'+where+' ORDER BY issued_at,id',(customer,) if customer is not None else ())]

def export_license(path,ident,dest):
    with connect(path) as c:
        row=c.execute('SELECT document,document_sha256 FROM licenses WHERE id=?',(ident,)).fetchone()
        if row is None:raise ValueError('Licencia desconocida')
        raw=row['document']
        if hashlib.sha256(raw).hexdigest()!=row['document_sha256']:
            raise ValueError('Documento alterado en el registro')
    # Export is separate from issuance; a failed write cannot lose the record.
    write_new(dest,raw)

def main():
    parser=argparse.ArgumentParser(description='ERP360 Licensing Center · registro comercial experimental')
    parser.add_argument('--db',type=Path,required=True,help='Registro exclusivo del emisor')
    commands=parser.add_subparsers(dest='action',required=True)
    commands.add_parser('init')
    add=commands.add_parser('add-customer');add.add_argument('--name',required=True)
    commands.add_parser('customers')
    listings=commands.add_parser('licenses');listings.add_argument('--customer')
    s=commands.add_parser('issue')
    s.add_argument('--customer',required=True)
    s.add_argument('--private',type=Path,required=True)
    s.add_argument('--edition',choices=sorted(EDITIONS),required=True)
    s.add_argument('--not-before',required=True)
    e=s.add_mutually_exclusive_group(required=True);e.add_argument('--expires-on');e.add_argument('--perpetual',action='store_true')
    s.add_argument('--renewed-from')
    x=commands.add_parser('export');x.add_argument('--id',required=True);x.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    try:
        if a.action=='init':initialize(a.db);print('Registro creado')
        elif a.action=='add-customer':print(add_customer(a.db,a.name))
        elif a.action=='customers':print(json.dumps(list_customers(a.db),ensure_ascii=False,indent=2))
        elif a.action=='licenses':print(json.dumps(list_licenses(a.db,a.customer),ensure_ascii=False,indent=2))
        elif a.action=='export':export_license(a.db,a.id,a.output);print('Licencia exportada')
        else:
            key=load_private(a.private,getpass.getpass('Frase de protección: ').encode('utf-8'))
            print(register_license(a.db,key,a.customer,a.edition,a.not_before,a.expires_on,a.renewed_from))
    except (OSError,ValueError,TypeError,sqlite3.Error) as exc:
        print('Operación no completada:',exc,file=sys.stderr);return 1
    return 0

if __name__=='__main__':raise SystemExit(main())
