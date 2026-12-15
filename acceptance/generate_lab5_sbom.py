"""Generate partial CycloneDX 1.6 inventories from frozen Lab 5 evidence; no code execution."""
import argparse, datetime, hashlib, io, json, re, uuid, zipfile
from pathlib import Path
VERSION='0.11.0-beta.3-lab.5'
SOURCE='03f2aa893759026753eca6dae8c528bdf7ecd38e'
BUILD=49657272975
LOCK='0202813a02e5e2461da6c52ddfde0cb7d5550bea9c2eb94d348ae160b112cf1d'
VENDOR='11885a895536bbc3dbf956f493d775fab0ba0bcde182b8d2549f2cbd2ed9fd76'
DATA={
 'Offline':('9b327978c06af223ab116a4f9cef418b16f433dd5d23efad63a4a6eb8aa0604f','9c453570d957df46c583de4a3595fb10521967cdd2eb56a8a673323f72c4d064','f71018060e7912d83d16d309a74e4a15f31e352d22b6dfc396e0ecf79bc1dd17',16935635345,16935980684),
 'Portable':('40570d66970828320e0837e93c1e58cccf46db283e155d60509257d30ea82a20','5e555a5b1686e6618f2e946395afba842c4cb2a2ae977e8efd943b0b8c426384','4502daae2c7046b6071136980c64a5b77ce128cf697e2c6cb02932187d31783b',16933159521,16936795061)}
def require(c,msg):
 if not c:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def exact(p,h):
 with p.open('rb') as f: require(hashlib.file_digest(f,'sha256').hexdigest()==h,f'Digest mismatch {p.name}')
 z=zipfile.ZipFile(p)
 require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),f'Invalid ZIP {p.name}')
 return z
def props(**kw):return [{'name':'erp360:'+k,'value':str(v)} for k,v in kw.items()]
def norm(n):return re.sub(r'[-_.]+','-',n).lower()
def component(ref,name,kind='library',version=None,**kw):
 c={'type':kind,'bom-ref':ref,'name':name}
 if version is not None:c['version']=version
 if kw:c['properties']=props(**kw)
 return c
def hashes(h):return [{'alg':'SHA-256','content':h}]
def main(folder,out):
 out.mkdir(exist_ok=True)
 evidence={};payloads={}
 for ed,(outer,inner,ev,art,eart) in DATA.items():
  with exact(folder/f'ERP360-Lab5-{ed}-artifact.zip',outer) as z:
   names=[n for n in z.namelist() if not n.endswith('.sha256')];require(len(names)==1,'Package entries')
   raw=z.read(names[0]);require(sha(raw)==inner,'Inner package hash');payloads[ed]=raw
  with exact(folder/f'ERP360-Lab5-Acceptance-{ed}.zip',ev) as z:
   inv,rt,scope=[json.loads(z.read(n)) for n in ('native-inventory.json','runtime-inventory.json','native-scope.json')]
   require(inv['package_sha256']==scope['package_sha256']==inner and inv['version']==scope['version']==VERSION,'Evidence identity')
   require(inv['build_run']==scope['build_run']==BUILD,'Build mismatch')
   evidence[ed]=(inv,rt,scope)
 with zipfile.ZipFile(io.BytesIO(payloads['Portable'])) as z:
  require(z.testzip() is None,'Portable CRC')
  def get(suffix):
   names=[n for n in z.namelist() if n.endswith(suffix)];require(len(names)==1,'Ambiguous member '+suffix);return z.read(names[0])
  lr=get('/windows-cp314-security.lock');vr=get('/pip/_vendor/vendor.txt')
  require(sha(lr)==LOCK and sha(vr)==VENDOR,'Lock/vendor hash mismatch')
 lock={}
 for line in lr.decode().splitlines():
  if not line.strip() or line.startswith('#'):continue
  m=re.fullmatch(r'([A-Za-z0-9_.-]+)==([^\s]+) --hash=sha256:([a-f0-9]{64})',line.strip());require(m is not None,'Bad lock')
  n,v,h=m.groups();require(norm(n) not in lock,'Duplicate lock');lock[norm(n)]=(v,h)
 vendor=[]
 for line in vr.decode().splitlines():
  if line.strip():
   n,v=line.strip().split('==');vendor.append((norm(n),v))
 require(len(lock)==29 and len(vendor)==18,'Unexpected counts')
 require(evidence['Offline'][2]['pip_vendor_manifest_sha256']==VENDOR,'Offline vendor identity')
 require(evidence['Offline'][2]['native_runtime_versions']==evidence['Portable'][2]['native_runtime_versions'],'Native versions differ')
 wheels={norm(w['name']):w for w in evidence['Offline'][0]['offline_distribution']['wheels']}
 require({n:(w['version'],w['sha256']) for n,w in wheels.items()}==lock,'Wheel identities')
 stats={}
 for ed,(inv,rt,scope) in evidence.items():
  comps=[];vers=scope['native_runtime_versions'];ref='erp360:'+ed.lower()
  require({norm(p['name']):p['version'] for p in rt['packages']}=={n:v for n,(v,h) in lock.items()},'Installed version mismatch')
  for p in sorted(rt['packages'],key=lambda x:norm(x['name'])):
   n=norm(p['name']);v,h=lock[n];w=wheels[n]
   c=component('python:'+n,n,version=v,scope='installed Python distribution',wheel_filename=Path(w['path']).name,wheel_sha256=h,license_expression_declared=p.get('declared_license_expression') or '',license_text_declared=p.get('declared_license') or '',direct=str(p['direct']).lower())
   c['purl']=f'pkg:pypi/{n}@{v}'
   comps.append(c)
  for w in inv['private_runtime']['auxiliary_wheels']:
   c=component('aux:'+w['path'],w['name'],version=w['version'],scope=w['scope'],path=w['path'],identity_note='Wheel metadata; PyPI provenance not established for test fixtures')
   c['hashes']=hashes(w['sha256']);comps.append(c)
  for n,v in vendor:
   comps.append(component('pip-vendor:'+n,n,version=v,scope='pip vendor manifest upstream identity',manifest_sha256=VENDOR,identity_note='Declared upstream version; actual subset or patches may differ'))
  native=[('cpython','CPython',vers['cpython'],'private runtime'),('sqlite','SQLite',vers['sqlite'],'CPython replacement DLL'),('ssl-cpython','OpenSSL',vers['cpython_openssl'].split()[1],'CPython'),('ssl-cryptography','OpenSSL',vers['cryptography_openssl'].split()[1],'cryptography'),('libxml2','libxml2','.'.join(map(str,vers['lxml_libxml2_runtime'])),'lxml'),('libxslt','libxslt','.'.join(map(str,vers['lxml_libxslt_runtime'])),'lxml'),('expat','Expat',vers['expat'].removeprefix('expat_'),'CPython'),('tcl','Tcl',vers['tcl'],'CPython'),('tk','Tk reported API',vers['pillow_features']['tkinter'],'Pillow/tkinter, patch version unconfirmed')]
  for key,name in [('avif','AVIF codec (Pillow report)'),('freetype2','FreeType'),('jpg_2000','OpenJPEG'),('libjpeg_turbo','libjpeg-turbo'),('libtiff','LibTIFF'),('littlecms2','Little CMS'),('webp','libwebp'),('zlib_ng','zlib-ng')]:
   native.append((key,name,vers['pillow_features'][key],'Pillow feature report'))
  for n,name,v,owner in native:
   comps.append(component('native:'+n,name,version=v,scope='observed runtime version',reported_by=owner,identity_note='Version observed, not independent source/patch provenance'))
  filecount=0
  for label,group in [('runtime',inv['private_runtime']),('venv',inv['installed_environment'])]:
   if group is None:continue
   for f in group['native']:
    c=component('file:'+label+':'+f['path'],f['path'],'file',scope=label,bytes=f['bytes'],record_owners=','.join(f.get('record_owners',[])))
    c['hashes']=hashes(f['sha256']);comps.append(c);filecount+=1
  root=component(ref,'ERP360 Local '+ed,'application',VERSION,source_commit=SOURCE,build_run=BUILD,schema=112,artifact_id=DATA[ed][3],evidence_artifact_id=DATA[ed][4],lock_sha256=LOCK,clearance='false')
  root['hashes']=hashes(DATA[ed][1]);root['externalReferences']=[{'type':'distribution','url':f'https://github.com/atreyu1968/Erp360/actions/runs/{BUILD}/artifacts/{DATA[ed][3]}'},{'type':'vcs','url':f'https://github.com/atreyu1968/Erp360/commit/{SOURCE}'}]
  require(len({c['bom-ref'] for c in comps+[root]})==len(comps)+1,'Duplicate BOM refs')
  bom={'$schema':'http://cyclonedx.org/schema/bom-1.6.schema.json','bomFormat':'CycloneDX','specVersion':'1.6','serialNumber':'urn:uuid:'+str(uuid.uuid5(uuid.NAMESPACE_URL,DATA[ed][1])),'version':1,'metadata':{'timestamp':datetime.datetime.now(datetime.timezone.utc).isoformat(),'component':root,'properties':props(completeness='partial',scope='observed inventory; no inferred dependency graph',native_review='pending',commercial_clearance='false',zlib_compatibility_report=vers['zlib_runtime'],jpeg_compatibility_report=vers['pillow_features']['jpg'])},'components':comps,'compositions':[{'aggregate':'incomplete','assemblies':[ref]}]}
  path=out/f'ERP360-Lab5-{ed}.cdx.json';path.write_text(json.dumps(bom,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
  stats[ed]={'python_distributions':29,'auxiliary_wheels':len(inv['private_runtime']['auxiliary_wheels']),'vendored_identities':18,'native_version_observations':len(native),'native_file_paths':filecount,'bom_component_entries':len(comps),'sha256':sha(path.read_bytes())}
 report={'status':'partial_sbom_created','schema_validation':'not performed by generator; separate validation required','source_commit':SOURCE,'build_run':BUILD,'editions':stats,'unresolved':['Complete dependency graph','Source/patch provenance for static and bundled native libraries','libffi, bzip2, xz, libmpdec and compiler/runtime redistributables','Exact Tk patch version','Native CVE disposition and vendored code scope','Installer/compiler assets, first-party and font/source obligations','Independent legal and release approval'],'commercial_clearance':False}
 (out/'INFORME-SBOM.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
 print(json.dumps(report,indent=2))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--folder',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.folder,a.output)
