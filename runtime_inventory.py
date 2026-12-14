"""Read-only inventory of the actual ERP360 Python environment."""
import argparse
import csv
import io
import importlib.metadata as md
import json
import platform
import re
import sqlite3
import ssl
import subprocess
import sys
import sysconfig
from pathlib import Path

def normalize(name):
    return re.sub(r'[-_.]+','-',name).lower()

def read_pins(path):
    pins={}
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        line=line.strip()
        if not line or line.startswith('#'):continue
        match=re.fullmatch(r'([A-Za-z0-9_.-]+)==([^\s;]+)',line)
        if not match:raise ValueError('Requisito no fijado: '+line)
        key=normalize(match[1])
        if key in pins:raise ValueError('Requisito duplicado: '+key)
        pins[key]=match[2]
    return pins

def collect(requirements, distributions):
    pins=read_pins(requirements)
    packages={}
    for d in distributions:
        m=d.metadata
        name=m.get('Name')
        version=m.get('Version')
        if not name or not version:raise ValueError('Distribución sin identidad')
        key=normalize(name)
        if key in packages:raise ValueError('Distribución duplicada: '+key)
        notices=[]
        # Python 3.13 may omit missing files from Distribution.files.
        # RECORD is the installation evidence, including files now missing.
        record=d.read_text('RECORD')
        files=(row[0] for row in csv.reader(io.StringIO(record)) if row and row[0]) if record is not None else (d.files or ())
        for file in files:
            path=str(file).replace('\\','/')
            parts=path.split('/')
            if not any(p.endswith('.dist-info') for p in parts):continue
            if '/licenses/' in path.lower() or re.match(r'(?i)^(licen[cs]e|copying|notice|copyright|authors)([._-]|$)',parts[-1]):
                notices.append({'path':path,'present':d.locate_file(file).is_file()})
        packages[key]={'name':name,'version':version,'direct':key in pins,
            'declared_license_expression':m.get('License-Expression'),
            'declared_license':m.get('License'),
            'license_classifiers':[c for c in m.get_all('Classifier',[]) if c.startswith('License ::')],
            'declared_license_files':m.get_all('License-File',[]),
            'notice_files':sorted(notices,key=lambda n:n['path'])}
    mismatches=[{'name':k,'expected':v,'installed':packages.get(k,{}).get('version')}
                for k,v in sorted(pins.items()) if packages.get(k,{}).get('version')!=v]
    return {'direct_requirements':pins,'packages':[packages[k] for k in sorted(packages)],
            'direct_mismatches':mismatches}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--requirements',required=True,type=Path)
    args=parser.parse_args()
    # Restrict inventory to the active interpreter's own installation paths.
    paths=sorted({sysconfig.get_path(k) for k in ('purelib','platlib')})
    result=collect(args.requirements,md.distributions(path=paths))
    check=subprocess.run([sys.executable,'-I','-m','pip','--isolated','--disable-pip-version-check','check'],
                         capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=120)
    result.update({'format_version':1,'product':'ERP360 Local','scope':'installed-python-environment',
        'runtime':{'python':platform.python_version(),'sqlite':sqlite3.sqlite_version,
                   'openssl':ssl.OPENSSL_VERSION,'architecture':platform.machine()},
        'pip_check_ok':check.returncode==0,
        'review_required':True,'commercial_clearance':False})
    result['environment_ok']=not result['direct_mismatches'] and result['pip_check_ok']
    print(json.dumps(result,ensure_ascii=True,indent=2))
    return 0 if result['environment_ok'] else 1

if __name__=='__main__':raise SystemExit(main())
