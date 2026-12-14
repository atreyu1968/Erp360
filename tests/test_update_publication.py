"""Interrupted publication must preserve data and block activation until reinstall."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import deploy

FILES=('deploy.py','admin.py','ADMINISTRAR_WINDOWS.bat','server_task.py',
       'SERVIDOR_WINDOWS.bat','windows_task.py','windows_service.py',
       'ERP360Service.cs','license_verify.py','license_store.py')

class UpdatePublicationTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name)
        self.root=base/'installed'
        self.root.mkdir()
        self.source=base/'distribution'
        self.source.mkdir()
        self.old=self.root/'releases'/'old'
        self.new=self.root/'releases'/'new'
        for release in (self.old,self.new):
            interpreter=deploy.py(release)
            interpreter.parent.mkdir(parents=True)
            interpreter.touch()
        self.old_manifest={'release':'old','version':'old','schema':112}
        (self.root/'active.json').write_text(json.dumps(self.old_manifest),encoding='utf-8')
        for filename in FILES:
            (self.root/filename).write_text('old '+filename,encoding='utf-8')
            (self.source/filename).write_text('new '+filename,encoding='utf-8')
        self.db=deploy.database(self.root)
        self.db.parent.mkdir()
        self.db.write_bytes(b'unchanged fixture')
        self.marker=self.root/deploy.INSTALL_PENDING

    def publish(self):
        deploy.publish_installation(self.root,self.source,self.new,'test')

    def test_interruption_during_management_publication_and_retry(self):
        original=deploy.atomic_install_file
        def fail(target,writer):
            if target.name=='server_task.py':
                raise OSError('synthetic interruption')
            original(target,writer)
        with patch.object(deploy,'atomic_install_file',side_effect=fail):
            with self.assertRaises(OSError):self.publish()
        self.assertTrue(self.marker.is_file())
        self.assertEqual(json.loads((self.root/'active.json').read_text()),self.old_manifest)
        self.assertEqual((self.root/'deploy.py').read_text(),'new deploy.py')
        self.assertEqual((self.root/'server_task.py').read_text(),'old server_task.py')
        with self.assertRaises(RuntimeError):deploy.active(self.root)
        self.assertEqual(self.db.read_bytes(),b'unchanged fixture')
        self.publish()
        self.assertFalse(self.marker.exists())
        self.assertEqual(deploy.active(self.root)[0],self.new)
        self.assertEqual(self.db.read_bytes(),b'unchanged fixture')
        for filename in FILES:
            self.assertEqual((self.root/filename).read_text(),'new '+filename)

    def test_failure_after_active_manifest_keeps_release_and_guard(self):
        original=Path.unlink
        def fail(path,*args,**kwargs):
            if path==self.marker:raise OSError('synthetic failure')
            return original(path,*args,**kwargs)
        with patch.object(Path,'unlink',fail):
            with self.assertRaises(OSError):self.publish()
        self.assertTrue(self.marker.exists())
        self.assertEqual(json.loads((self.root/'active.json').read_text())['release'],'new')
        self.assertTrue(self.new.is_dir())
        with self.assertRaises(RuntimeError):deploy.active(self.root)
        self.publish()
        self.assertEqual(deploy.active(self.root)[0],self.new)

    def test_failed_file_writer_preserves_previous_target(self):
        target=self.root/'admin.py'
        def fail(staged):
            staged.write_text('partial',encoding='utf-8')
            raise OSError('synthetic write failure')
        with self.assertRaises(OSError):deploy.atomic_install_file(target,fail)
        self.assertEqual(target.read_text(),'old admin.py')
        self.assertEqual(list(self.root.glob('.erp360-install-*.pending')),[])

if __name__=='__main__':unittest.main()
