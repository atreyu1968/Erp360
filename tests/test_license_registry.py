from contextlib import closing
import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from license_verify import verify
from licensing_issuer.registry import initialize,connect,add_customer,register_license,list_customers,list_licenses,export_license

class RegistryTest(unittest.TestCase):
    def test_issue_renew_export_and_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);db=root/'commercial.sqlite3'
            initialize(db)
            key=Ed25519PrivateKey.generate()
            a=add_customer(db,'Cliente sintético A')
            b=add_customer(db,'Cliente sintético B')
            self.assertEqual(len(list_customers(db)),2)
            first=register_license(db,key,a,'professional','2026-01-01','2026-12-31')
            for customer,start in [(b,'2027-01-01'),(a,'2026-12-31')]:
                with self.assertRaises(ValueError):
                    register_license(db,key,customer,'professional',start,'2027-12-31',first)
            second=register_license(db,key,a,'server','2027-01-01','2027-12-31',first)
            with self.assertRaises(ValueError):
                register_license(db,key,a,'server','2027-01-01','2027-12-31',first)
            self.assertEqual(len(list_licenses(db,a)),2)
            self.assertEqual(list_licenses(db,b),[])
            self.assertEqual(list_licenses(db,a)[1]['renewed_from'],first)
            dest=root/'license.json'
            export_license(db,second,dest)
            self.assertEqual(verify(dest.read_bytes(),key.public_key(),dt.date(2027,1,1))['license_id'],second)
            with self.assertRaises(FileExistsError):export_license(db,first,dest)
            with connect(db) as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM events').fetchone()[0],4)
            self.assertEqual(len(list_licenses(db)),2)
            with self.assertRaises(FileExistsError):initialize(db)
            other=root/'unrelated.sqlite3'
            with closing(sqlite3.connect(other)) as c, c:c.execute('CREATE TABLE unrelated(id INTEGER)')
            with self.assertRaises(ValueError):add_customer(other,'No')
            missing=root/'missing.sqlite3'
            with self.assertRaises(sqlite3.Error):list_customers(missing)
            self.assertFalse(missing.exists())

if __name__=='__main__':unittest.main()
