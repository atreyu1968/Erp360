"""Inspect the actual frozen candidate installed on a disposable Windows runner."""
import argparse
import base64
import csv
from contextlib import closing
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
import subprocess
import sys
import sysconfig
import time
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'acceptance'))
from exact_candidate import EXPECTED, verify, digest, VERSION, SCHEMA

def canonical(name):
    return re.sub(r'[-_.]+','-',name).lower()

def notice(name):
    return bool(re.match(r'(?i)^(licen[cs]e|copying|notice|copyright|authors)([._-]|$)',name)
                or re.search(r'(?i)(license|licence|copying|copyright|notice)\.(txt|md|rst)$',name))

def relative(path,root):
    return path.relative_to(root).as_posix()

def file_info(path,root):
    return {'path':relative(path,root),'bytes':path.stat().st_size,'sha256':digest(path)}

def inspect_python(output,requirements):
    prefix=Path(sys.prefix).resolve()
    base=Path(sys.base_prefix).resolve()
    paths=sorted({sysconfig.get_path(k) for k in ('purelib','platlib')})
    pins={}
    for line in requirements.read_text(encoding='utf-8').splitlines():
        if line.strip() and not line.startswith('#'):
            name,version=line.strip().split('==',1);pins[canonical(name)]=version
    packages={};counts={'verified':0,'unhashed':0,'outside_prefix':0,'errors':0}
    errors=[]
    for d in md.distributions(path=paths):
        m=d.metadata;name=m['Name'];version=m['Version'];key=canonical(name)
        if key in packages:raise ValueError('duplicate distribution '+key)
        notices=[];record=d.read_text('RECORD')
        if record is None:errors.append({'package':key,'reason':'missing RECORD'});counts['errors']+=1
        for row in csv.reader(io.StringIO(record or '')):
            if len(row)!=3:counts['errors']+=1;errors.append({'package':key,'reason':'invalid RECORD row'});continue
            rel,h,size=row
            p=Path(d.locate_file(rel)).resolve()
            if not p.is_relative_to(prefix):
                counts['outside_prefix']+=1
                continue
            if p.is_file() and (notice(p.name) or '/licenses/' in p.as_posix().lower()):
                notices.append(file_info(p,prefix))
            if not h:
                counts['unhashed']+=1;continue
            try:
                algorithm,encoded=h.split('=',1)
                if algorithm not in ('sha256','sha384','sha512'):raise ValueError('unexpected algorithm')
                with p.open('rb') as stream:
                    actual=base64.urlsafe_b64encode(hashlib.file_digest(stream,algorithm).digest()).decode().rstrip('=')
                if actual!=encoded or (size and p.stat().st_size!=int(size)):raise ValueError('mismatch')
                counts['verified']+=1
            except (OSError,ValueError):
                counts['errors']+=1;errors.append({'package':key,'path':relative(p,prefix),'reason':'missing or mismatched RECORD file'})
        packages[key]={'name':name,'version':version,'direct':key in pins,
                       'license_expression':m.get('License-Expression'),'license_declared':m.get('License'),
                       'license_classifiers':[x for x in m.get_all('Classifier',[]) if x.startswith('License ::')],
                       'declared_license_files':m.get_all('License-File',[]),'notices':notices,
                       'requires_dist':m.get_all('Requires-Dist',[])}
    mismatch=[{'name':k,'expected':v,'actual':packages.get(k,{}).get('version')} for k,v in pins.items() if packages.get(k,{}).get('version')!=v]
    def inventory(root):
        native=[];notices=[]
        for p in sorted(root.rglob('*')):
            if p.is_symlink() or not p.is_file():continue
            if p.suffix.lower() in ('.exe','.dll','.pyd'):native.append(file_info(p,root))
            if notice(p.name):notices.append(file_info(p,root))
        return {'native':native,'notices':notices}
    result={'python':sys.version.split()[0],'sqlite':sqlite3.sqlite_version,'openssl':ssl.OPENSSL_VERSION,
            'packages':list(packages.values()),'record_counts':counts,'record_errors':errors,'direct_mismatches':mismatch,
            'venv_files':inventory(prefix),
            'base_runtime_files':inventory(base) if base!=prefix else None,
            'base_runtime_scope':'private or external according to edition; see parent report',
            'commercial_clearance':False}
    with output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,ensure_ascii=True)
    return 0 if not mismatch and not counts['errors'] else 1

def distribution_files(distribution,manifest):
    wheels=[]
    for p in sorted(distribution.rglob('*.whl')):
        with zipfile.ZipFile(p) as z:
            names=[n for n in z.namelist() if re.fullmatch(r'[^/]+\.dist-info/METADATA',n)]
            if len(names)!=1:raise ValueError('wheel metadata ambiguous')
            m=email.message_from_bytes(z.read(names[0]))
            wheels.append({**file_info(p,distribution),'name':m['Name'],'version':m['Version'],
                           'license_expression':m.get('License-Expression'),'license_declared':m.get('License'),
                           'notices':sorted(n for n in z.namelist() if not n.endswith('/') and (notice(Path(n).name) or '/licenses/' in n.lower()))})
    declared={x['wheel']:x for x in manifest.get('wheel_components',[])}
    # Bundled CPython ensurepip/test fixtures are not application wheel inputs.
    # Record them separately, and fail closed for any unexpected location.
    auxiliary=[x for x in wheels if x['path'].startswith(('runtime/Lib/ensurepip/_bundled/','runtime/Lib/test/'))]
    inputs=[x for x in wheels if x['path'].startswith('wheels/')]
    unknown=[x['path'] for x in wheels if x not in auxiliary and x not in inputs]
    observed={Path(x['path']).name:x for x in inputs}
    if len(observed)!=len(inputs):raise ValueError('duplicate wheel input')
    comparison={'missing':sorted(set(declared)-set(observed)),'extra':sorted(set(observed)-set(declared)),
                'mismatches':sorted(k for k in set(declared)&set(observed) if declared[k]['sha256']!=observed[k]['sha256'] or declared[k]['version']!=observed[k]['version'])}
    comparison['unknown_locations']=unknown
    return {'wheels':wheels,'runtime_auxiliary_wheels':auxiliary,'wheel_comparison':comparison,
            'notices':[file_info(p,distribution) for p in sorted(distribution.rglob('*')) if p.is_file() and notice(p.name)],
            'native':[file_info(p,distribution) for p in sorted(distribution.rglob('*')) if p.is_file() and p.suffix.lower() in ('.exe','.dll','.pyd')]}

def installed(edition,candidate,output):
    assert os.name=='nt'
    verify(candidate)
    target=Path(os.environ['LOCALAPPDATA'])/'ERP360'
    distribution=target.with_name('ERP360 Distribution')
    assert not target.exists() and not distribution.exists()
    package=candidate/EXPECTED[edition][0]
    start=time.monotonic()
    report={'edition':edition,'version':VERSION,'schema':SCHEMA,'candidate_run':49400427212,
            'package_sha256':EXPECTED[edition][2],'commercial_clearance':False,'status':'failed',
            'limitations':['Hosted Windows, not offline physical acceptance.',
              'Metadata declarations are not legal determinations.',
              'Native inventory is not exhaustive component attribution.',
              'Online base runtime is supplied by the runner, not the installer.',
              'Online transitive versions may vary on subsequent installations.']}
    try:
        subprocess.run([str(package),'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'],check=True,timeout=600)
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        assert active['version']==VERSION and active['schema']==SCHEMA
        release=target/'releases'/active['release']
        manifest=json.loads((distribution/'COMPONENTS.json').read_text(encoding='utf-8'))
        assert manifest['edition']==edition and manifest['commercial_clearance'] is False
        report['distribution']=distribution_files(distribution,manifest)
        python=release/'.venv'/'Scripts'/'python.exe'
        if edition=='offline':
            private=Path((target/'runtime-path.txt').read_text().strip()).resolve()
            assert private.is_relative_to(target/'runtimes') and private.is_file()
            report['base_runtime_origin']='bundled private runtime'
        else:report['base_runtime_origin']='external runner runtime'
        child=output.with_name(output.stem+'-environment.json')
        result=subprocess.run([str(python),'-I',str(Path(__file__).resolve()),'environment','--requirements',str(release/'requirements.txt'),'--output',str(child)],timeout=240)
        environment=json.loads(child.read_text(encoding='utf-8'))
        declared=json.loads((release/'INSTALLED-COMPONENTS.json').read_text(encoding='utf-8'))
        observed={canonical(p['name']):p['version'] for p in environment['packages']}
        inventoried={canonical(p['name']):p['version'] for p in declared['packages']}
        report['installed_inventory_matches']=observed==inventoried
        report['installed_versions']=observed
        report['record_counts']=environment['record_counts']
        report['runtime']={k:environment[k] for k in ('python','sqlite','openssl')}
        comp=report['distribution']['wheel_comparison']
        assert result.returncode==0 and report['installed_inventory_matches'] and not any(comp.values())
        report['status']='passed'
    finally:
        report['seconds']=round(time.monotonic()-start,3)
        with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
        print('REDISTRIBUTION',json.dumps({k:v for k,v in report.items() if k not in ('distribution','installed_versions')}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='mode',required=True)
    a=sub.add_parser('installed');a.add_argument('--edition',choices=['online','offline'],required=True);a.add_argument('--candidate',type=Path,required=True);a.add_argument('--output',type=Path,required=True)
    b=sub.add_parser('environment');b.add_argument('--requirements',type=Path,required=True);b.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    if args.mode=='environment':sys.exit(inspect_python(args.output.resolve(),args.requirements.resolve()))
    installed(args.edition,args.candidate.resolve(),args.output.resolve())
