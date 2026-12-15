"""Strict wheel lock validation in disposable Windows CI."""
import argparse,email,hashlib,importlib.metadata as md,json,os
from pathlib import Path
import re,sqlite3,sys,sysconfig,zipfile

def norm(s):return re.sub(r'[-_.]+','-',s).lower()
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(path):
    out={}
    for raw in path.read_text(encoding='utf-8').splitlines():
        s=raw.strip()
        if not s or s.startswith('#'):continue
        m=re.fullmatch(r'([A-Za-z0-9_.-]+)==([^\s]+) --hash=sha256:([a-f0-9]{64})',s)
        if not m:raise ValueError('Invalid lock line')
        n,v,h=m.groups();n=norm(n)
        if n in out:raise ValueError('Duplicate lock name')
        out[n]=(v,h)
    if len(out)!=29:raise ValueError('Unexpected lock size')
    return out
def check_wheels(folder,expected):
    found={}
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.suffix!='.whl':raise ValueError('Unexpected wheelhouse entry')
        with zipfile.ZipFile(p) as z:
            if z.testzip() is not None:raise ValueError('Invalid wheel CRC')
            ms=[n for n in z.namelist() if re.fullmatch(r'[^/]+\.dist-info/METADATA',n)]
            if len(ms)!=1:raise ValueError('Ambiguous wheel')
            m=email.message_from_bytes(z.read(ms[0]))
        name=norm(m['Name']);identity=(m['Version'],digest(p))
        if name in found or name not in expected or identity!=expected[name]:raise ValueError('Wheel mismatch: '+name)
        found[name]={'version':identity[0],'sha256':identity[1],'filename':p.name}
    if set(found)!=set(expected):raise ValueError('Incomplete wheelhouse')
    return found
def check_installed(expected):
    found={}
    for d in md.distributions(path=sorted({sysconfig.get_path(k) for k in ('purelib','platlib')})):
        name=norm(d.metadata['Name'])
        if name in found:raise ValueError('Duplicate installed distribution')
        found[name]=d.version
    if found!={n:v for n,(v,h) in expected.items()}:raise ValueError('Unexpected installed package set')
    return found
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--lock',type=Path,required=True);p.add_argument('--wheelhouse',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--installed',action='store_true');a=p.parse_args()
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true' and sys.version_info[:3]==(3,14,11)
    assert sys.prefix!=sys.base_prefix and sqlite3.sqlite_version=='3.55.0'
    expected=load(a.lock);wheels=check_wheels(a.wheelhouse,expected)
    result={'status':'passed','lock_sha256':digest(a.lock),'wheels':wheels,'commercial_clearance':False}
    if a.installed:
        result['installed']=check_installed(expected)
        from lxml import etree
        result['xml_runtime']={'lxml':etree.LXML_VERSION,'libxml2':etree.LIBXML_VERSION,'libxslt':etree.LIBXSLT_VERSION}
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print('LOCK_LAB',json.dumps({'wheels':len(wheels),'installed':len(result.get('installed',{})),'xml_runtime':result.get('xml_runtime'),'commercial_clearance':False}),flush=True)
if __name__=='__main__':main()
