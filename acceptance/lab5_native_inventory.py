"""Identify exact Lab 5 native binaries, licence notices and auxiliary wheels.
No extraction or execution of the auxiliary wheels; no legal clearance.
"""
import argparse
import csv
import email
import hashlib
import importlib.metadata as md
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import ssl
import sys
import sysconfig
import urllib.request
import zipfile
import base64
import datetime

sys.path.insert(0,str(Path(__file__).resolve().parent))
from exact_lab5_load import EXPECTED,VERSION,verify_package,run,sha
from sqlite_windows_lab import loaded_module

def file_record(p,root):
    return {'path':p.relative_to(root).as_posix(),'bytes':p.stat().st_size,'sha256':sha(p)}
def canonical(s):
    return re.sub(r'[-_.]+','-',s).lower()
def notice(p):
    return bool(re.match(r'(?i)^(licen[cs]e|copying|notice|copyright|authors)([._-]|$)',p.name)
                or re.search(r'(?i)(license|licence|copying|copyright|notice)\.(txt|md|rst)$',p.name)
                or p.name.lower()=='license.terms' or '/licenses/' in p.as_posix().lower())

def wheel_identity(p,root):
    with zipfile.ZipFile(p) as z:
        names=[n for n in z.namelist() if re.fullmatch(r'[^/]+\.dist-info/METADATA',n)]
        if len(names)!=1:raise ValueError('Ambiguous wheel metadata')
        m=email.message_from_bytes(z.read(names[0]))
        if not m['Name'] or not m['Version']:raise ValueError('Missing wheel identity')
        return {**file_record(p,root),'name':m['Name'],'version':m['Version'],
            'license_expression':m.get('License-Expression'),'license_declared':m.get('License'),
            'notice_paths':sorted(n for n in z.namelist() if not n.endswith('/') and notice(Path(n)))}

def collect_root(root):
    native=[];notices=[];wheels=[]
    for p in sorted(root.rglob('*')):
        if p.is_symlink() or not p.is_file():continue
        if p.suffix.lower() in ('.exe','.dll','.pyd'):native.append(file_record(p,root))
        if notice(p):notices.append(file_record(p,root))
        if p.suffix.lower()=='.whl':
            w=wheel_identity(p,root)
            rel=w['path'].lower()
            w['scope']='ensurepip' if rel.startswith('lib/ensurepip/_bundled/') else 'cpython-test-fixture' if rel.startswith('lib/test/') else 'unclassified'
            wheels.append(w)
    return {'native':native,'notices':notices,'auxiliary_wheels':wheels}

def inspect(output,edition,distribution):
    assert os.name=='nt' and sys.version_info[:3]==(3,14,11) and sqlite3.sqlite_version=='3.55.0'
    prefix=Path(sys.prefix).resolve();base=Path(sys.base_prefix).resolve()
    dll=loaded_module()
    assert dll.is_relative_to(base) and sha(dll)=='1f6993a4eb45403b6bf7145a1f08193634aea21b69b84ee8ce5ce2861e7ac94d'
    import pip,zlib,pyexpat,tkinter
    assert pip.__version__=='26.3.1'
    counts={'verified':0,'unhashed':0,'outside_prefix':0,'errors':0}
    errors=[];packages={};owners={}
    for d in md.distributions(path=sorted({sysconfig.get_path(k) for k in ('purelib','platlib')})):
        key=canonical(d.metadata['Name'])
        if key in packages:raise ValueError('Duplicate installed identity')
        declared=d.metadata.get_all('License-File',[])
        packages[key]={'version':d.version,'declared_license_files':declared,'missing_declared_license_files':[]}
        record=d.read_text('RECORD')
        if record is None:raise ValueError('Missing RECORD')
        for row in csv.reader(io.StringIO(record)):
            if len(row)!=3:raise ValueError('Invalid RECORD row')
            rel,h,size=row
            p=Path(d.locate_file(rel)).resolve()
            if not p.is_relative_to(prefix):
                counts['outside_prefix']+=1
                continue
            if p.suffix.lower() in ('.dll','.pyd','.exe'):
                owners.setdefault(p.relative_to(prefix).as_posix(),[]).append(key)
            if not h:
                counts['unhashed']+=1;continue
            try:
                algorithm,encoded=h.split('=',1)
                if algorithm not in ('sha256','sha384','sha512'):raise ValueError('Unknown hash')
                with p.open('rb') as f:actual=base64.urlsafe_b64encode(hashlib.file_digest(f,algorithm).digest()).decode().rstrip('=')
                if actual!=encoded or (size and p.stat().st_size!=int(size)):raise ValueError('Hash/size mismatch')
                counts['verified']+=1
            except (OSError,ValueError):
                counts['errors']+=1;errors.append({'package':key,'path':p.relative_to(prefix).as_posix()})
        # Dist-info notice paths are relative to the installed METADATA directory.
        candidates=[str(f).replace('\\','/') for f in (d.files or []) if str(f).replace('\\','/').endswith('.dist-info/METADATA')]
        if len(candidates)!=1:raise ValueError('Ambiguous installed metadata location')
        meta=Path(d.locate_file(candidates[0])).resolve().parent
        for n in declared:
            if not any((meta/folder/n).resolve().is_relative_to(meta) and (meta/folder/n).is_file() for folder in ('licenses','')):
                packages[key]['missing_declared_license_files'].append(n)
    assert len(packages)==29 and packages['pip']['version']=='26.3.1'
    private=collect_root(base)
    installed=collect_root(prefix) if prefix!=base else private
    for p in installed['native']:p['record_owners']=owners.get(p['path'],[])
    distribution_info=None
    if edition=='offline':
        manifest=json.loads((distribution/'COMPONENTS.json').read_text(encoding='utf-8'))
        assert manifest['edition']=='offline' and manifest['commercial_clearance'] is False
        # The versioned payload avoids mixing wheels with earlier installations.
        root=distribution/'payload-beta3-lab5'
        observed=[wheel_identity(p,root) for p in sorted((root/'wheels').glob('*.whl'))]
        declared={x['wheel']:x for x in manifest['wheel_components']}
        assert len(observed)==len(declared)
        for x in observed:
            y=declared[Path(x['path']).name]
            assert x['sha256']==y['sha256'] and x['version']==y['version'] and canonical(x['name'])==canonical(y['name'])
        assert {canonical(x['name']):x['version'] for x in observed}=={k:v['version'] for k,v in packages.items()}
        distribution_info={'wheels':observed,'matches_manifest_and_installed':True}
    result={'version':VERSION,'edition':edition,'build_run':49657272975,'package_sha256':EXPECTED[edition][2],
        'python':sys.version.split()[0],'sqlite':sqlite3.sqlite_version,'openssl':ssl.OPENSSL_VERSION,
        'tcl':tkinter.Tcl().eval('info patchlevel'),'zlib':zlib.ZLIB_RUNTIME_VERSION,'expat':pyexpat.EXPAT_VERSION,
        'record_counts':counts,'record_errors':errors,'packages':packages,'private_runtime':private,
        'installed_environment':installed if prefix!=base else None,'offline_distribution':distribution_info,
        'status':'complete','production_ready':False,
        'limitations':['Native file hashes and package owners do not identify all embedded components.',
                       'Notice metadata and presence do not establish legal compliance.',
                       'Unhashed RECORD entries and entries outside prefix are not verified.',
                       'Auxiliary wheels are inventoried, not executed; test fixtures may not be genuine PyPI releases.']}
    with output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print('LAB5_NATIVE',json.dumps({'edition':edition,'record_counts':counts,'runtime_native_files':len(private['native']),
        'venv_native_files':len(installed['native']) if prefix!=base else None,
        'auxiliary_wheels':[{k:w[k] for k in ('name','version','scope')} for w in private['auxiliary_wheels']],
        'missing_declared_notice_count':sum(len(v['missing_declared_license_files']) for v in packages.values()),
        'offline_wheel_count':len(distribution_info['wheels']) if distribution_info else None,'production_ready':False}),flush=True)
    if counts['errors'] or any(w['scope']=='unclassified' for w in private['auxiliary_wheels']):raise RuntimeError('Inventory discrepancy')

def query_auxiliary(inventory,output):
    data=json.loads(inventory.read_text(encoding='utf-8'))
    assert data['version']==VERSION and data['package_sha256']==EXPECTED[data['edition']][2]
    # Do not assume arbitrary test fixtures are genuine PyPI packages.
    identified=[w for w in data['private_runtime']['auxiliary_wheels'] if canonical(w['name']) in ('pip','setuptools','wheel')]
    excluded=[w for w in data['private_runtime']['auxiliary_wheels'] if w not in identified]
    queries=[{'package':{'ecosystem':'PyPI','name':canonical(w['name'])},'version':w['version']} for w in identified]
    report={'edition':data['edition'],'status':'incomplete','inventory_sha256':sha(inventory),
        'queried_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source':'https://api.osv.dev/v1/querybatch',
        'production_ready':False,'excluded_fixture_identities':excluded,
        'limitations':['Name/version lookup is not proof of PyPI provenance, especially CPython test fixtures.',
                       'Auxiliary findings are not evidence of installed or executed vulnerable code.',
                       'Native and vendored vulnerability coverage remains incomplete.']}
    try:
        req=urllib.request.Request(report['source'],data=json.dumps({'queries':queries}).encode(),headers={'Content-Type':'application/json','User-Agent':'ERP360-acceptance-audit/1'})
        with urllib.request.urlopen(req,timeout=60) as r:rows=json.load(r).get('results')
        if not isinstance(rows,list) or len(rows)!=len(queries):raise ValueError('Incomplete OSV results')
        findings=[]
        for w,r in zip(identified,rows):
            if not isinstance(r,dict) or r.get('next_page_token') or set(r)-{'vulns','next_page_token'}:raise ValueError('Incomplete result')
            vulns=r.get('vulns',[])
            if not isinstance(vulns,list) or any(not isinstance(v,dict) or not isinstance(v.get('id'),str) for v in vulns):raise ValueError('Invalid result')
            findings.append({'wheel':w,'vulnerabilities':vulns})
        report.update(status='complete',findings=findings)
    finally:
        with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
        print('LAB5_AUX_OSV',json.dumps({'edition':report['edition'],'status':report['status'],'findings':[{**{k:x['wheel'][k] for k in ('name','version','scope')},'records':len(x['vulnerabilities'])} for x in report.get('findings',[])],'excluded_fixtures':len(excluded),'production_ready':False}),flush=True)

def stage(folder,edition,output):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true'
    p=verify_package(folder,edition)
    distribution=None
    if edition=='offline':
        target=Path(os.environ['LOCALAPPDATA'])/'ERP360'
        distribution=target.with_name('ERP360 Distribution')
        assert not target.exists() and not distribution.exists()
        run([p,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        release=target/'releases'/active['release'];python=release/'.venv'/'Scripts'/'python.exe'
    else:
        dest=folder/'extracted';dest.mkdir()
        with zipfile.ZipFile(p) as z:
            assert z.testzip() is None
            for i in z.infolist():assert (dest/i.filename).resolve().is_relative_to(dest.resolve())
            z.extractall(dest)
        target=dest/'ERP360 Portable'
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        release=target/'releases'/'portable';python=release/'.runtime'/'python.exe'
    assert active['version']==VERSION and active['schema']==112
    cmd=[python,'-I',Path(__file__).resolve(),'inspect','--edition',edition,'--output',output]
    if distribution:cmd+=['--distribution',distribution]
    run(cmd)
    query_auxiliary(output,output.with_name('auxiliary-osv.json'))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    a=sub.add_parser('stage');a.add_argument('--folder',type=Path,required=True);a.add_argument('--edition',choices=EXPECTED,required=True);a.add_argument('--output',type=Path,required=True)
    b=sub.add_parser('inspect');b.add_argument('--edition',choices=EXPECTED,required=True);b.add_argument('--output',type=Path,required=True);b.add_argument('--distribution',type=Path)
    a=p.parse_args()
    if a.mode=='stage':stage(a.folder.resolve(),a.edition,a.output.resolve())
    else:inspect(a.output.resolve(),a.edition,a.distribution)
