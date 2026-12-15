"""Check CycloneDX JSON schema, not completeness/security of inventory."""
import hashlib,json,urllib.parse,urllib.request
from pathlib import Path
from jsonschema import Draft7Validator,RefResolver
BASE='https://cyclonedx.org/schema/'
def schema(uri):
    u=urllib.parse.urlparse(uri)
    if u.hostname!='cyclonedx.org' or not u.path.startswith('/schema/') or u.query or '..' in u.path:
        raise ValueError('Unexpected schema reference: '+uri)
    target=BASE+u.path.split('/schema/',1)[1]
    with urllib.request.urlopen(target,timeout=45) as r:
        if urllib.parse.urlparse(r.geturl()).hostname!='cyclonedx.org':
            raise ValueError('Unexpected schema redirect')
        raw=r.read(8*1024*1024+1)
    if len(raw)>8*1024*1024:raise ValueError('Schema too large')
    observed[target]=hashlib.sha256(raw).hexdigest()
    return json.loads(raw)
observed={}
root=schema(BASE+'bom-1.6.schema.json')
resolver=RefResolver.from_schema(root,handlers={'http':schema,'https':schema})
validator=Draft7Validator(root,resolver=resolver)
results={}
for file in sorted(Path('sbom').glob('*.cdx.json')):
    data=json.loads(file.read_text(encoding='utf-8'))
    validator.validate(data)
    if data['compositions']!=[{'aggregate':'incomplete','assemblies':[data['metadata']['component']['bom-ref']]}]:
        raise ValueError('Completeness declaration changed')
    results[file.name]={'sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'schema_valid':True,'entries':len(data['components'])}
if len(results)!=2:raise ValueError('Expected two SBOMs')
report={'validation':'passed','schemas':observed,'files':results,'commercial_clearance':False,'limitations':'Schema validation only; schema documents fetched during CI, not pinned in advance; no claim of SBOM completeness.'}
Path('sbom/VALIDACION-ESQUEMA.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('LAB5_SBOM_SCHEMA',json.dumps(report))
