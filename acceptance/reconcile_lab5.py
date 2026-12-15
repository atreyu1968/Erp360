"""Read-only reconciliation of frozen Lab 5 packages and original CI evidence.

No binaries are executed. This is a technical evidence check, never RC approval.
"""
import argparse,hashlib,io,json,re,zipfile
from pathlib import Path
V='0.11.0-beta.3-lab.5'
BUILD=49657272975
SOURCE='03f2aa893759026753eca6dae8c528bdf7ecd38e'
LOCK='0202813a02e5e2461da6c52ddfde0cb7d5550bea9c2eb94d348ae160b112cf1d'
DLL='1f6993a4eb45403b6bf7145a1f08193634aea21b69b84ee8ce5ce2861e7ac94d'
DATA={
 'offline':{'artifact':16935635345,'outer':'9b327978c06af223ab116a4f9cef418b16f433dd5d23efad63a4a6eb8aa0604f','bytes':48559898,'inner':'9c453570d957df46c583de4a3595fb10521967cdd2eb56a8a673323f72c4d064','member':'windows/ERP360-Local-Setup-'+V+'-Offline.exe','evidence_artifact':16935980684,'evidence':'f71018060e7912d83d16d309a74e4a15f31e352d22b6dfc396e0ecf79bc1dd17'},
 'portable':{'artifact':16933159521,'outer':'40570d66970828320e0837e93c1e58cccf46db283e155d60509257d30ea82a20','bytes':66697484,'inner':'5e555a5b1686e6618f2e946395afba842c4cb2a2ae977e8efd943b0b8c426384','member':'portable/ERP360-Local-Portable-'+V+'-x64.zip','evidence_artifact':16936795061,'evidence':'4502daae2c7046b6071136980c64a5b77ce128cf697e2c6cb02932187d31783b'}}
UPGRADE='05d0df1579e838811b3169474a3828d1fead4480aa986557c935c3cd0d003753'
def require(ok,message):
    if not ok:raise ValueError(message)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def norm(s):return re.sub(r'[-_.]+','-',s).lower()
def open_exact(path,expected):
    with path.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
    require(actual==expected,'Unexpected artifact digest: '+path.name)
    z=zipfile.ZipFile(path)
    try:
        require(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,'Invalid ZIP: '+path.name)
    except BaseException:z.close();raise
    return z
def lock_entries(raw):
    require(sha(raw)==LOCK,'Incorrect lock hash')
    out={}
    for line in raw.decode('utf-8').splitlines():
        if not line.strip() or line.startswith('#'):continue
        m=re.fullmatch(r'([A-Za-z0-9_.-]+)==([^\s]+) --hash=sha256:([a-f0-9]{64})',line.strip())
        require(m is not None,'Invalid lock')
        n,v,h=m.groups();n=norm(n)
        require(n not in out,'Duplicate lock name')
        out[n]=(v,h)
    require(len(out)==29,'Unexpected lock size')
    return out
def package(folder,ed):
    d=DATA[ed]
    with open_exact(folder/f'ERP360-Lab5-{ed.title()}-artifact.zip',d['outer']) as z:
        member=d['member']
        require(set(z.namelist())=={member,member+'.sha256'},'Unexpected package contents')
        raw=z.read(member)
        require(len(raw)==d['bytes'] and sha(raw)==d['inner'],'Inner package identity')
        sidecar=z.read(member+'.sha256').decode('ascii').split()
        require(sidecar==[d['inner'],Path(member).name],'Checksum sidecar')
        if ed=='portable':
            with zipfile.ZipFile(io.BytesIO(raw)) as inner:
                require(inner.testzip() is None,'Portable CRC')
                names=inner.namelist()
                require(len(names)==len(set(names)),'Duplicate ZIP member')
                name=[n for n in names if n.endswith('/windows-cp314-security.lock')]
                require(len(name)==1,'Portable lock missing or duplicate')
                return lock_entries(inner.read(name[0]))
def evidence(folder,ed,lock):
    d=DATA[ed];versions={n:v for n,(v,h) in lock.items()}
    with open_exact(folder/f'ERP360-Lab5-Acceptance-{ed.title()}.zip',d['evidence']) as z:
        require(set(z.namelist())=={'exact-load.json','native-inventory.json','runtime-inventory.json','native-scope.json','osv-lab5.json'},'Unexpected evidence set')
        load,native,runtime,scope,osv=[json.loads(z.read(n)) for n in ('exact-load.json','native-inventory.json','runtime-inventory.json','native-scope.json','osv-lab5.json')]
        for x in (native,scope,osv):
            require(x['version']==V and x['edition']==ed and x['build_run']==BUILD,'Evidence identity')
        for x in (native,scope):require(x['package_sha256']==d['inner'],'Evidence package mismatch')
        require(load['version']==V and load['status']=='passed' and load['sqlite_dll_sha256']==DLL,'Load identity/status')
        require(all(load[k]==v for k,v in {'sessions':16,'companies':2,'posted_entries':130,'write_requests':288,'duplicate_shared_replays':14,'sqlite':'3.55.0','python':'3.14.11','pip':'26.3.1'}.items()),'Load counts')
        require(all(load[k] is True for k in ('cross_company_blocked','forced_server_restart_preserves_entries','application_integrity')),'Load checks')
        counts=load['concurrent_backup_counts']
        require(len(counts)==3 and all(type(n) is int and 0<=n<=130 for n in counts) and any(0<n<130 for n in counts),'Backup evidence')
        installed={norm(p['name']):p['version'] for p in runtime['packages']}
        require(len(runtime['packages'])==len(installed)==29 and installed==versions,'Runtime versions')
        require(runtime['environment_ok'] is True and runtime['pip_check_ok'] is True and runtime['direct_mismatches']==[],'Runtime checks')
        require({n:p['version'] for n,p in native['packages'].items()}==versions,'Native inventory versions')
        require(native['status']=='complete' and native['record_counts']=={'verified':2636,'unhashed':1517,'outside_prefix':0,'errors':0} and not native['record_errors'],'RECORD evidence')
        require(all(not p['missing_declared_license_files'] for p in native['packages'].values()),'Missing declared notices')
        if ed=='offline':
            w=native['offline_distribution']
            require(w['matches_manifest_and_installed'] is True and len(w['wheels'])==29,'Offline wheel evidence')
            require({norm(p['name']):(p['version'],p['sha256']) for p in w['wheels']}==lock,'Offline wheel lock mismatch')
        require(scope['native_runtime_versions']['lxml_libxslt_runtime']==[1,1,45] and scope['native_runtime_versions']['lxml_libxml2_runtime']==[2,11,9],'XML versions')
        require(len(scope['observations'])==3 and all(not x['installed_matches'] and not x['auxiliary_matches'] and x['approval_required'] is True for x in scope['observations']),'Advisory scope')
        require(osv['inventory_sha256']==sha(z.read('runtime-inventory.json')),'OSV inventory mismatch')
        require(osv['status']=='complete' and osv['packages']==29 and osv['affected_packages']==osv['records']==0,'OSV counts')
        require(len(osv['findings'])==29 and {norm(p['name']):p['version'] for p in osv['findings']}==versions and all(not p['vulnerabilities'] for p in osv['findings']),'OSV findings mismatch')
        require(all(x['production_ready'] is False for x in (load,native,osv)) and scope['commercial_clearance'] is False and runtime['commercial_clearance'] is False,'Invalid clearance')
        return {'artifact':d['artifact'],'evidence_artifact':d['evidence_artifact'],'package_sha256':d['inner'],'packages':29,'record_counts':native['record_counts'],'load':{k:load[k] for k in ('sessions','companies','posted_entries','write_requests','duplicate_shared_replays','concurrent_backup_counts','elapsed_seconds','p95_ms','max_ms')},'osv_records':0,'osv_queried_utc':osv['queried_utc'],'setuptools_scope':'provisional'}
def reconcile(folder):
    lock=package(folder,'portable')
    package(folder,'offline')
    editions={ed:evidence(folder,ed,lock) for ed in DATA}
    with open_exact(folder/'ERP360-Lab5-Upgrade-Evidence.zip',UPGRADE) as z:
        u=json.loads(z.read('security-upgrade.json'))
        require(u['status']=='passed' and u['stage']=='complete' and u['production_ready'] is False,'Upgrade result')
        require(u['active_before']['version']=='0.11.0-beta.2' and u['active_after']['version']==V and u['active_before']['schema']==u['active_after']['schema']==112 and u['active_before']['release']!=u['active_after']['release'],'Upgrade identity')
        require(all(u[k] is True for k in ('beta2_verified','upgrade_preserves_data','old_runtime_retained','new_runtime_verified','backup_exists','uninstall_preserves_data')),'Upgrade evidence')
        require(u['rejection_cases']=={'modified_wheel':True,'missing_wheel':True,'missing_lock':True},'Rejection cases')
    return {'version':V,'source_commit':SOURCE,'schema':112,'build_run':BUILD,'lock_sha256':LOCK,
            'status':'evidence_reconciled','editions':editions,'upgrade':{'artifact':16935003274,'seconds':u['seconds'],'rejection_cases':u['rejection_cases']},
            'remaining_gates':['Full Lab 5 locked source regression (independent result required)','Physical pilot: 33 checks','Native and vendored vulnerability disposition','Redistribution and legal review','Authenticode and release decision'],
            'commercial_ready':False,'rc_authorized':False,
            'limitations':['Pinned original artifact hashes, not digital signature or author authentication.','Report checks consistency of evidence; does not rerun installer or attest truth of CI.','OSV coverage limited to the 29 installed distributions; no complete native or vendored security clearance.']}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--folder',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=reconcile(a.folder)
    with a.output.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    print('LAB5_EVIDENCE',json.dumps(result))
