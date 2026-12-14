"""Investigate observed pip advisories and test a pinned candidate without altering ERP360."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import urllib.request
import sys
import subprocess
import tempfile
import venv
from osv_audit import osv_query

IDS=['GHSA-4xh5-x5gv-qwph','GHSA-58qw-9mgm-455v','GHSA-6vgw-5pg2-w6jp','GHSA-jp4c-xjxw-mgf9','GHSA-qwm4-qh6w-59xr','GHSA-wf93-45jw-7689','PYSEC-2026-1795','PYSEC-2026-1796','PYSEC-2026-196','PYSEC-2026-2875','PYSEC-2026-2876','PYSEC-2026-3721']
CANDIDATE='26.3.1'
def fetch(url):
    req=urllib.request.Request(url,headers={'User-Agent':'ERP360-acceptance-audit/1'})
    with urllib.request.urlopen(req,timeout=45) as r:return json.load(r)
def run(output):
    report={'queried_utc':datetime.datetime.now(datetime.timezone.utc).isoformat(),'observed':'25.0.1',
            'candidate':CANDIDATE,'status':'incomplete','commercial_ready':False,
            'distribution_modified':False,'advisories':[]}
    try:
        for id in IDS:
            doc=fetch('https://api.osv.dev/v1/vulns/'+id)
            if doc.get('id')!=id:raise ValueError('advisory ID mismatch')
            fixes=[]
            for a in doc.get('affected',[]):
                if a.get('package',{}).get('ecosystem')=='PyPI' and a.get('package',{}).get('name','').lower()=='pip':
                    for r in a.get('ranges',[]):
                        fixes.extend(e['fixed'] for e in r.get('events',[]) if 'fixed' in e)
            report['advisories'].append({'id':id,'aliases':doc.get('aliases',[]),'summary':doc.get('summary'),'severity':doc.get('severity',[]),'fixed_versions':sorted(set(fixes)),'withdrawn':doc.get('withdrawn')})
        # Merge records only when identifiers/aliases actually overlap.
        groups=[]
        for a in report['advisories']:
            ids={a['id'],*a['aliases']}
            overlaps=[g for g in groups if g&ids]
            for g in overlaps:ids.update(g);groups.remove(g)
            groups.append(ids)
        report['identifier_groups']=[sorted(g) for g in groups]
        report['observed_osv']=osv_query({'pip':'25.0.1'})
        report['candidate_osv']=osv_query({'pip':CANDIDATE})
        release=fetch('https://pypi.org/pypi/pip/'+CANDIDATE+'/json')
        wheels=[x for x in release.get('urls',[]) if x.get('filename')=='pip-'+CANDIDATE+'-py3-none-any.whl' and not x.get('yanked')]
        if len(wheels)!=1:raise ValueError('candidate wheel unavailable')
        wheel=wheels[0];sha=wheel['digests']['sha256']
        if not re.fullmatch('[a-f0-9]{64}',sha):raise ValueError('invalid hash')
        url=wheel['url']
        if not url.startswith('https://files.pythonhosted.org/'):raise ValueError('unexpected wheel host')
        report['wheel']={'filename':wheel['filename'],'sha256':sha,'upload_time':wheel.get('upload_time_iso_8601'),'requires_python':release['info'].get('requires_python')}
        if not report['candidate_osv'][0]['vulnerabilities']:
            with tempfile.TemporaryDirectory(prefix='erp360-pip-audit-') as td:
                folder=Path(td);local=folder/wheel['filename']
                with urllib.request.urlopen(url,timeout=60) as r:local.write_bytes(r.read())
                if hashlib.sha256(local.read_bytes()).hexdigest()!=sha:raise ValueError('wheel hash mismatch')
                env=folder/'venv';venv.EnvBuilder(with_pip=True).create(env)
                py=env/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
                subprocess.run([str(py),'-I','-m','pip','--isolated','--disable-pip-version-check','install','--no-index','--no-deps',str(local)],check=True,timeout=90)
                subprocess.run([str(py),'-I','-c',"import pip; assert pip.__version__=="+repr(CANDIDATE)],check=True,timeout=30)
                subprocess.run([str(py),'-I','-m','pip','--isolated','--disable-pip-version-check','check'],check=True,timeout=30)
                report['disposable_install_passed']=True
        report['status']='complete'
    finally:
        with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
        print('PIP_REVIEW',json.dumps({'status':report['status'],'records':len(report['advisories']),'groups':len(report.get('identifier_groups',[])),'candidate':CANDIDATE,'candidate_osv_count':sum(len(x['vulnerabilities']) for x in report.get('candidate_osv',[])),'disposable_install_passed':report.get('disposable_install_passed',False),'wheel':report.get('wheel')}),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,required=True)
    run(p.parse_args().output)
