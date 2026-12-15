"""Known PyPI vulnerability scan of exact Lab 5 installed environment.

This is not a native component audit or a commercial authorization.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import urllib.request

URL='https://api.osv.dev/v1/querybatch'
def scan(inventory,edition,output):
    raw=inventory.read_bytes()
    source=json.loads(raw)
    runtime=source['runtime']
    if (source.get('environment_ok') is not True or source.get('pip_check_ok') is not True
        or source.get('direct_mismatches')!=[] or runtime.get('python')!='3.14.11'
        or runtime.get('sqlite')!='3.55.0'):
        raise ValueError('Inventory does not match the validated Lab 5 environment')
    packages={}
    for p in source['packages']:
        name=re.sub(r'[-_.]+','-',p['name']).lower()
        version=p['version']
        if name in packages or not re.fullmatch(r'[a-z0-9][a-z0-9-]*',name) or not isinstance(version,str) or not version:
            raise ValueError('Invalid or duplicate package identity')
        packages[name]=version
    if len(packages)<11 or packages.get('pip')!='26.3.1':raise ValueError('Unexpected inventory')
    queries=[{'package':{'ecosystem':'PyPI','name':n},'version':v} for n,v in sorted(packages.items())]
    report={'edition':edition,'version':'0.11.0-beta.3-lab.5','build_run':49657272975,
            'inventory_sha256':hashlib.sha256(raw).hexdigest(),
            'queried_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'source':URL,'runtime':runtime,'status':'incomplete','packages':len(queries),
            'production_ready':False,'native_vulnerabilities_checked':False,
            'limitations':['Only installed PyPI distributions; excludes native and vendored components, bundled ensurepip/test wheels, ERP code and unknown vulnerabilities.',
                           'OSV counts are records, not necessarily distinct vulnerabilities.']}
    try:
        req=urllib.request.Request(URL,data=json.dumps({'queries':queries}).encode(),headers={'Content-Type':'application/json','User-Agent':'ERP360-acceptance-audit/1'})
        with urllib.request.urlopen(req,timeout=60) as response:
            result=json.load(response)
        rows=result.get('results')
        if not isinstance(rows,list) or len(rows)!=len(queries):raise ValueError('Invalid OSV result count')
        findings=[]
        for q,r in zip(queries,rows):
            if not isinstance(r,dict) or r.get('next_page_token') or set(r)-{'vulns','next_page_token'}:raise ValueError('Incomplete OSV result')
            vulns=r.get('vulns',[])
            if not isinstance(vulns,list) or any(not isinstance(v,dict) or not isinstance(v.get('id'),str) for v in vulns):raise ValueError('Invalid advisory result')
            findings.append({'name':q['package']['name'],'version':q['version'],'vulnerabilities':vulns})
        report.update(status='complete',findings=findings,affected_packages=sum(bool(x['vulnerabilities']) for x in findings),records=sum(len(x['vulnerabilities']) for x in findings))
    finally:
        with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
        print('LAB5_OSV',json.dumps({k:v for k,v in report.items() if k not in ('findings','limitations')}),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--inventory',type=Path,required=True);p.add_argument('--edition',choices=['offline','portable'],required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();scan(a.inventory,a.edition,a.output)
