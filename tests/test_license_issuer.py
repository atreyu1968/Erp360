import json
import tempfile
import unittest
from pathlib import Path
from license_verify import verify,LicenseError
from licensing_issuer.issuer import generate_key,load_private,issue,write_new

class IssuerTest(unittest.TestCase):
    def test_roundtrip_encrypted_key_and_exclusive_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            private=root/'private.pem'; public=root/'public.pem'
            phrase=b'synthetic-test-passphrase-only'
            pub=generate_key(private,public,phrase)
            self.assertIn(b'ENCRYPTED PRIVATE KEY',private.read_bytes())
            with self.assertRaises((ValueError,TypeError)):load_private(private,b'wrong-password')
            key=load_private(private,phrase)
            raw=issue(key,'professional','2026-01-01',None)
            self.assertEqual(verify(raw,pub)['edition'],'professional')
            other=issue(key,'server','2026-01-01','2027-01-01')
            self.assertNotEqual(json.loads(raw)['payload']['license_id'],json.loads(other)['payload']['license_id'])
            out=root/'license.json'
            write_new(out,raw)
            with self.assertRaises(FileExistsError):write_new(out,other)
            self.assertEqual(out.read_bytes(),raw)
            existing=private.read_bytes()
            with self.assertRaises(FileExistsError):generate_key(private,public,phrase)
            self.assertEqual(private.read_bytes(),existing)
            with self.assertRaises(LicenseError):issue(key,'trial','2026-01-01',None)

    def test_bad_key_destination_and_short_phrase(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with self.assertRaises(ValueError):generate_key(root/'key',root/'key',b'long-enough-passphrase')
            with self.assertRaises(ValueError):generate_key(root/'a',root/'b',b'short')
            self.assertEqual(list(root.iterdir()),[])

if __name__=='__main__':unittest.main()
