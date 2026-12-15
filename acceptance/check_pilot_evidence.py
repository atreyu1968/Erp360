"""Validate completeness of pilot evidence, not truth or commercial compliance."""
import argparse
import datetime
import json
from pathlib import Path
import re
import sys
TEMPLATE=Path(__file__).with_name('physical-pilot-template.json')
IDENTITY=('format','version','schema','source_commit','candidate_run','synthetic_data_only','distribution_scope','offline_sha256','portable_sha256','lock_sha256')
STATES={'not_run','pass','fail'}
def evaluate(report):
    expected=json.loads(TEMPLATE.read_text(encoding='utf-8'))
    if not isinstance(report,dict) or any(type(report.get(k)) is not type(expected[k]) or report[k]!=expected[k] for k in IDENTITY):
        raise ValueError('candidate identity mismatch')
    rows=report.get('checks')
    if not isinstance(rows,list):raise ValueError('checks required')
    required={r['id']:r for r in expected['checks']}
    seen=set();passed=[];failed=[];pending=[]
    for row in rows:
        if not isinstance(row,dict):raise ValueError('invalid row')
        key=row.get('id')
        if not isinstance(key,str) or key not in required or key in seen:raise ValueError('unknown or duplicate check')
        seen.add(key)
        for field in ('label','criterion'):
            if row.get(field)!=required[key][field]:raise ValueError('criterion mismatch: '+key)
        state=row.get('status')
        if not isinstance(state,str) or state not in STATES:raise ValueError('invalid state: '+key)
        for field in ('date','environment','reviewer_role','evidence_ref','notes'):
            value=row.get(field)
            if not isinstance(value,str) or len(value)>500:raise ValueError('invalid field: '+key)
        if state!='not_run':
            for field in ('date','environment','reviewer_role','evidence_ref'):
                if not row[field].strip():raise ValueError('missing evidence field: '+key)
            datetime.date.fromisoformat(row['date'])
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}',row['evidence_ref']):raise ValueError('use anonymized evidence ID, not path or URL')
        if state=='fail' and not row['notes'].strip():raise ValueError('failure requires notes: '+key)
        {'pass':passed,'fail':failed,'not_run':pending}[state].append(key)
    if seen!=set(required):raise ValueError('missing checks')
    return {'version':expected['version'],'required':len(required),'passed':len(passed),'failed':failed,'pending':pending,
            'evidence_fields_complete':not failed and not pending,
            'commercial_ready':False,'rc_authorized':False,
            'limitations':'Validates format and completeness only; does not authenticate evidence or authorize release.'}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path)
    p.add_argument('--require-complete',action='store_true')
    a=p.parse_args()
    try:
        result=evaluate(json.loads(a.report.read_text(encoding='utf-8')))
        print(json.dumps(result,indent=2))
    except (OSError,ValueError,TypeError) as e:
        print(str(e),file=sys.stderr);sys.exit(2)
    if a.require_complete and not result['evidence_fields_complete']:sys.exit(1)
