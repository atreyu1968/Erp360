import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from licensing_issuer.issuer import issue
import license_store as s
import deploy

class LicenseStoreTest(unittest.TestCase):
    def test_trust_import_and_preserve_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);key=Ed25519PrivateKey.generate()
            source=root/'pub.pem'
            source.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
            f=s.fingerprint(key.public_key());day=dt.date(2026,1,15)
            raw=issue(key,'professional','2026-01-01','2026-01-31')
            license=root/'candidate.json';license.write_bytes(raw)
            with patch('deploy.active',return_value=(root,{})):
                self.assertEqual(s.status(root)['state'],'no_trust')
                with self.assertRaises(ValueError):s.trust(root,source,'0'*64,True)
                with self.assertRaises(ValueError):s.trust(root,source,f)
                s.trust(root,source,f,True)
                self.assertEqual(s.status(root)['state'],'no_license')
                with self.assertRaises(ValueError):s.trust(root,source,f,True)
                with self.assertRaises(ValueError):s.install_license(root,license,today=day)
                self.assertEqual(s.install_license(root,license,True,day)['state'],'valid')
                self.assertEqual(s.status(root,dt.date(2026,2,1))['state'],'expired')
                self.assertFalse(s.status(root,day)['enforced'])
                for invalid in [issue(Ed25519PrivateKey.generate(),'server','2026-01-01',None),issue(key,'server','2027-01-01',None),b'{}']:
                    license.write_bytes(invalid)
                    with self.assertRaises(ValueError):s.install_license(root,license,True,day)
                    self.assertEqual((root/s.DOCUMENT).read_bytes(),raw)
                license.write_bytes(raw)
                with deploy.locked(root):
                    with self.assertRaises(RuntimeError):s.install_license(root,license,True,day)
                self.assertFalse(deploy.database(root).exists())
                (root/s.DOCUMENT).write_bytes(b'{}')
                self.assertEqual(s.status(root,day)['state'],'invalid')

if __name__=='__main__':unittest.main()
