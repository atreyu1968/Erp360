"""Negative tests for the dependency verifier; synthetic ZIPs, never installed."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import dependency_lock as lock

class DependencyLockTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.wheels=self.root/'wheels'
        self.wheels.mkdir()
        self.expected={}
        for i in range(29):
            n=f'fixture-{i:02d}'
            p=self.wheel(n,'1.0')
            self.expected[n]=('1.0',lock.digest(p))
        self.path=self.root/'requirements.lock'
        self.write_lock()
    def wheel(self,name,version,filename=None):
        p=self.wheels/(filename or (name.replace('-','_')+'-'+version+'-py3-none-any.whl'))
        with zipfile.ZipFile(p,'w') as z:
            z.writestr(name.replace('-','_')+'-'+version+'.dist-info/METADATA',
                       f'Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n')
        return p
    def write_lock(self):
        self.path.write_text(''.join(f'{n}=={v} --hash=sha256:{h}\n' for n,(v,h) in self.expected.items()),encoding='utf-8')
    def test_exact_wheelhouse(self):
        self.assertEqual(lock.load(self.path),self.expected)
        self.assertEqual(set(lock.check_wheels(self.wheels,self.expected)),set(self.expected))
    def test_modified_bytes(self):
        p=next(self.wheels.iterdir())
        p.write_bytes(p.read_bytes()+b'synthetic change')
        with self.assertRaisesRegex(ValueError,'Wheel mismatch'):lock.check_wheels(self.wheels,self.expected)
    def test_missing_wheel(self):
        next(self.wheels.iterdir()).unlink()
        with self.assertRaisesRegex(ValueError,'Incomplete wheelhouse'):lock.check_wheels(self.wheels,self.expected)
    def test_unexpected_entry(self):
        (self.wheels/'unexpected.txt').write_text('fixture')
        with self.assertRaisesRegex(ValueError,'Unexpected wheelhouse entry'):lock.check_wheels(self.wheels,self.expected)
    def test_unexpected_wheel_identity(self):
        self.wheel('unknown','1.0')
        with self.assertRaisesRegex(ValueError,'Wheel mismatch'):lock.check_wheels(self.wheels,self.expected)
    def test_duplicate_wheel_identity(self):
        p=next(self.wheels.iterdir())
        (self.wheels/'duplicate.whl').write_bytes(p.read_bytes())
        with self.assertRaisesRegex(ValueError,'Wheel mismatch'):lock.check_wheels(self.wheels,self.expected)
    def test_wrong_version_even_with_matching_hash(self):
        old=next(p for p in self.wheels.iterdir() if p.name.startswith('fixture_00-'))
        old.unlink()
        p=self.wheel('fixture-00','2.0')
        self.expected['fixture-00']=('1.0',lock.digest(p))
        with self.assertRaisesRegex(ValueError,'Wheel mismatch'):lock.check_wheels(self.wheels,self.expected)
    def test_invalid_lock_line(self):
        with self.path.open('a',encoding='utf-8') as f:f.write('not-pinned\n')
        with self.assertRaisesRegex(ValueError,'Invalid lock line'):lock.load(self.path)
    def test_duplicate_normalized_lock_name(self):
        with self.path.open('a',encoding='utf-8') as f:f.write('fixture_00==1.0 --hash=sha256:'+'0'*64+'\n')
        with self.assertRaisesRegex(ValueError,'Duplicate lock name'):lock.load(self.path)
    def test_truncated_lock(self):
        self.path.write_text(self.path.read_text().split('\n',1)[1],encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'Unexpected lock size'):lock.load(self.path)
    def test_invalid_zip(self):
        next(self.wheels.iterdir()).write_bytes(b'not a zip')
        with self.assertRaises(zipfile.BadZipFile):lock.check_wheels(self.wheels,self.expected)

if __name__=='__main__':unittest.main()
