"""Collect original notice texts from the frozen Lab 5 Offline distribution.
Disposable Windows CI only. No auxiliary wheel execution and no legal clearance.
"""
import argparse,hashlib,io,json,os,re,sys,zipfile
from pathlib import Path,PurePosixPath
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exact_lab5_load import EXPECTED,VERSION,verify_package,run,sha
EVIDENCE='f71018060e7912d83d16d309a74e4a15f31e352d22b6dfc396e0ecf79bc1dd17'
def need(ok,message):
    if not ok:raise ValueError(message)
def digest(b):return hashlib.sha256(b).hexdigest()
def validate(z):
    ns=z.namelist()
    need(len(ns)==len(set(ns)) and z.testzip() is None,'Invalid ZIP')
    for n in ns:
        p=PurePosixPath(n)
        need(not p.is_absolute() and '..' not in p.parts and chr(92) not in n and ':' not in n,'Unsafe ZIP path')
def notice(n):
    p=PurePosixPath(n)
    if p.suffix.lower() in ('.py','.pyc','.pyo','.dll','.pyd','.exe','.so','.ttf','.otf','.pfb','.sfd','.png','.jpg','.gif','.whl'):return False
    return bool(re.match(r'(?i)^(licen[cs]es?|copying|notice|copyright|authors)([._-]|$)',p.name)
                or re.search(r'(?i)(license|licence|copying|copyright|notice)\.(txt|md|rst)$',p.name)
                or '/licenses/' in '/'+n.lower() or p.name.lower()=='license.terms')
def collect(folder,evidence,output):
    need(os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true','Disposable CI only')
    need(sha(evidence)==EVIDENCE,'Original evidence hash mismatch')
    with zipfile.ZipFile(evidence) as e:
        validate(e);inv=json.loads(e.read('native-inventory.json'))
    need(inv['version']==VERSION and inv['edition']=='offline' and inv['package_sha256']==EXPECTED['offline'][2],'Evidence identity')
    p=verify_package(folder,'offline')
    target=Path(os.environ['LOCALAPPDATA'])/'ERP360'
    dist=target.with_name('ERP360 Distribution')
    need(not target.exists() and not dist.exists(),'Nonempty target')
    run([p,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
    active=json.loads((target/'active.json').read_text(encoding='utf-8'))
    need(active['version']==VERSION and active['schema']==112,'Activation mismatch')
    release=target/'releases'/active['release'];venv=release/'.venv'
    runtime=Path((target/'runtime-path.txt').read_text().strip()).parent
    payload=dist/'payload-beta3-lab5'
    need(runtime.resolve().is_relative_to((target/'runtimes').resolve()),'Invalid runtime path')
    run([venv/'Scripts'/'python.exe','-I',release/'dependency_lock.py','--lock',release/'windows-cp314-security.lock','--installed'])
    entries=[];blobs={};excluded=[];wheels=[]
    def checked(root,item):
        path=(root/item['path']).resolve()
        need(path.is_relative_to(root.resolve()) and path.is_file(),'Invalid file path')
        b=path.read_bytes()
        need(len(b)==item['bytes'] and digest(b)==item['sha256'],'File differs from original inventory: '+item['path'])
        return b
    def add(scope,path,b):
        h=digest(b);blobs[h]=b
        entries.append({'scope':scope,'original_path':path,'sha256':h,'bytes':len(b),'stored_as':'textos/'+h+'.txt'})
    def read_notices(root,items,scope):
        for item in items:
            b=checked(root,item)
            if notice(item['path']):add(scope,item['path'],b)
            else:excluded.append({'scope':scope,'path':item['path']})
    def read_wheel(root,item,scope):
        b=checked(root,item);count=0
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            validate(z)
            for n in item['notice_paths']:
                if notice(n):add(scope+'/'+item['path'],n,z.read(n));count+=1
                else:excluded.append({'scope':scope+'/'+item['path'],'path':n})
        wheels.append({'name':item['name'],'version':item['version'],'scope':scope,
                       'sha256':item['sha256'],'notice_count':count})
    read_notices(runtime,inv['private_runtime']['notices'],'private-runtime')
    read_notices(venv,inv['installed_environment']['notices'],'installed-environment')
    for item in inv['private_runtime']['auxiliary_wheels']:read_wheel(runtime,item,'auxiliary')
    bundled=inv['offline_distribution']['wheels']
    need(len(bundled)==29 and inv['offline_distribution']['matches_manifest_and_installed'] is True,'Unexpected wheel inventory')
    for item in bundled:read_wheel(payload,item,'offline-wheel')
    result={'version':VERSION,'package_sha256':EXPECTED['offline'][2],'original_inventory_artifact_sha256':EVIDENCE,
        'entries':entries,'unique_notice_contents':len(blobs),'wheels':wheels,'excluded_candidates':excluded,
        'commercial_clearance':False,'limitations':['Selector based on original CI inventory; not exhaustive.',
        'No fonts, source code or executables copied into evidence archive.',
        'Notice presence is not a determination of redistribution rights or source obligations.']}
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('INVENTARIO.json',json.dumps(result,ensure_ascii=False,indent=2))
        z.writestr('LEEME.txt','Preliminary original notices. No commercial clearance. Duplicate bytes are stored once; see INVENTARIO.json.')
        for h,b in sorted(blobs.items()):z.writestr('textos/'+h+'.txt',b)
    with zipfile.ZipFile(output) as z:
        validate(z)
        for e in entries:need(digest(z.read(e['stored_as']))==e['sha256'],'Notice archive mismatch')
    print('LAB5_OFFLINE_NOTICES',json.dumps({'references':len(entries),'unique_texts':len(blobs),
        'offline_wheels':len(bundled),'auxiliary_wheels':len(inv['private_runtime']['auxiliary_wheels']),
        'excluded':len(excluded),'archive_sha256':sha(output),'commercial_clearance':False}),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--folder',type=Path,required=True)
    p.add_argument('--evidence',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();collect(a.folder.resolve(),a.evidence.resolve(),a.output.resolve())
