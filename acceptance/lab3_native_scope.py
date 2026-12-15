"""Identify actual native library versions and scope the three setuptools advisories."""
import argparse,hashlib,json,os,sqlite3,ssl,sys,zipfile
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exact_lab3_load import EXPECTED,VERSION,verify_package,run,sha

MODULES={'GHSA-5rjg-fvgr-3xxf':'setuptools/package_index.py',
         'GHSA-h35f-9h28-mq5c':'setuptools/command/egg_info.py',
         'GHSA-xmj3-9gf7-h52w':'setuptools/wheel.py'}
MANIFEST='11885a895536bbc3dbf956f493d775fab0ba0bcde182b8d2549f2cbd2ed9fd76'
RESOURCE='bdb4c9d3faee5201b1423944aacaee16688d3d5ca1dadf6afb3c930d3d39df12'
def evaluate(paths):
    paths=[s.lower().replace(chr(92),'/') for s in paths]
    return {k:[p for p in paths if p.endswith('/'+v) or p==v or
              p.endswith('/'+v+'c') or p==v+'c' or
              ('/setuptools/' in '/'+p and '/__pycache__/' in p and
               p.rsplit('/',1)[-1].startswith(v.rsplit('/',1)[-1][:-3]+'.'))]
            for k,v in MODULES.items()}
def inspect(edition,output):
    assert os.name=='nt' and sys.version_info[:3]==(3,14,11) and sqlite3.sqlite_version=='3.55.0'
    import pip,pyexpat,zlib,tkinter
    from PIL import features
    from lxml import etree
    from cryptography.hazmat.backends.openssl.backend import backend
    assert pip.__version__=='26.3.1'
    vendor=Path(pip.__file__).resolve().parent/'_vendor'
    assert sha(vendor/'vendor.txt')==MANIFEST
    assert sha(vendor/'pkg_resources'/'__init__.py')==RESOURCE
    installed=evaluate(p.relative_to(vendor).as_posix() for p in vendor.rglob('*') if p.is_file())
    auxiliary=Path(sys.base_prefix)/'Lib'/'ensurepip'/'_bundled'/'pip-26.3-py3-none-any.whl'
    with zipfile.ZipFile(auxiliary) as z:
        aux=evaluate(z.namelist())
        aux_manifest=hashlib.sha256(z.read('pip/_vendor/vendor.txt')).hexdigest()
    with closing(sqlite3.connect(':memory:')) as c:
        source=c.execute('SELECT sqlite_source_id()').fetchone()[0]
    native={'cpython':sys.version.split()[0],'sqlite':sqlite3.sqlite_version,'sqlite_source_id':source,
        'cpython_openssl':ssl.OPENSSL_VERSION,'cryptography_openssl':backend.openssl_version_text(),
        'lxml_libxml2_runtime':etree.LIBXML_VERSION,'lxml_libxml2_compiled':etree.LIBXML_COMPILED_VERSION,
        'lxml_libxslt_runtime':etree.LIBXSLT_VERSION,'lxml_libxslt_compiled':etree.LIBXSLT_COMPILED_VERSION,
        'expat':pyexpat.EXPAT_VERSION,'zlib_runtime':zlib.ZLIB_RUNTIME_VERSION,
        'tcl':tkinter.Tcl().eval('info patchlevel'),'pillow_features':{k:features.version(k) for k in sorted(features.get_supported())}}
    observations=[{'id':k,'affected_module':v,'installed_matches':installed[k],'auxiliary_matches':aux[k],
        'proposed_disposition':'under_investigation' if installed[k] or aux[k] else 'candidate_not_affected_code_not_present',
        'approval_required':True} for k,v in MODULES.items()]
    report={'edition':edition,'version':VERSION,'build_run':49638229286,'package_sha256':EXPECTED[edition][2],
        'pip_vendor_manifest_sha256':MANIFEST,'pkg_resources_sha256':RESOURCE,
        'auxiliary_wheel_sha256':sha(auxiliary),'auxiliary_manifest_sha256':aux_manifest,
        'setuptools_full_directory_present':(vendor/'setuptools').exists(),'observations':observations,
        'native_runtime_versions':native,'commercial_clearance':False,
        'limitations':['Named module presence test only; not proof against renamed or embedded implementation.',
          'Disposition is provisional and requires independent review. No signed VEX.',
          'Native versions are inventory evidence, not a vulnerability assessment.',
          'Other components including libffi, bzip2, xz, libmpdec and static libraries require provenance.']}
    with output.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    print('LAB3_SCOPE',json.dumps(report),flush=True)
def stage(folder,edition,output):
    assert os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true'
    p=verify_package(folder,edition)
    if edition=='offline':
        target=Path(os.environ['LOCALAPPDATA'])/'ERP360'
        assert not target.exists() and not target.with_name('ERP360 Distribution').exists()
        run([p,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        python=target/'releases'/active['release']/'.venv'/'Scripts'/'python.exe'
    else:
        dest=folder/'extracted';dest.mkdir()
        with zipfile.ZipFile(p) as z:
            assert z.testzip() is None
            for i in z.infolist():assert (dest/i.filename).resolve().is_relative_to(dest.resolve())
            z.extractall(dest)
        target=dest/'ERP360 Portable'
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        python=target/'releases'/'portable'/'.runtime'/'python.exe'
    assert active['version']==VERSION and active['schema']==112
    run([python,'-I',Path(__file__).resolve(),'inspect','--edition',edition,'--output',output])
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='mode',required=True)
    for mode in ('stage','inspect'):
        a=sub.add_parser(mode);a.add_argument('--edition',choices=EXPECTED,required=True);a.add_argument('--output',type=Path,required=True)
        if mode=='stage':a.add_argument('--folder',type=Path,required=True)
    a=p.parse_args()
    if a.mode=='stage':stage(a.folder.resolve(),a.edition,a.output.resolve())
    else:inspect(a.edition,a.output.resolve())
