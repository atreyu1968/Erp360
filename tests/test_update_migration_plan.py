import base64
import json
import os
import sqlite3
import sys
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import deploy
import update_center as u
import update_preparation as p
import update_migration_plan as m
import test_update_migration_lab as fixtures


class SignedPlanTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.MigrationLabTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.root=self.f.root
        self.result=self.f.result
        self.key=self.f.f.f.key
        self.document=self.f.f.f.folder/'migration-plan.json'
        self.payload={'format':1,'product':'ERP360 Local','channel':'stable',
            'sequence':self.result['sequence'],'manifest_sha256':self.result['manifest_sha256'],
            'package_sha256':self.result['package_sha256'],
            'source_version':self.result['installed_version'],'target_version':self.result['target_version'],
            'source_schema':self.result['installed_schema'],'target_schema':self.result['target_schema'],
            'operations':[{'op':'create_table','table':'lab_extension','columns':[{'name':'note','type':'TEXT'}]},
                          {'op':'add_nullable_columns','table':'companies','columns':[{'name':'lab_note','type':'TEXT'},{'name':'lab_score','type':'INTEGER'}]}]}
        self.write()

    def write(self,key=None,**changes):
        payload={**self.payload,**changes}
        signer=key or self.key
        envelope={'payload':payload,'signature':base64.b64encode(signer.sign(m.canonical(payload))).decode('ascii')}
        self.document.write_text(json.dumps(envelope),encoding='utf-8')
        return envelope

    def rehearse(self,**kwargs):
        opts={'confirm':True,'today':self.f.f.f.today}
        opts.update(kwargs)
        with patch.object(deploy,'py',return_value=Path(sys.executable)), \
             patch.dict(os.environ,{'ERP_HR_KEY_FILE':str(self.f.f.key)}):
            return m.rehearse(self.root,self.result['preparation_id'],self.document,**opts)

    def unchanged(self):
        self.f.unchanged()
        self.assertEqual(list(p.area(self.root).glob('signed-rehearse-*')),[])

    def test_signed_additive_rehearsal_real_erp(self):
        result=self.rehearse()
        self.assertTrue(result['signed_plan_verified'])
        self.assertTrue(result['declarative_rehearsal_executed'])
        self.assertEqual(result['added_tables'],1)
        self.assertEqual(result['extended_tables'],1)
        self.assertTrue(result['hr_recovery_verified'])
        self.assertFalse(result['production_migration_verified'])
        self.assertFalse(result['installation_authorized'])
        self.unchanged()

    def test_wrong_signer_and_modified_payload(self):
        self.write(key=Ed25519PrivateKey.generate())
        with self.assertRaises(u.UpdateError):
            self.rehearse()
        envelope=self.write()
        envelope['payload']['operations'][0]['table']='different'
        self.document.write_text(json.dumps(envelope))
        with self.assertRaises(u.UpdateError):
            self.rehearse()
        self.unchanged()

    def test_wrong_binding(self):
        for changes in ({'sequence':self.result['sequence']+1},{'package_sha256':'0'*64},
                        {'source_version':'0.0.1'},{'target_schema':999},
                        {'manifest_sha256':'a'*64}):
            with self.subTest(changes=changes):
                self.write(**changes)
                with self.assertRaises(u.UpdateError):
                    self.rehearse()
        self.unchanged()

    def test_reject_unsafe_operations(self):
        for op in ({'op':'drop_table','table':'companies','columns':[]},
                   {'op':'create_table','table':'x;drop table companies','columns':[{'name':'a','type':'TEXT'}]},
                   {'op':'add_nullable_columns','table':'companies','columns':[{'name':'a','type':'TEXT DEFAULT 1'}]},
                   {'op':'create_table','table':'sqlite_shadow','columns':[{'name':'a','type':'TEXT'}]}):
            with self.subTest(op=op):
                self.write(operations=[op])
                with self.assertRaises(u.UpdateError):
                    self.rehearse()
        self.unchanged()

    def test_existing_rows_unchanged(self):
        original=m.execute
        def corrupt(path,plan):
            original(path,plan)
            with closing(sqlite3.connect(path)) as c:
                c.execute("UPDATE companies SET name='modified' WHERE id=99")
                c.commit()
        with patch.object(m,'execute',side_effect=corrupt):
            with self.assertRaises(u.UpdateError):
                self.rehearse()
        self.unchanged()

    def test_new_column_must_be_null(self):
        original=m.execute
        def corrupt(path,plan):
            original(path,plan)
            with closing(sqlite3.connect(path)) as c:
                c.execute("UPDATE companies SET lab_note='modified' WHERE id=99")
                c.commit()
        with patch.object(m,'execute',side_effect=corrupt):
            with self.assertRaises(u.UpdateError):
                self.rehearse()
        self.unchanged()

    def test_unexpected_schema_object(self):
        original=m.execute
        def corrupt(path,plan):
            original(path,plan)
            with closing(sqlite3.connect(path)) as c:
                c.execute('CREATE TABLE unexpected (id INTEGER)')
                c.commit()
        with patch.object(m,'execute',side_effect=corrupt):
            with self.assertRaises(u.UpdateError):
                self.rehearse()
        self.unchanged()

    def test_confirmation_and_lock(self):
        with self.assertRaises(u.UpdateError):
            self.rehearse(confirm=False)
        with deploy.locked(self.root):
            with self.assertRaises(RuntimeError):
                self.rehearse()
        self.unchanged()


if __name__=='__main__':
    unittest.main()
