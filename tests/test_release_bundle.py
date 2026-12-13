import tempfile
import unittest
from pathlib import Path
from installer.release_bundle import assemble,sha256,GROUPS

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
            with self.assertRaises(FileExistsError):assemble(incoming,out,*args)
            (incoming/GROUPS['portable']/names['portable']).write_bytes(b'changed')
            with self.assertRaises(ValueError):assemble(incoming,root/'bad',*args)
            self.assertFalse((root/'bad').exists())

if __name__=='__main__':unittest.main()
