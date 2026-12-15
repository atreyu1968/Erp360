"""Validate Lab 5 SBOMs against exact official CycloneDX 1.6 schema Git blobs."""
import hashlib,json
from pathlib import Path
from jsonschema import Draft7Validator,RefResolver
REVISION='55343ba19dee1785acf1ce9191540d5fd7b590db'
BLOBS={'bom-1.6.schema.json':'d52d4631b42c3c6370bc545e369611327ff6e1c8',
       'spdx.schema.json':'d081ef979232166476cb25eb4e33edb1f6ba83da',
       'jsf-0.82.schema.json':'f46bfb1e52731ad1280123ff3e2bd29bd18d4bc2'}
store={};observed={}
for name,expected in BLOBS.items():
    raw=(Path('cyclonedx-official/schema')/name).read_bytes()
    blob=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
    if blob!=expected:raise ValueError('Schema blob mismatch: '+name)
    doc=json.loads(raw)
    for protocol in ('http','https'):
        store[protocol+'://cyclonedx.org/schema/'+name]=doc
    observed[name]={'git_blob':blob,'sha256':hashlib.sha256(raw).hexdigest()}
def no_network(uri):raise ValueError('Unpinned schema reference: '+uri)
root=store['http://cyclonedx.org/schema/bom-1.6.schema.json']
resolver=RefResolver.from_schema(root,store=store,handlers={'http':no_network,'https':no_network,'file':no_network})
validator=Draft7Validator(root,resolver=resolver)
results={}
for file in sorted(Path('sbom').glob('*.cdx.json')):
    data=json.loads(file.read_text(encoding='utf-8'))
    validator.validate(data)
    if data['compositions']!=[{'aggregate':'incomplete','assemblies':[data['metadata']['component']['bom-ref']]}]:
        raise ValueError('Completeness declaration changed')
    results[file.name]={'sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'schema_valid':True,'entries':len(data['components'])}
if len(results)!=2:raise ValueError('Expected two SBOMs')
report={'validation':'passed','official_schema_revision':REVISION,'schemas':observed,'files':results,'commercial_clearance':False,'limitations':'Schema validation only; not a completeness or security assessment.'}
Path('sbom/VALIDACION-ESQUEMA.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('LAB5_SBOM_SCHEMA',json.dumps(report))
