"""Query OSV for the exact observed installed PyPI versions; no production changes."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
import time
import urllib.request

URL='https://api.osv.dev/v1/querybatch'
def osv_query(versions):
    queries=[{'package':{'ecosystem':'PyPI','name':n},'version':v} for n,v in sorted(versions.items())]
    data=json.dumps({'queries':queries}).encode()
    request=urllib.request.Request(URL,data=data,headers={'Content-Type':'application/json','User-Agent':'ERP360-acceptance-audit/1'})
    with urllib.request.urlopen(request,timeout=60) as response:
        payload=json.load(response)
    rows=payload.get('results')
    if not isinstance(rows,list) or len(rows)!=len(queries):raise ValueError('invalid OSV result count')
    result=[]
    for q,r in zip(queries,rows):
        if not isinstance(r,dict) or r.get('next_page_token') or set(r)-{'vulns','next_page_token'}:raise ValueError('unexpected or incomplete OSV response')
        vulnerabilities=r.get('vulns',[])
        if not isinstance(vulnerabilities,list) or any(not isinstance(v,dict) or not isinstance(v.get('id'),str) for v in vulnerabilities):
            raise ValueError('invalid vulnerability result')
        result.append({'name':q['package']['name'],'version':q['version'],'vulnerabilities':vulnerabilities})
    return result

def audit(folder,output):
    expected={'online':'5e40f5d56efbb184e81ce1c5cbb8e36a4bedc6c219af3326ae0c8640884c0cac',
              'offline':'04aa0dc981f78e2b060eb01720a0082303aee043ed24811d8a09121aa41661d6'}
    editions={}
    inputs={}
    for edition,sha in expected.items():
        path=folder/edition/('redistribution-'+edition+'.json')
        raw=path.read_bytes();data=json.loads(raw)
        if data.get('package_sha256')!=sha or data.get('candidate_run')!=49400427212 or data.get('edition')!=edition or data.get('status')!='passed' or data.get('installed_inventory_matches') is not True:
            raise ValueError('unverified installed inventory: '+edition)
        versions=data['installed_versions']
        if not isinstance(versions,dict) or not versions or any(not re.fullmatch(r'[a-z0-9][a-z0-9-]*',n) or not isinstance(v,str) or not v for n,v in versions.items()):
            raise ValueError('invalid package versions')
        inputs[edition]=hashlib.sha256(raw).hexdigest()
        editions[edition]=versions
    report={'source':URL,'queried_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'candidate_run':49400427212,'input_sha256':inputs,'status':'incomplete',
            'commercial_ready':False,'native_vulnerabilities_checked':False,
            'limitations':['Known OSV PyPI records only; no proof of absence of vulnerabilities.',
            'CPython, SQLite, OpenSSL, native and vendored components, test fixtures and application code are not covered.',
            'Online resolution may change on later installations.'],'editions':{}}
    try:
        for edition,versions in editions.items():
            rows=osv_query(versions)
            report['editions'][edition]={'packages':len(rows),'affected_packages':sum(bool(x['vulnerabilities']) for x in rows),'findings':rows}
        report['status']='complete'
    finally:
        with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
        print('OSV_AUDIT',json.dumps({'status':report['status'],'editions':{k:{'packages':v['packages'],'affected_packages':v['affected_packages']} for k,v in report['editions'].items()},'commercial_ready':False}),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--inventories',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();audit(a.inventories,a.output)
