import os
import sqlite3
import sys
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import deploy
import update_center as u
import update_migration_lab as m
import update_preparation as p
import update_staging as g
import test_update_business_validation as fixtures


class MigrationLabTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.BusinessValidationTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.result=self.f.prepare()
        self.root=self.f.f.root
        self.work=p.area(self.root)/self.result['preparation_id']
        self.original={path:path.read_bytes() for path in
                       (self.f.f.db,self.f.f.active,self.f.f.state,
                        self.work/p.BACKUP,self.work/p.REHEARSAL,self.work/p.RECEIPT)}

    def rehearse(self,**kwargs):
        opts={'confirm':True,'today':self.f.f.today}
        opts.update(kwargs)
        with patch.object(deploy,'py',return_value=Path(sys.executable)), \
             patch.dict(os.environ,{'ERP_HR_KEY_FILE':str(self.f.key)}):
            return m.rehearse(self.root,self.result['preparation_id'],**opts)

    def unchanged(self):
        self.assertEqual({path:path.read_bytes() for path in self.original},self.original)
        self.assertEqual(list(p.area(self.root).glob('rehearse-*')),[])

    def test_real_erp_synthetic_additive_migration(self):
        result=self.rehearse()
        self.assertTrue(result['synthetic_migration_executed'])
        self.assertTrue(result['old_release_checks_only'])
        self.assertTrue(result['hr_recovery_verified'])
        self.assertEqual(result['added_tables'],1)
        self.assertEqual(result['synthetic_target_schema'],113)
        self.assertGreater(result['preserved_tables'],10)
        self.assertGreater(result['preserved_rows'],10)
        self.assertFalse(result['production_migration_verified'])
        self.assertFalse(result['installation_authorized'])
        self.assertFalse(result['installed'])
        self.assertNotIn(self.f.secret,str(result))
        self.unchanged()

    def test_unexpected_record_modification(self):
        original=m.migrate_probe
        def corrupt(path):
            original(path)
            with closing(sqlite3.connect(path)) as c:
                c.execute("UPDATE companies SET name='changed' WHERE id=99")
                c.commit()
        with patch.object(m,'migrate_probe',side_effect=corrupt):
            with self.assertRaises(u.UpdateError):
                self.rehearse()
        self.unchanged()

    def test_unexpected_table(self):
        original=m.migrate_probe
        def corrupt(path):
            original(path)
            with closing(sqlite3.connect(path)) as c:
                c.execute('CREATE TABLE unexpected (id INTEGER)')
                c.commit()
        with patch.object(m,'migrate_probe',side_effect=corrupt):
            with self.assertRaises(u.UpdateError):
                self.rehearse()
        self.unchanged()

    def test_failed_migration_discards_third_copy(self):
        original=m.migrate_probe
        def fail(path):
            original(path)
            raise sqlite3.OperationalError('simulated migration failure')
        with patch.object(m,'migrate_probe',side_effect=fail):
            with self.assertRaises(sqlite3.OperationalError):
                self.rehearse()
        self.unchanged()

    def test_confirmation_and_lock(self):
        with self.assertRaises(u.UpdateError):
            self.rehearse(confirm=False)
        with deploy.locked(self.root):
            with self.assertRaises(RuntimeError):
                self.rehearse()
        self.unchanged()

    def test_limit_rejects_without_migration(self):
        with patch.object(m,'MAX_ROWS',1),patch.object(m,'migrate_probe') as migrate:
            with self.assertRaises(u.UpdateError):
                self.rehearse()
            migrate.assert_not_called()
        self.unchanged()

    def test_wrong_schema_rejected(self):
        with patch.object(p,'recheck_locked',return_value={'installed_schema':112,'target_schema':114}), \
             patch.object(m,'migrate_probe') as migrate:
            with self.assertRaises(u.UpdateError):
                self.rehearse()
            migrate.assert_not_called()
        self.unchanged()


if __name__=='__main__':
    unittest.main()
