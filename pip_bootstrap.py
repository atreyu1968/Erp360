"""Install the approved pip wheel without executing the bundled legacy pip."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request

VERSION='26.3.1'
FILENAME='pip-'+VERSION+'-py3-none-any.whl'
SHA256='5a08f47025d7d2502ca1434017098ba9ad26ab253cbfde8065aa4accc0d22afb'
MAX_BYTES=8*1024*1024

def verify(path):
    if not path.is_file() or path.stat().st_size>MAX_BYTES:
        raise ValueError('Missing or oversized pinned pip wheel')
    with path.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=SHA256:
            raise ValueError('Pinned pip wheel SHA256 mismatch')
    return path

def obtain(folder,allow_network=False):
    path=folder/FILENAME
    if path.exists():return verify(path)
    if not allow_network:raise FileNotFoundError('Pinned pip wheel absent in offline wheelhouse')
    with urllib.request.urlopen('https://pypi.org/pypi/pip/'+VERSION+'/json',timeout=45) as r:
        release=json.load(r)
    wheels=[x for x in release.get('urls',[]) if x.get('filename')==FILENAME and not x.get('yanked')]
    if len(wheels)!=1 or wheels[0]['digests']['sha256']!=SHA256:
        raise ValueError('PyPI wheel identity mismatch')
    url=wheels[0]['url']
    if not url.startswith('https://files.pythonhosted.org/'):raise ValueError('Unexpected wheel URL')
    with tempfile.TemporaryDirectory(prefix='pip-fetch-',dir=folder) as td:
        tmp=Path(td)/FILENAME
        with urllib.request.urlopen(url,timeout=60) as r:
            if not r.geturl().startswith('https://files.pythonhosted.org/'):raise ValueError('Unexpected redirect')
            payload=r.read(MAX_BYTES+1)
        if len(payload)>MAX_BYTES:raise ValueError('Oversized wheel')
        tmp.write_bytes(payload);verify(tmp)
        # Exclusive destination; do not overwrite existing wheelhouse contents.
        with path.open('xb') as f:f.write(payload)
    return verify(path)

def install(wheel):
    verify(wheel)
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('PIP_')}
    env['PIP_CONFIG_FILE']=os.devnull
    loader="import runpy,sys; sys.path.insert(0,sys.argv.pop(1)); runpy.run_module('pip',run_name='__main__')"
    subprocess.run([sys.executable,'-I','-c',loader,str(wheel),'--isolated','--disable-pip-version-check',
                    'install','--no-index','--no-deps','--no-cache-dir','--force-reinstall',
                    '--only-binary=:all:',str(wheel)],env=env,check=True,timeout=120)
    subprocess.run([sys.executable,'-I','-c',
        "import pathlib,pip,sys; assert pip.__version__=="+repr(VERSION)+"; assert pathlib.Path(pip.__file__).resolve().is_relative_to(pathlib.Path(sys.prefix).resolve())"],
        check=True,timeout=30)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--wheelhouse',type=Path)
    p.add_argument('--allow-network',action='store_true')
    p.add_argument('--fetch-only',action='store_true')
    a=p.parse_args()
    if a.fetch_only and a.wheelhouse is None:p.error('--fetch-only requires wheelhouse')
    if a.wheelhouse:
        folder=a.wheelhouse.resolve(strict=True)
        wheel=obtain(folder,a.allow_network)
        if not a.fetch_only:install(wheel)
    else:
        with tempfile.TemporaryDirectory(prefix='erp360-pip-') as td:
            wheel=obtain(Path(td),a.allow_network)
            install(wheel)
if __name__=='__main__':main()
