import datetime as dt
import json
import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import deploy
import update_center as u
import update_preparation as p
import update_staging as g
import test_update_store as fixtures


class PreparationTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.UpdateStoreTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.f.init()
        self.stage=self.stage_package()
        self.parent=self.f.root/'backups'/p.AREA

    def stage_package(self):
        return g.stage(self.f.root,self.f.manifest,self.f.folder,'offline',
                       confirm=True,today=self.f.today)

    def prepare(self,**kwargs):
        opts={'confirm':True,'today':self.f.today}
        opts.update(kwargs)
        return p.prepare(self.f.root,self.stage['stage_id'],**opts)

    def recheck(self,result,**kwargs):
        opts={'today':self.f.today}
        opts.update(kwargs)
        return p.recheck(self.f.root,result['preparation_id'],**opts)

    def work(self,result):
        return self.parent/result['preparation_id']

    def test_real_backup_and_rehearsal(self):
        state=self.f.state.read_bytes()
        active=self.f.active.read_bytes()
        result=self.prepare()
        work=self.work(result)
        self.assertTrue(result['sqlite_integrity_verified'])
        self.assertTrue(result['rehearsal_baseline_verified'])
        for flag in ('business_integrity_verified','hr_recovery_verified','migration_executed',
                     'authenticode_verified','installation_authorized','installed'):
            self.assertFalse(result[flag])
        self.assertEqual(result['installed_schema'],112)
        self.assertEqual(result['target_schema'],113)
        self.assertEqual((work/p.BACKUP).read_bytes(),(work/p.REHEARSAL).read_bytes())
        self.assertFalse(os.path.samefile(work/p.BACKUP,work/p.REHEARSAL))
        for name in (p.BACKUP,p.REHEARSAL):
            with closing(p.readonly(work/name)) as c:
                self.assertEqual(c.execute('SELECT value FROM fixture').fetchone()[0],'preserve')
        self.assertTrue(self.recheck(result)['rechecked'])
        self.assertEqual(self.f.db.read_bytes(),self.f.original)
        self.assertEqual(self.f.active.read_bytes(),active)
        self.assertEqual(self.f.state.read_bytes(),state)

    def test_clean_wal_database_remains_unchanged(self):
        with closing(sqlite3.connect(self.f.db)) as c:
            self.assertEqual(c.execute('PRAGMA journal_mode=WAL').fetchone()[0],'wal')
            c.execute("INSERT INTO fixture VALUES ('second')")
            c.commit()
        original=self.f.db.read_bytes()
        result=self.prepare()
        self.recheck(result)
        self.assertEqual(self.f.db.read_bytes(),original)
        p.no_sidecars(self.f.db)
        with closing(p.readonly(self.work(result)/p.REHEARSAL)) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM fixture').fetchone()[0],2)

    def test_confirmation_and_lock(self):
        with self.assertRaises(u.UpdateError):
            self.prepare(confirm=False)
        with deploy.locked(self.f.root):
            with self.assertRaises(RuntimeError):
                self.prepare()
        self.assertFalse(self.parent.exists())

    def test_snapshot_failure_leaves_previous_attempt_intact(self):
        first=self.prepare()
        before=(self.work(first)/p.BACKUP).read_bytes()
        def fail(source,target,schema):
            target.write_bytes(b'partial')
            raise OSError('simulated disk failure')
        with patch.object(p,'snapshot',side_effect=fail):
            with self.assertRaises(OSError):
                self.prepare()
        self.assertEqual(list(self.parent.iterdir()),[self.work(first)])
        self.assertEqual((self.work(first)/p.BACKUP).read_bytes(),before)
        self.assertEqual(self.f.db.read_bytes(),self.f.original)

    def test_rehearsal_failure_cleanup(self):
        with patch.object(g,'copy_package',side_effect=OSError('simulated copy failure')):
            with self.assertRaises(OSError):
                self.prepare()
        self.assertEqual(list(self.parent.iterdir()),[])
        self.assertEqual(self.f.db.read_bytes(),self.f.original)

    def test_real_foreign_key_failure(self):
        with closing(sqlite3.connect(self.f.db)) as c:
            c.execute('CREATE TABLE parent (id INTEGER PRIMARY KEY)')
            c.execute('CREATE TABLE child (parent_id INTEGER REFERENCES parent(id))')
            c.execute('INSERT INTO child VALUES (99)')
            c.commit()
        original=self.f.db.read_bytes()
        with self.assertRaises(u.UpdateError):
            self.prepare()
        self.assertEqual(list(self.parent.iterdir()),[])
        self.assertEqual(self.f.db.read_bytes(),original)

    def test_live_change_invalidates_preparation(self):
        result=self.prepare()
        with closing(sqlite3.connect(self.f.db)) as c:
            c.execute("INSERT INTO fixture VALUES ('new transaction')")
            c.commit()
        with self.assertRaises(u.UpdateError):
            self.recheck(result)
        self.assertEqual((self.work(result)/p.BACKUP).read_bytes(),
                         (self.work(result)/p.REHEARSAL).read_bytes())

    def test_rehearsal_mutation_preserves_backup(self):
        result=self.prepare()
        work=self.work(result)
        original=(work/p.BACKUP).read_bytes()
        with closing(sqlite3.connect(work/p.REHEARSAL)) as c:
            c.execute("UPDATE fixture SET value='test migration'")
            c.commit()
        with self.assertRaises(u.UpdateError):
            self.recheck(result)
        self.assertEqual((work/p.BACKUP).read_bytes(),original)
        self.assertEqual(self.f.db.read_bytes(),self.f.original)

    def test_tampered_backup_or_receipt(self):
        result=self.prepare()
        work=self.work(result)
        original=(work/p.BACKUP).read_bytes()
        (work/p.BACKUP).write_bytes(b'corrupt')
        with self.assertRaises(u.UpdateError):
            self.recheck(result)
        (work/p.BACKUP).write_bytes(original)
        receipt=json.loads((work/p.RECEIPT).read_text())
        receipt['binding']['target_schema']=999
        (work/p.RECEIPT).write_text(json.dumps(receipt))
        with self.assertRaises(u.UpdateError):
            self.recheck(result)

    def test_hardlink_rehearsal_rejected(self):
        result=self.prepare()
        work=self.work(result)
        (work/p.REHEARSAL).unlink()
        try:
            os.link(work/p.BACKUP,work/p.REHEARSAL)
        except OSError:
            self.skipTest('Host cannot create hardlinks')
        with self.assertRaises(u.UpdateError):
            self.recheck(result)

    def test_newer_stage_or_expiry_invalidates_preparation(self):
        result=self.prepare()
        with self.assertRaises(u.UpdateError):
            self.recheck(result,today=dt.date(2027,1,1))
        self.f.make_manifest(sequence=8,version='1.1.0')
        self.stage_package()
        with self.assertRaises(u.UpdateError):
            self.recheck(result)

    def test_incomplete_receipt_and_bad_identifier(self):
        result=self.prepare()
        (self.work(result)/p.RECEIPT).unlink()
        with self.assertRaises(u.UpdateError):
            self.recheck(result)
        with self.assertRaises(u.UpdateError):
            p.recheck(self.f.root,'../data',today=self.f.today)

    def test_redirected_backup_folder(self):
        other=self.f.root/'other'
        other.mkdir()
        try:
            (self.f.root/'backups').symlink_to(other,target_is_directory=True)
        except OSError:
            self.skipTest('Host cannot create directory symlinks')
        with self.assertRaises(u.UpdateError):
            self.prepare()
        self.assertEqual(list(other.iterdir()),[])


if __name__=='__main__':
    unittest.main()
