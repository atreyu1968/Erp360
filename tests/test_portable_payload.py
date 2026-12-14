"""Negative tests of the portable pre-execution inspection (no Windows runtime needed)."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from portable_smoke import check_clean_payload


class PortablePayloadTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'ERP360 Portable'
        self.release=self.root/'releases'/'portable'
        self.runtime=self.release/'.runtime'
        self.runtime.mkdir(parents=True)
        (self.runtime/'python.exe').write_bytes(b'fixture only, never executed')
        (self.release/'static').mkdir()
        (self.release/'static'/'app.js').write_text('// fixture',encoding='utf-8')
        self.active={'release':'portable','version':'0.11.0-beta.2','schema':112}
        self.portable={'mode':'portable','version':'0.11.0-beta.2'}
        self.write_metadata()

    def write_metadata(self):
        (self.root/'active.json').write_text(json.dumps(self.active),encoding='utf-8')
        (self.root/'portable.json').write_text(json.dumps(self.portable),encoding='utf-8')

    def test_clean_application_no_execution_or_writes(self):
        # A third-party runtime module may share the experimental name prefix.
        (self.runtime/'update_vendor.py').write_text('# runtime fixture',encoding='utf-8')
        before={p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        with patch('subprocess.Popen',side_effect=AssertionError('unexpected execution')):
            check_clean_payload(self.root)
        self.assertEqual(before,{p:p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_forbidden_files_at_any_application_depth(self):
        for name in ('UPDATE_UI.PY','update-trust.json','rollback-lab.json',
                     'update-ui-lab.json','installation.pending.json','ERP.SQLITE3',
                     'erp.sqlite3-wal','erp.sqlite3-shm'):
            with self.subTest(name=name):
                path=self.release/'static'/name
                path.write_bytes(b'fixture')
                try:
                    with self.assertRaises(ValueError):
                        check_clean_payload(self.root)
                finally:
                    path.unlink()

    def test_forbidden_directories(self):
        for name in ('Data','BACKUPS','logs','.git','licensing_issuer','update-rollback'):
            with self.subTest(name=name):
                path=self.release/name
                path.mkdir()
                try:
                    with self.assertRaises(ValueError):
                        check_clean_payload(self.root)
                finally:
                    path.rmdir()

    def test_mismatched_metadata(self):
        for field,value in (('release','wrong'),('schema',True),('schema',0),
                            ('version','other'),('version','')):
            with self.subTest(field=field,value=value):
                original=self.active[field]
                self.active[field]=value
                self.write_metadata()
                try:
                    with self.assertRaises(ValueError):
                        check_clean_payload(self.root)
                finally:
                    self.active[field]=original
                    self.write_metadata()
        self.portable['mode']='server'
        self.write_metadata()
        with self.assertRaises(ValueError):
            check_clean_payload(self.root)

    def test_missing_runtime_executable(self):
        (self.runtime/'python.exe').unlink()
        with self.assertRaises(ValueError):
            check_clean_payload(self.root)

    def test_linked_application_file_or_directory(self):
        target=self.root.parent/'outside'
        target.mkdir()
        (target/'outside.py').write_bytes(b'fixture')
        for path,destination,is_dir in (
                (self.release/'alias.py',target/'outside.py',False),
                (self.release/'aliasdir',target,True)):
            with self.subTest(path=path):
                try:
                    path.symlink_to(destination,target_is_directory=is_dir)
                except (OSError,NotImplementedError):
                    self.skipTest('Host does not support creating symlinks')
                try:
                    with self.assertRaises(ValueError):
                        check_clean_payload(self.root)
                finally:
                    path.unlink()


if __name__=='__main__':
    unittest.main()
