import tempfile
import unittest
from pathlib import Path
from installer.release_bundle import assemble,sha256,GROUPS,verify_candidate

class CandidateBundleTest(unittest.TestCase):
    def test_exact_packages_and_reject_corruption(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);incoming=root/'incoming';version='0.11.0-beta.2'
            names={'online':f'ERP360-Local-Setup-{version}.exe','offline':f'ERP360-Local-Setup-{version}-Offline.exe','portable':f'ERP360-Local-Portable-{version}-x64.zip'}
            for edition,group in GROUPS.items():
                folder=incoming/group;folder.mkdir(parents=True)
                name=names[edition];package=folder/name;package.write_bytes(('fixture-'+edition).encode())
                (folder/(name+'.sha256')).write_text(sha256(package)+'  '+name+'\n',encoding='ascii')
            args=(version,112,'a'*40,'123','1')
            out=root/'candidate'
            m=assemble(incoming,out,*args)
            self.assertEqual(len(m['packages']),3)
            self.assertEqual(m['source_commit'],'a'*40)
            self.assertFalse(m['commercial_ready'])
            self.assertTrue((out/'MANIFEST.json').is_file())
            self.assertEqual(verify_candidate(out,'a'*40),m)
            with self.assertRaises(ValueError):verify_candidate(out,'b'*40)
            manifest=out/'MANIFEST.json'
            original=manifest.read_text(encoding='utf-8')
            for invalid in (
                original.replace('"product":', '"product": "fake", "product":',1),
                original.replace(names['online'],'../'+names['online']),
                original.replace('"commercial_ready": false','"commercial_ready": true'),
            ):
                manifest.write_text(invalid,encoding='utf-8')
                with self.assertRaises(ValueError):verify_candidate(out,'a'*40)
            manifest.write_text(original,encoding='utf-8')
            sums=out/'SHA256SUMS.txt'
            original_sums=sums.read_text(encoding='ascii')
            sums.write_text(original_sums+'unexpected\n',encoding='ascii')
            with self.assertRaises(ValueError):verify_candidate(out,'a'*40)
            sums.write_text(original_sums,encoding='ascii')
            extra=out/'extra.exe';extra.write_bytes(b'unknown')
            with self.assertRaises(ValueError):verify_candidate(out,'a'*40)
            extra.unlink()
            p=out/names['portable'];original_package=p.read_bytes()
            p.write_bytes(b'x'*len(original_package))
            with self.assertRaises(ValueError):verify_candidate(out,'a'*40)
            p.write_bytes(original_package)
            self.assertEqual(verify_candidate(out,'a'*40),m)
            with self.assertRaises(FileExistsError):assemble(incoming,out,*args)
            (incoming/GROUPS['portable']/names['portable']).write_bytes(b'changed')
            with self.assertRaises(ValueError):assemble(incoming,root/'bad',*args)
            self.assertFalse((root/'bad').exists())

if __name__=='__main__':unittest.main()
