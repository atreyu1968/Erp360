"""Download the exact publisher wheel, check pinned digest, install in lab venv only."""
import argparse,hashlib,json,os,platform,subprocess,sys,urllib.request
from pathlib import Path
VERSION='6.2.1'
WHEELS={
 'Windows':{'lxml-6.2.1-cp314-cp314-win_amd64.whl':'4507e3c6e0586c7d26aae76afe0c397a438f428ec8b9924ed60b2a482b6c24c7'},
 'Linux':{'lxml-6.2.1-cp314-cp314-manylinux_2_26_x86_64.manylinux_2_28_x86_64.whl':'2f42f649a9d5939a73f2a09da4fce97f18f4017a7c54e07f14dcda3e710550a8'}}
def install(folder):
    assert os.environ.get('GITHUB_ACTIONS')=='true' and sys.version_info[:3]==(3,14,11)
    assert sys.prefix!=sys.base_prefix and platform.machine().lower() in ('amd64','x86_64')
    folder.mkdir(exist_ok=False)
    name,digest=next(iter(WHEELS[platform.system()].items()))
    with urllib.request.urlopen('https://pypi.org/pypi/lxml/'+VERSION+'/json',timeout=45) as r:data=json.load(r)
    files=[x for x in data['urls'] if x['filename']==name and not x['yanked']]
    assert len(files)==1 and files[0]['digests']['sha256']==digest
    url=files[0]['url'];assert url.startswith('https://files.pythonhosted.org/')
    with urllib.request.urlopen(url,timeout=60) as r:
        assert r.geturl().startswith('https://files.pythonhosted.org/')
        raw=r.read(15*1024*1024+1)
    assert len(raw)<=15*1024*1024 and hashlib.sha256(raw).hexdigest()==digest
    wheel=folder/name;wheel.write_bytes(raw)
    subprocess.run([sys.executable,'-I','-m','pip','--isolated','--disable-pip-version-check','install','--no-index','--no-deps',str(wheel)],check=True,timeout=120)
    from lxml import etree
    assert etree.LXML_VERSION[:3]==(6,2,1)
    report={'wheel':name,'sha256':digest,'lxml':etree.LXML_VERSION,'libxml2':etree.LIBXML_VERSION,
        'libxslt':etree.LIBXSLT_VERSION,'python':sys.version.split()[0],'commercial_clearance':False}
    print('LXML_LAB',json.dumps(report),flush=True)
    (folder/'lxml-lab.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--folder',type=Path,required=True)
    install(p.parse_args().folder.resolve())
