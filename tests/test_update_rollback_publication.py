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
import update_store as s
import update_preparation as p
import update_rollback as r
import update_rollback_publication as pub
import test_update_rollback as fixtures


class PublicationTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.RollbackTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.root=self.f.root
        self.checkpoint=self.f.create()
        self.live=deploy.database(self.root)
        self.active=self.root/'active.json'
        self.flag=self.root/pub.LAB_FLAG
        self.flag.write_bytes(pub.LAB_BYTES)
        # Simulate a later installation and a transaction after the update.
        with closing(sqlite3.connect(self.live)) as c:
            c.execute('PRAGMA user_version=113')
            c.execute("UPDATE companies SET name='later transaction' WHERE id=99")
            c.commit()
        current=json.loads(self.active.read_text())
        current.update(version='1.0.0',schema=113)
        self.active.write_text(json.dumps(current))
        self.later=self.live.read_bytes()
        self.later_active=self.active.read_bytes()
        self.trust=(self.root/s.STATE).read_bytes()
        self.pending=self.root/deploy.INSTALL_PENDING
        self.review=pub.review(self.root,self.checkpoint['checkpoint_id'])

    def begin(self,**kwargs):
        opts={'confirm':True}
        opts.update(kwargs)
        with patch.object(deploy,'py',return_value=Path(sys.executable)), \
             patch.dict(os.environ,{'ERP_HR_KEY_FILE':str(self.f.f.key)}):
            return pub.begin(self.root,self.checkpoint['checkpoint_id'],
                             self.review['current_db_sha256'],self.review['current_active_sha256'],**opts)

    def resume(self,ident):
        with patch.object(deploy,'py',return_value=Path(sys.executable)), \
             patch.dict(os.environ,{'ERP_HR_KEY_FILE':str(self.f.f.key)}):
            return pub.resume(self.root,ident,confirm=True)

    def publication_id(self):
        return json.loads(self.pending.read_text())['publication_id']

    def assert_restored(self,result):
        self.assertTrue(result['rollback_executed_in_lab'])
        self.assertFalse(result['commercial_rollback_authorized'])
        self.assertFalse(result['service_started'])
        self.assertFalse(self.pending.exists())
        self.assertEqual(deploy.active(self.root)[1]['version'],'0.11.0-beta.2')
        with closing(p.readonly(self.live)) as c:
            self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],112)
            self.assertNotEqual(c.execute('SELECT name FROM companies WHERE id=99').fetchone()[0],'later transaction')
            for table in r.SESSIONS:
                self.assertEqual(c.execute('SELECT count(*) FROM '+table).fetchone()[0],0)
        folder=r.area(self.root)/result['publication_id']
        self.assertEqual((folder/pub.LATER_DB).read_bytes(),self.later)
        self.assertEqual((folder/pub.LATER_ACTIVE).read_bytes(),self.later_active)
        self.assertEqual((self.root/s.STATE).read_bytes(),self.trust)

    def test_real_file_publication_and_archive(self):
        self.assert_restored(self.begin())

    def test_resume_after_database_replacement(self):
        original=pub.replace_from
        def fail(source,target,expected):
            if target==self.active:
                raise OSError('simulated interruption')
            original(source,target,expected)
        with patch.object(pub,'replace_from',side_effect=fail):
            with self.assertRaises(OSError):
                self.begin()
        self.assertTrue(self.pending.exists())
        with self.assertRaises(RuntimeError):
            deploy.active(self.root)
        self.assertEqual(self.active.read_bytes(),self.later_active)
        self.assert_restored(self.resume(self.publication_id()))

    def test_resume_before_first_replacement(self):
        with patch.object(pub,'replace_from',side_effect=OSError('simulated interruption')):
            with self.assertRaises(OSError):
                self.begin()
        self.assertEqual(self.live.read_bytes(),self.later)
        self.assert_restored(self.resume(self.publication_id()))

    def test_unknown_live_bytes_keep_guard(self):
        with patch.object(pub,'replace_from',side_effect=OSError('simulated interruption')):
            with self.assertRaises(OSError):
                self.begin()
        with closing(sqlite3.connect(self.live)) as c:
            c.execute("UPDATE companies SET name='unknown' WHERE id=99")
            c.commit()
        unknown=self.live.read_bytes()
        with self.assertRaises(u.UpdateError):
            self.resume(self.publication_id())
        self.assertTrue(self.pending.exists())
        self.assertEqual(self.live.read_bytes(),unknown)

    def test_archive_corruption_keeps_guard(self):
        with patch.object(pub,'replace_from',side_effect=OSError('simulated interruption')):
            with self.assertRaises(OSError):
                self.begin()
        ident=self.publication_id()
        (r.area(self.root)/ident/pub.LATER_DB).write_bytes(b'changed')
        with self.assertRaises(u.UpdateError):
            self.resume(ident)
        self.assertTrue(self.pending.exists())
        self.assertEqual(self.live.read_bytes(),self.later)

    def test_stale_review_and_confirmation(self):
        with self.assertRaises(u.UpdateError):
            self.begin(confirm=False)
        with closing(sqlite3.connect(self.live)) as c:
            c.execute("UPDATE companies SET name='newer' WHERE id=99")
            c.commit()
        with self.assertRaises(u.UpdateError):
            self.begin()
        self.assertFalse(self.pending.exists())
        self.assertEqual(list(r.area(self.root).glob('publish-*')),[])

    def test_lab_flag_and_unrelated_pending(self):
        self.flag.unlink()
        with self.assertRaises(FileNotFoundError):
            self.begin()
        self.flag.write_bytes(pub.LAB_BYTES)
        self.pending.write_text('{}')
        with self.assertRaises(u.UpdateError):
            self.begin()
        self.assertEqual(self.pending.read_text(),'{}')
        self.assertEqual(self.live.read_bytes(),self.later)


if __name__=='__main__':
    unittest.main()
