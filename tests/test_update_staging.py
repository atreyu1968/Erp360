import datetime as dt
import json
import unittest
from unittest.mock import patch

import deploy
import update_center as u
import update_store as s
import update_staging as g
import test_update_store as fixtures


class StagingTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.UpdateStoreTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.f.init()
        self.parent=self.f.root/g.STAGING

    def stage(self,**kwargs):
        opts={'confirm':True,'today':self.f.today}
        opts.update(kwargs)
        return g.stage(self.f.root,self.f.manifest,self.f.folder,'offline',**opts)

    def recheck(self,stage_id,**kwargs):
        opts={'today':self.f.today}
        opts.update(kwargs)
        return g.recheck(self.f.root,stage_id,**opts)

    def test_prepare_and_recheck(self):
        result=self.stage()
        ident=result['stage_id']
        work=self.parent/ident
        self.assertEqual((work/result['filename']).read_bytes(),self.f.data)
        self.assertEqual((work/g.MANIFEST).read_bytes(),self.f.manifest.read_bytes())
        self.assertFalse(result['installed'])
        self.assertFalse(result['installation_authorized'])
        self.assertFalse(result['authenticode_verified'])
        self.assertEqual(s.load(self.f.root)[0]['sequence'],7)
        state=self.f.state.read_bytes()
        (self.f.folder/result['filename']).unlink()
        self.assertTrue(self.recheck(ident)['rechecked'])
        self.assertEqual(self.f.state.read_bytes(),state)
        self.assertEqual(self.f.db.read_bytes(),self.f.original)

    def test_confirmation_required(self):
        old=self.f.state.read_bytes()
        with self.assertRaises(u.UpdateError):
            self.stage(confirm=False)
        self.assertFalse(self.parent.exists())
        self.assertEqual(self.f.state.read_bytes(),old)

    def test_corrupt_source_no_observation(self):
        old=self.f.state.read_bytes()
        (self.f.folder/u.expected_names('1.0.0')['offline']).write_bytes(b'x'*len(self.f.data))
        with self.assertRaises(u.UpdateError):
            self.stage()
        self.assertEqual(list(self.parent.iterdir()),[])
        self.assertEqual(self.f.state.read_bytes(),old)

    def test_corrupt_copy_rejected(self):
        old=self.f.state.read_bytes()
        original=g.copy_package
        def corrupt(source,target,item):
            original(source,target,item)
            target.write_bytes(b'x'*len(self.f.data))
        with patch.object(g,'copy_package',side_effect=corrupt):
            with self.assertRaises(u.UpdateError):
                self.stage()
        self.assertEqual(list(self.parent.iterdir()),[])
        self.assertEqual(self.f.state.read_bytes(),old)

    def test_partial_copy_and_state_failure(self):
        old=self.f.state.read_bytes()
        def partial(source,target,item):
            target.write_bytes(b'partial')
            raise OSError('simulated disk failure')
        with patch.object(g,'copy_package',side_effect=partial):
            with self.assertRaises(OSError):
                self.stage()
        with patch.object(s,'save',side_effect=OSError('simulated state failure')):
            with self.assertRaises(OSError):
                self.stage()
        self.assertEqual(list(self.parent.iterdir()),[])
        self.assertEqual(self.f.state.read_bytes(),old)
        self.assertEqual(self.f.db.read_bytes(),self.f.original)

    def test_existing_preparation_preserved(self):
        first=self.stage()
        original=(self.parent/first['stage_id']/first['filename']).read_bytes()
        second=self.stage()
        self.assertNotEqual(first['stage_id'],second['stage_id'])
        self.assertEqual((self.parent/first['stage_id']/first['filename']).read_bytes(),original)
        self.recheck(first['stage_id'])
        self.recheck(second['stage_id'])

    def test_modified_staged_package(self):
        result=self.stage()
        (self.parent/result['stage_id']/result['filename']).write_bytes(b'x'*len(self.f.data))
        with self.assertRaises(u.UpdateError):
            self.recheck(result['stage_id'])

    def test_receipt_or_unexpected_file(self):
        result=self.stage()
        work=self.parent/result['stage_id']
        (work/'extra.txt').write_text('unexpected')
        with self.assertRaises(u.UpdateError):
            self.recheck(result['stage_id'])
        (work/'extra.txt').unlink()
        receipt=json.loads((work/g.READY).read_text())
        receipt['sequence']=True
        (work/g.READY).write_text(json.dumps(receipt))
        with self.assertRaises(u.UpdateError):
            self.recheck(result['stage_id'])

    def test_incomplete_and_invalid_stage_id(self):
        result=self.stage()
        (self.parent/result['stage_id']/g.READY).unlink()
        with self.assertRaises(FileNotFoundError):
            self.recheck(result['stage_id'])
        for value in ('../data','stage-../x','stage-1234567',''):
            with self.subTest(value=value),self.assertRaises(u.UpdateError):
                self.recheck(value)

    def test_newer_observation_invalidates_old_stage(self):
        first=self.stage()
        self.f.make_manifest(sequence=8,version='1.1.0')
        second=self.stage()
        with self.assertRaises(u.UpdateError):
            self.recheck(first['stage_id'])
        self.assertTrue(self.recheck(second['stage_id'])['rechecked'])

    def test_expiry_and_busy_installation(self):
        result=self.stage()
        with self.assertRaises(u.UpdateError):
            self.recheck(result['stage_id'],today=dt.date(2027,1,1))
        with deploy.locked(self.f.root):
            with self.assertRaises(RuntimeError):
                self.recheck(result['stage_id'])

    def test_linked_staging_directory(self):
        other=self.f.root/'other'
        other.mkdir()
        try:
            self.parent.symlink_to(other,target_is_directory=True)
        except OSError:
            self.skipTest('Host cannot create directory symlinks')
        with self.assertRaises(u.UpdateError):
            self.stage()
        self.assertEqual(list(other.iterdir()),[])

    def test_linked_package_source(self):
        source=self.f.folder/u.expected_names('1.0.0')['offline']
        other=self.f.folder/'other.bin'
        source.rename(other)
        try:
            source.symlink_to(other)
        except OSError:
            self.skipTest('Host cannot create symlinks')
        with self.assertRaises(u.UpdateError):
            self.stage()
        self.assertFalse(self.parent.exists())

    def test_staged_origin_not_reused(self):
        first=self.stage()
        work=self.parent/first['stage_id']
        with self.assertRaises(u.UpdateError):
            g.stage(self.f.root,work/g.MANIFEST,work,'offline',confirm=True,today=self.f.today)
        self.recheck(first['stage_id'])


if __name__=='__main__':
    unittest.main()
