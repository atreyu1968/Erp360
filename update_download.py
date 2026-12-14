"""Opt-in HTTPS transfer from a manually authorized origin. No execution."""
import argparse
import hashlib
import http.client
import io
import os
import re
import ssl
import sqlite3
import time
from urllib.parse import urlsplit
from pathlib import Path

import update_center as u
import update_store as s
import update_staging as g

IO_TIMEOUT=10
TRANSFER_TIMEOUT=300
BLOCK=65536

def origin(value):
    """Strict ASCII DNS origin and fixed directory, no credentials or URL indirection."""
    if not isinstance(value,str) or len(value)>512 or not re.fullmatch(r'https://[A-Za-z0-9.-]+(?::[0-9]{1,5})?(?:/[A-Za-z0-9._-]+)*/?',value):
        raise u.UpdateError('Origen HTTPS inválido')
    p=urlsplit(value)
    try:
        port=p.port if p.port is not None else 443
    except ValueError as exc:
        raise u.UpdateError('Puerto inválido') from exc
    host=p.hostname
    if not host or len(host)>253 or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',part) for part in host.split('.')) or not 1<=port<=65535:
        raise u.UpdateError('Servidor HTTPS inválido')
    parts=p.path.strip('/').split('/') if p.path.strip('/') else []
    if any(part in ('.','..') for part in parts):
        raise u.UpdateError('Ruta HTTPS inválida')
    return host,port,'/'+('/'.join(parts)+'/' if parts else '')

def remaining(deadline):
    left=deadline-time.monotonic()
    if left<=0:
        raise u.UpdateError('Tiempo de transferencia agotado')
    return left

def transfer(base,filename,sink,*,limit,expected,deadline):
    """No redirects, proxy, cookies, credentials, or content transformations.

    The deadline is checked between I/O calls; DNS/TLS/header processing can
    exceed it. Socket timeout limits blocking operations, not wall-clock DNS.
    """
    host,port,prefix=base
    if not u.matches(filename,r'[A-Za-z0-9._-]{1,160}') or filename in ('.','..'):
        raise u.UpdateError('Nombre remoto inválido')
    context=ssl.create_default_context()
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    connection=http.client.HTTPSConnection(host,port,timeout=min(IO_TIMEOUT,remaining(deadline)),context=context)
    try:
        connection.request('GET',prefix+filename,headers={'Accept-Encoding':'identity','Connection':'close','User-Agent':'ERP360-Update-Lab/1'})
        response=connection.getresponse()
        remaining(deadline)
        with response:
            if response.status!=200:
                raise u.UpdateError('Respuesta HTTPS no admitida')
            if response.headers.get_all('Transfer-Encoding') or response.headers.get_all('Content-Range'):
                raise u.UpdateError('Respuesta parcial o transferencia no admitida')
            encoding=response.headers.get_all('Content-Encoding',[])
            if encoding not in ([],['identity']):
                raise u.UpdateError('Codificación de contenido no admitida')
            lengths=response.headers.get_all('Content-Length',[])
            if len(lengths)!=1 or not u.matches(lengths[0],r'[1-9][0-9]{0,9}'):
                raise u.UpdateError('Longitud HTTPS inválida')
            size=int(lengths[0])
            if size>limit or (expected is not None and size!=expected):
                raise u.UpdateError('Longitud HTTPS fuera de límites')
            digest=hashlib.sha256()
            left=size
            while left:
                remaining(deadline)
                data=response.read1(min(left,BLOCK))
                if not data:
                    raise u.UpdateError('Transferencia incompleta')
                sink.write(data)
                digest.update(data)
                left-=len(data)
            remaining(deadline)
            return digest.hexdigest()
    finally:
        connection.close()

def download(root,base_url,edition,*,confirm=False,today=None):
    if confirm is not True:
        raise u.UpdateError('Se requiere confirmación explícita de descarga y origen')
    if edition not in u.EDITIONS:
        raise u.UpdateError('Edición inválida')
    base=origin(base_url)
    with s.maintenance(root) as root:
        # Fail before any network access if local installation or trust is invalid.
        s.installation(root)
        state,_=s.load(root)
        now=s.current_date(today)
        if now<u.date_value(state['observed_on']):
            raise u.UpdateError('Reloj anterior a la última observación')
        deadline=time.monotonic()+TRANSFER_TIMEOUT
        buffer=io.BytesIO()
        transfer(base,g.MANIFEST,buffer,limit=u.MAX_MANIFEST,expected=None,deadline=deadline)
        raw=buffer.getvalue()
        # prepare_locked verifies signature and compatibility BEFORE fetching package.
        def writer(target,item):
            fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'wb') as out:
                digest=transfer(base,item['filename'],out,limit=u.MAX_PACKAGE,
                                expected=item['bytes'],deadline=deadline)
                if digest!=item['sha256']:
                    raise u.UpdateError('SHA-256 remoto distinto')
                out.flush()
                os.fsync(out.fileno())
        result=g.prepare_locked(root,raw,edition,now,writer,today=today)
        return {**result,'transport':'https','downloaded':True}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',type=Path,required=True)
    parser.add_argument('--origin',required=True,help='Directorio HTTPS autorizado por el operador')
    parser.add_argument('--edition',choices=sorted(u.EDITIONS),required=True)
    parser.add_argument('--confirm',action='store_true')
    a=parser.parse_args()
    try:
        result=download(a.target,a.origin,a.edition,confirm=a.confirm)
        print_result(result)
    except (OSError,ValueError,RuntimeError,sqlite3.Error,http.client.HTTPException) as exc:
        parser.exit(1,f'Descarga rechazada: {exc}\n')
    return 0

def print_result(result):
    import json
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    raise SystemExit(main())
