"""Audit the declared vendored dependencies in pip from exact frozen Lab 3 packages."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import urllib.request
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from exact_lab3_load import EXPECTED,VERSION,verify_package,run,sha

MANIFEST_SHA='11885a895536bbc3dbf956f493d775fab0ba0bcde182b8d2549f2cbd2ed9fd76'
def scan(manifest,edition,output):
    raw=manifest.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST_SHA:
        raise ValueError('Vendored manifest differs from frozen Portable')
    entries=[]
    seen=set()
    for line in raw.decode('utf-8').splitlines():
        if not line.strip():continue
        match=re.fullmatch(r'\s*([A-Za-z0-9_.-]+)==([^\s]+)',line)
        if not match:raise ValueError('Unrecognized vendored manifest line')
        name=re.sub(r'[-_.]+','-',match[1]).lower()
        if name in seen:raise ValueError('Duplicate dependency')
        seen.add(name)
        entries.append({'name':name,'version':match[2],'nested':line[0].isspace()})
    if len(entries)!=18:raise ValueError('Unexpected dependency count')
    report={'edition':edition,'version':VERSION,'build_run':49638229286,
            'package_sha256':EXPECTED[edition][2],'vendor_manifest_sha256':MANIFEST_SHA,
            'queried_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'source':'https://api.osv.dev/v1/querybatch','status':'incomplete','entries':entries,
            'commercial_clearance':False,
            'limitations':['Manifest-declared identities only; patched vendored code may differ from upstream.',
                           'OSV lookup does not prove a finding is exploitable or absent in vendored code.',
                           'Other vendored and native libraries not covered.']}
    try:
        queries=[{'package':{'ecosystem':'PyPI','name':x['name']},'version':x['version']} for x in entries]
        req=urllib.request.Request(report['source'],data=json.dumps({'queries':queries}).encode(),
             headers={'Content-Type':'application/json','User-Agent':'ERP360-acceptance-audit/1'})
        with urllib.request.urlopen(req,timeout=60) as r:rows=json.load(r).get('results')
        if not isinstance(rows,list) or len(rows)!=len(entries):raise ValueError('Invalid response count')
        for entry,row in zip(entries,rows):
            if not isinstance(row,dict) or set(row)-{'vulns','next_page_token'} or row.get('next_page_token'):
                raise ValueError('Incomplete response')
            findings=row.get('vulns',[])
            if not isinstance(findings,list) or any(not isinstance(x,dict) or not isinstance(x.get('id'),str) for x in findings):
                raise ValueError('Invalid findings')
            entry['records']=findings
        report.update(status='complete',affected=sum(bool(x['records']) for x in entries),
                      records=sum(len(x['records']) for x in entries))
    finally:
        with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
        print('LAB3_PIP_VENDOR',json.dumps({k:v for k,v in report.items() if k not in ('entries','limitations')}),flush=True)

def stage(folder,edition,output):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true'
    package=verify_package(folder,edition)
    if edition=='offline':
        target=Path(os.environ['LOCALAPPDATA'])/'ERP360'
        assert not target.exists() and not target.with_name('ERP360 Distribution').exists()
        run([package,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        python=target/'releases'/active['release']/'.venv'/'Scripts'/'python.exe'
    else:
        dest=folder/'extracted';dest.mkdir()
        with zipfile.ZipFile(package) as z:
            assert z.testzip() is None
            for i in z.infolist():assert (dest/i.filename).resolve().is_relative_to(dest.resolve())
            z.extractall(dest)
        target=dest/'ERP360 Portable'
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        python=target/'releases'/'portable'/'.runtime'/'python.exe'
    assert active['version']==VERSION and active['schema']==112
    manifest=output.with_name('pip-vendor.txt')
    run([python,'-I','-c',"import pip,sqlite3,sys; from pathlib import Path; assert pip.__version__=='26.3.1' and sqlite3.sqlite_version=='3.55.0'; Path(sys.argv[1]).write_bytes((Path(pip.__file__).parent/'_vendor'/'vendor.txt').read_bytes())",manifest])
    scan(manifest,edition,output)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--folder',type=Path,required=True)
    p.add_argument('--edition',choices=EXPECTED,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();stage(a.folder.resolve(),a.edition,a.output.resolve())
