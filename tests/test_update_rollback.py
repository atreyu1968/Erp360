import json
import os
import sqlite3
import sys
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import deploy
import update_center as u
import update_rollback as r
import update_preparation as p
import update_business_validation as v
import test_update_business_validation as fixtures


class RollbackTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.BusinessValidationTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.root=self.f.f.root
        self.preparation=self.f.prepare()
        self.area=self.root/'backups'/r.AREA
        self.original={path:path.read_bytes() for path in
                       (self.f.f.db,self.f.f.active,self.f.f.state)}

    def create(self,**kwargs):
        opts={'confirm':True,'today':self.f.f.today}
        opts.update(kwargs)
        with patch.object(deploy,'py',return_value=Path(sys.executable)), \
             patch.dict(os.environ,{'ERP_HR_KEY_FILE':str(self.f.key)}):
            return r.create(self.root,self.preparation['preparation_id'],**opts)

    def rehearse(self,result,**kwargs):
        opts={'confirm':True}
        opts.update(kwargs)
        with patch.object(deploy,'py',return_value=Path(sys.executable)), \
             patch.dict(os.environ,{'ERP_HR_KEY_FILE':str(self.f.key)}):
            return r.rehearse(self.root,result['checkpoint_id'],**opts)

    def work(self,result):
        return self.area/result['checkpoint_id']

    def unchanged(self):
        self.assertEqual({path:path.read_bytes() for path in self.original},self.original)
        self.assertEqual(list(self.area.glob('rollback-test-*')),[])

    def test_real_checkpoint_and_recovery(self):
        result=self.create()
        work=self.work(result)
        saved={path:path.read_bytes() for path in work.iterdir()}
        self.assertTrue(result['checkpoint_verified'])
        self.assertFalse(result['rollback_executed'])
        source=p.area(self.root)/self.preparation['preparation_id']/p.BACKUP
        self.assertEqual(source.read_bytes(),(work/r.BACKUP).read_bytes())
        self.assertFalse(os.path.samefile(source,work/r.BACKUP))
        with closing(p.readonly(work/r.BACKUP)) as c:
            expected=sum(c.execute('SELECT count(*) FROM '+x).fetchone()[0] for x in r.SESSIONS)
        self.assertGreater(expected,0)
        restored=self.rehearse(result)
        self.assertTrue(restored['rollback_rehearsed'])
        self.assertEqual(restored['sessions_invalidated_in_test'],expected)
        self.assertTrue(restored['hr_recovery_verified'])
        self.assertFalse(restored['trust_state_restored'])
        self.assertFalse(restored['installation_authorized'])
        self.assertEqual({path:path.read_bytes() for path in saved},saved)
        self.unchanged()

    def test_rehearsal_after_incomplete_update(self):
        result=self.create()
        # Simulate lost current metadata, unavailable active DB and interrupted installation.
        self.f.f.active.unlink()
        self.f.f.db.unlink()
        (self.root/deploy.INSTALL_PENDING).write_text('{}')
        state=self.f.f.state.read_bytes()
        restored=self.rehearse(result)
        self.assertTrue(restored['rollback_rehearsed'])
        self.assertFalse(self.f.f.active.exists())
        self.assertFalse(self.f.f.db.exists())
        self.assertTrue((self.root/deploy.INSTALL_PENDING).exists())
        self.assertEqual(self.f.f.state.read_bytes(),state)

    def test_wrong_hr_key_rejected(self):
        result=self.create()
        with patch.object(deploy,'py',return_value=Path(sys.executable)), \
             patch.dict(os.environ,{'ERP_HR_KEY_FILE':str(self.f.wrong)}):
            with self.assertRaises(u.UpdateError):
                r.rehearse(self.root,result['checkpoint_id'],confirm=True)
        self.unchanged()

    def test_tampered_backup_or_metadata(self):
        result=self.create()
        work=self.work(result)
        saved=(work/r.BACKUP).read_bytes()
        (work/r.BACKUP).write_bytes(b'changed')
        with self.assertRaises(u.UpdateError):
            self.rehearse(result)
        (work/r.BACKUP).write_bytes(saved)
        raw=json.loads((work/r.ACTIVE).read_text())
        raw['release']='../other'
        (work/r.ACTIVE).write_text(json.dumps(raw))
        with self.assertRaises(u.UpdateError):
            self.rehearse(result)
        self.unchanged()

    def test_unexpected_changes_in_recovery_rejected(self):
        result=self.create()
        original=r.invalidate_sessions
        def corrupt(path):
            original(path)
            with closing(sqlite3.connect(path)) as c:
                c.execute("UPDATE companies SET name='changed' WHERE id=99")
                c.commit()
        with patch.object(r,'invalidate_sessions',side_effect=corrupt):
            with self.assertRaises(u.UpdateError):
                self.rehearse(result)
        self.unchanged()

    def test_copy_failure_preserves_previous_checkpoint(self):
        first=self.create()
        original=(self.work(first)/r.BACKUP).read_bytes()
        with patch.object(r.g,'copy_package',side_effect=OSError('simulated disk failure')):
            with self.assertRaises(OSError):
                self.create()
        self.assertEqual(list(self.area.iterdir()),[self.work(first)])
        self.assertEqual((self.work(first)/r.BACKUP).read_bytes(),original)
        self.unchanged()

    def test_missing_old_release_rejected(self):
        result=self.create()
        self.f.release.rename(self.f.release.with_name('removed'))
        with self.assertRaises(FileNotFoundError):
            self.rehearse(result)
        self.unchanged()

    def test_confirmation_and_lock(self):
        with self.assertRaises(u.UpdateError):
            self.create(confirm=False)
        result=self.create()
        with self.assertRaises(u.UpdateError):
            self.rehearse(result,confirm=False)
        with deploy.locked(self.root):
            with self.assertRaises(RuntimeError):
                self.rehearse(result)
        self.unchanged()


if __name__=='__main__':
    unittest.main()
