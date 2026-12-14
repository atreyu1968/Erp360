import base64
import copy
import datetime as dt
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import update_center as u


class SignedUpdateTest(unittest.TestCase):
    def setUp(self):
        self.private=Ed25519PrivateKey.generate()
        self.key=self.private.public_key()
        self.today=dt.date(2026,12,14)
        self.data=b'fixture-only-not-an-executable'
        self.payload={
            'format':1,'product':'ERP360 Local','channel':'stable','sequence':7,
            'version':'1.0.0','source_commit':'a'*40,
            'published_on':'2026-12-01','expires_on':'2026-12-31',
            'min_schema':112,'max_schema':113,'target_schema':114,
            'packages':[{'edition':edition,'filename':name,'bytes':len(self.data),
                         'sha256':hashlib.sha256(self.data).hexdigest()}
                        for edition,name in u.expected_names('1.0.0').items()]
        }

    def envelope(self,p=None,private=None):
        p=self.payload if p is None else p
        private=self.private if private is None else private
        return json.dumps({'payload':p,'signature':base64.b64encode(private.sign(u.canonical(p))).decode()}).encode()

    def verify(self,raw=None,**kw):
        opts=dict(installed_version='0.11.0-beta.2',installed_schema=112,last_sequence=6,today=self.today)
        opts.update(kw)
        return u.verify(self.envelope() if raw is None else raw,self.key,**opts)

    def rejected(self,**changes):
        p=copy.deepcopy(self.payload)
        p.update(changes)
        with self.assertRaises(u.UpdateError):
            self.verify(self.envelope(p))

    def test_valid(self):
        self.assertEqual(self.verify(),self.payload)

    def test_trust_fingerprint(self):
        raw=self.key.public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
        der=self.key.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        u.trusted_key(raw,hashlib.sha256(der).hexdigest())
        with self.assertRaises(u.UpdateError):
            u.trusted_key(raw,'0'*64)

    def test_wrong_signer_and_modified_payload(self):
        with self.assertRaises(u.UpdateError):
            self.verify(self.envelope(private=Ed25519PrivateKey.generate()))
        e=json.loads(self.envelope())
        e['payload']['sequence']=8
        with self.assertRaises(u.UpdateError):
            self.verify(json.dumps(e).encode())

    def test_wrong_product_channel_format(self):
        for changes in [{'product':'Other'},{'channel':'beta'},{'format':True},{'format':2}]:
            with self.subTest(changes=changes):
                self.rejected(**changes)

    def test_replay_and_version_rollback(self):
        for opts in [{'last_sequence':7},{'last_sequence':8},{'installed_version':'1.0.0'},
                     {'installed_version':'1.1.0'},{'last_sequence':True}]:
            with self.subTest(opts=opts),self.assertRaises(u.UpdateError):
                self.verify(**opts)
        self.rejected(version='1.0.0-rc.1')

    def test_semver_order(self):
        self.assertLess(u.version_key('1.0.0-beta.9'),u.version_key('1.0.0-beta.10'))
        self.assertLess(u.version_key('1.0.0-rc.2'),u.version_key('1.0.0'))
        self.assertLess(u.version_key('1.9.9'),u.version_key('1.10.0'))
        with self.assertRaises(u.UpdateError):
            u.version_key('01.0.0')

    def test_validity(self):
        for today in (dt.date(2026,11,30),dt.date(2027,1,1)):
            with self.assertRaises(u.UpdateError):
                self.verify(today=today)
        self.rejected(expires_on='2027-12-31')
        self.rejected(published_on='2026-02-30')
        self.verify(today=dt.date(2026,12,1))
        self.verify(today=dt.date(2026,12,31))

    def test_schema(self):
        for schema in (111,114,True):
            with self.assertRaises(u.UpdateError):
                self.verify(installed_schema=schema)
        self.rejected(target_schema=112)
        self.rejected(min_schema=114)
        self.rejected(max_schema=True)

    def test_duplicate_and_unknown_fields(self):
        with self.assertRaises(u.UpdateError):
            self.verify(b'{"payload":{},"payload":{},"signature":"x"}')
        self.rejected(extra='unknown')
        with self.assertRaises(u.UpdateError):
            self.verify(b'x'*(u.MAX_MANIFEST+1))

    def test_package_metadata(self):
        for field,value in [('filename','../evil.exe'),('bytes',True),('bytes',0),('sha256','g'*64),
                            ('edition','unknown'),('edition','offline')]:
            p=copy.deepcopy(self.payload['packages'])
            p[0][field]=value
            with self.subTest(field=field,value=value):
                self.rejected(packages=p)
        self.rejected(packages=self.payload['packages'][:2])

    def test_package_bytes(self):
        p=self.verify()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            name=u.expected_names('1.0.0')['offline']
            file=root/name
            file.write_bytes(self.data)
            result=u.verify_package(root,p,'offline')
            self.assertTrue(result['package_hash_verified'])
            self.assertFalse(result['installation_authorized'])
            self.assertFalse(result['authenticode_verified'])
            file.write_bytes(b'x'*len(self.data))
            with self.assertRaises(u.UpdateError):
                u.verify_package(root,p,'offline')
            file.write_bytes(self.data+b'x')
            with self.assertRaises(u.UpdateError):
                u.verify_package(root,p,'offline')

    def test_missing_and_link(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=self.verify()
            with self.assertRaises(OSError):
                u.verify_package(root,p,'online')
            target=root/'fixture'
            target.write_bytes(self.data)
            try:
                (root/u.expected_names('1.0.0')['online']).symlink_to(target)
            except OSError:
                self.skipTest('Host cannot create symlinks')
            with self.assertRaises(u.UpdateError):
                u.verify_package(root,p,'online')


if __name__=='__main__':
    unittest.main()
