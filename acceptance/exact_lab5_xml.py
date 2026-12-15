"""Read-only acceptance of exact Lab 5 binaries on disposable Windows CI.
No production data, no reconstruction, no approval. Stage only original package.
"""
import argparse, hashlib, json, os, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

VERSION = '0.11.0-beta.3-lab.5'
LOCK_SHA = '0202813a02e5e2461da6c52ddfde0cb7d5550bea9c2eb94d348ae160b112cf1d'
WHEEL_SHA = '4507e3c6e0586c7d26aae76afe0c397a438f428ec8b9924ed60b2a482b6c24c7'
WHEEL_NAME = 'lxml-6.2.1-cp314-cp314-win_amd64.whl'
def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()
def save(p, data):
    p.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
def stage(folder, edition, wheel, report):
    from exact_lab5_load import verify_package, run
    assert os.name == 'nt' and os.environ.get('GITHUB_ACTIONS') == 'true'
    p = verify_package(folder,edition)
    assert wheel.name == WHEEL_NAME and sha(wheel) == WHEEL_SHA
    if edition == 'offline':
        target = Path(os.environ['LOCALAPPDATA'])/'ERP360'
        assert not target.exists() and not target.with_name('ERP360 Distribution').exists()
        run([p,'/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART'])
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        release=target/'releases'/active['release']
        py=release/'.venv'/'Scripts'/'python.exe'
    else:
        target=folder/'xml-extracted'
        target.mkdir()
        with zipfile.ZipFile(p) as z:
            assert z.testzip() is None
            for i in z.infolist():
                assert (target/i.filename).resolve().is_relative_to(target.resolve())
            z.extractall(target)
        target=target/'ERP360 Portable'
        active=json.loads((target/'active.json').read_text(encoding='utf-8'))
        release=target/'releases'/'portable'
        py=release/'.runtime'/'python.exe'
    assert active['version']==VERSION and active['schema']==112
    lock=release/'windows-cp314-security.lock'
    assert sha(lock)==LOCK_SHA
    run([py,'-I',release/'dependency_lock.py','--lock',lock,'--installed'])
    run([py,'-I',Path(__file__).resolve(),'probe','--release',release,'--edition',edition,
         '--wheel',wheel,'--report',report,'--package-sha',sha(p)],cwd=release)
def probe(release,edition,wheel,report,package_sha):
    import sqlite3
    import lxml
    from lxml import etree as E
    assert sys.platform=='win32' and sys.version_info[:3]==(3,14,11)
    assert E.LXML_VERSION[:3]==(6,2,1) and sqlite3.sqlite_version=='3.55.0'
    assert wheel.name==WHEEL_NAME and sha(wheel)==WHEEL_SHA
    lp=Path(lxml.__file__).resolve().parent
    assert lp.is_relative_to(release.resolve()), str(lp)
    checks=[]
    with zipfile.ZipFile(wheel) as z:
        for name in sorted(z.namelist()):
            if name.startswith('lxml/') and name.lower().endswith(('.pyd','.dll')):
                rel=name.removeprefix('lxml/')
                path=lp/rel
                h=hashlib.sha256(z.read(name)).hexdigest()
                checks.append({'path':rel,'wheel_sha256':h,'installed_sha256':sha(path) if path.is_file() else None})
    native={p.relative_to(lp).as_posix() for p in lp.rglob('*') if p.is_file() and p.suffix.lower() in ('.pyd','.dll')}
    binary_match=bool(checks) and all(c['wheel_sha256']==c['installed_sha256'] for c in checks) and native=={c['path'] for c in checks}
    sys.path.insert(0,str(release))
    import facturae_lab as F, facturae_inbox as I, facturae_sign_lab as S
    from fastapi import HTTPException
    from signxml.exceptions import InvalidInput,InvalidSignature
    for m in (F,I,S):
        assert Path(m.__file__).resolve().is_relative_to(release.resolve())
    p={'environment':'SYNTHETIC_ISSUANCE_ONLY','kind':'alta','base_cents':125000,
       'tax_cents':8750,'region':'IGIC','rate':7,'identity':{'number':'AUDIT-XML-1','issued':'15-12-2026'}}
    class Cases(unittest.TestCase):
        def setUp(self): self.raw=F.build(p)
        def dtd(self,doc,encoding='UTF-8'):
            return E.tostring(E.fromstring(self.raw),encoding=encoding,doctype=doc,xml_declaration=True)
        def test_valid(self):
            d=I.parse(self.raw)
            self.assertEqual(d['totals']['InvoiceTotal'],'1337.50')
            self.assertFalse(d['signature_verified'])
        def test_oversized(self):
            with self.assertRaises(ValueError): I.parse(b'x'*(I.LIMIT+1))
        def test_malformed(self):
            with self.assertRaises((ValueError,E.LxmlError)): I.parse(b'<Facturae>')
        def test_dtd_utf8(self):
            with self.assertRaises((ValueError,E.LxmlError)): I.parse(self.dtd('<!DOCTYPE fe:Facturae>'))
        def test_dtd_utf16(self):
            with self.assertRaises((ValueError,E.LxmlError)): I.parse(self.dtd('<!DOCTYPE fe:Facturae>','UTF-16'))
        def test_external_dtd_synthetic(self):
            with tempfile.TemporaryDirectory() as t:
                f=Path(t)/'canary.txt'; f.write_text('SYNTHETIC_ONLY')
                with self.assertRaises((ValueError,E.LxmlError)):
                    I.parse(self.dtd(f'<!DOCTYPE fe:Facturae SYSTEM "{f.as_uri()}">'))
        def test_duplicate_field(self):
            root=E.fromstring(self.raw)
            E.SubElement(root.find('Invoices/Invoice/InvoiceHeader'),'InvoiceNumber').text='OTHER'
            with self.assertRaises(ValueError): I.parse(E.tostring(root))
        def test_deep(self):
            with self.assertRaises((ValueError,E.LxmlError)): I.parse(b'<a>'*300+b'</a>'*300)
        def test_http_error_mapping(self):
            with self.assertRaises(HTTPException) as ex: I.describe(b'<broken')
            self.assertEqual(ex.exception.status_code,422)
        def test_signature_dtd(self):
            with self.assertRaises((ValueError,E.LxmlError)): S.parse(self.dtd('<!DOCTYPE fe:Facturae>'))
        def test_signature_tamper(self):
            signed,cert=S.sign_lab(self.raw); self.assertTrue(S.verify_lab(signed,cert,self.raw))
            root=E.fromstring(signed); root.find('Invoices/Invoice/InvoiceTotals/InvoiceTotal').text='1.00'
            with self.assertRaises((ValueError,E.LxmlError,InvalidSignature,InvalidInput)):
                S.verify_lab(E.tostring(root),cert,self.raw)
        def test_signature_wrong_certificate(self):
            signed,cert=S.sign_lab(self.raw); _,other=S.generate_certificate()
            with self.assertRaises((ValueError,E.LxmlError,InvalidSignature,InvalidInput)):
                S.verify_lab(signed,other,self.raw)
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Cases))
    data={'edition':edition,'version':VERSION,'package_sha256':package_sha,'wheel_sha256':sha(wheel),
          'lxml':E.LXML_VERSION,'libxml2':E.LIBXML_VERSION,'libxslt':E.LIBXSLT_VERSION,
          'native_binaries':checks,'unexpected_native':sorted(native-{c['path'] for c in checks}),
          'wheel_binary_match':binary_match,'tests_run':result.testsRun,
          'failures':[str(x[0]) for x in result.failures],'errors':[str(x[0]) for x in result.errors],
          'skipped':[str(x[0]) for x in result.skipped],
          'passed':binary_match and result.wasSuccessful() and result.testsRun==12 and not result.skipped,
          'production_ready':False,
          'limitations':['Not a complete native CVE disposition or physical pilot.',
                         'Rejection tests are not proof of absence of memory-safety vulnerabilities.']}
    save(report,data)
    if not data['passed']: raise SystemExit(1)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    a.add_argument('mode',choices=('stage','probe')); a.add_argument('--edition',choices=('offline','portable'),required=True)
    a.add_argument('--folder',type=Path); a.add_argument('--release',type=Path)
    a.add_argument('--wheel',type=Path,required=True); a.add_argument('--report',type=Path,required=True)
    a.add_argument('--package-sha'); args=a.parse_args()
    if args.mode=='stage': stage(args.folder.resolve(),args.edition,args.wheel.resolve(),args.report.resolve())
    else: probe(args.release.resolve(),args.edition,args.wheel.resolve(),args.report.resolve(),args.package_sha)
