import datetime as dt
import os
import unittest
from unittest.mock import patch

import update_authenticode as a
import update_center as u
import update_staging as g
import test_update_store as fixtures


class PublisherTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.UpdateStoreTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.f.init()
        self.pin='a'*64
        self.report={'status':'Valid','signature_type':'Authenticode',
                     'signer_sha256':self.pin,'timestamp_present':True}

    def stage(self,edition='offline'):
        return g.stage(self.f.root,self.f.manifest,self.f.folder,edition,
                       confirm=True,today=self.f.today)

    def verify(self,stage_id,**kwargs):
        opts={'confirm':True,'today':self.f.today}
        opts.update(kwargs)
        return a.verify(self.f.root,stage_id,self.pin,**opts)

    def test_valid_report_policy(self):
        result=a.check_report(self.report,self.pin)
        self.assertTrue(result['authenticode_verified'])
        self.assertTrue(result['timestamp_certificate_present'])
        self.assertFalse(result['installation_authorized'])

    def test_reject_invalid_or_catalog_signature(self):
        for status in ('NotSigned','HashMismatch','NotTrusted','UnknownError','NotSupportedFileFormat'):
            with self.subTest(status=status),self.assertRaises(u.UpdateError):
                a.check_report({**self.report,'status':status},self.pin)
        with self.assertRaises(u.UpdateError):
            a.check_report({**self.report,'signature_type':'Catalog'},self.pin)

    def test_wrong_publisher_and_missing_timestamp(self):
        for report in ({**self.report,'signer_sha256':'b'*64},
                       {**self.report,'signer_sha256':None},
                       {**self.report,'timestamp_present':False},
                       {**self.report,'timestamp_present':1},
                       {**self.report,'unknown':True}):
            with self.subTest(report=report),self.assertRaises(u.UpdateError):
                a.check_report(report,self.pin)
        with self.assertRaises(u.UpdateError):
            a.check_report(self.report,'not-a-pin')

    def test_staged_verification_does_not_authorize_execution(self):
        prepared=self.stage()
        old=self.f.state.read_bytes()
        with patch.object(a,'platform_report',return_value=self.report) as native:
            result=self.verify(prepared['stage_id'])
        native.assert_called_once_with(self.f.root/g.STAGING/prepared['stage_id']/prepared['filename'])
        self.assertTrue(result['authenticode_verified'])
        self.assertFalse(result['installed'])
        self.assertFalse(result['installation_authorized'])
        self.assertEqual(self.f.state.read_bytes(),old)
        self.assertEqual(self.f.db.read_bytes(),self.f.original)

    def test_confirmation_and_portable_rejected(self):
        prepared=self.stage('portable')
        with patch.object(a,'platform_report') as native:
            with self.assertRaises(u.UpdateError):
                self.verify(prepared['stage_id'],confirm=False)
            with self.assertRaises(u.UpdateError):
                self.verify(prepared['stage_id'])
        native.assert_not_called()

    def test_tampering_during_platform_check(self):
        prepared=self.stage()
        old=self.f.state.read_bytes()
        def tamper(path):
            path.write_bytes(b'x'*len(self.f.data))
            return self.report
        with patch.object(a,'platform_report',side_effect=tamper):
            with self.assertRaises(u.UpdateError):
                self.verify(prepared['stage_id'])
        self.assertEqual(self.f.state.read_bytes(),old)

    def test_stale_stage_never_reaches_windows(self):
        prepared=self.stage()
        self.f.make_manifest(sequence=8,version='1.1.0')
        self.stage()
        with patch.object(a,'platform_report') as native:
            with self.assertRaises(u.UpdateError):
                self.verify(prepared['stage_id'])
        native.assert_not_called()

    def test_native_platform_rejects_unsigned_fixture(self):
        prepared=self.stage()
        path=self.f.root/g.STAGING/prepared['stage_id']/prepared['filename']
        if os.name=='nt':
            report=a.platform_report(path)
            self.assertNotEqual(report['status'],'Valid')
            with self.assertRaises(u.UpdateError):
                self.verify(prepared['stage_id'])
        else:
            with self.assertRaises(u.UpdateError):
                a.platform_report(path)


if __name__=='__main__':
    unittest.main()
