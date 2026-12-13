import base64
import datetime as dt
import json
import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from license_verify import verify,canonical,LicenseError

class LicenseVerification(unittest.TestCase):
    def setUp(self):
        self.key=Ed25519PrivateKey.generate()
        self.payload={'format':1,'product':'ERP360 Local','license_id':'TEST-ONLY','edition':'trial','not_before':'2026-01-01','expires_on':'2026-01-31'}
        self.now=dt.date(2026,1,15)

    def signed(self,payload=None):
        p=self.payload if payload is None else payload
        sig=base64.b64encode(self.key.sign(canonical(p))).decode('ascii')
        return json.dumps({'payload':p,'signature':sig}).encode()

    def check(self,raw,day=None,key=None):
        return verify(raw,key or self.key.public_key(),today=day or self.now)

    def test_inclusive_dates(self):
        raw=self.signed()
        for day,state in [(dt.date(2025,12,31),'not_yet_valid'),(dt.date(2026,1,1),'valid'),(dt.date(2026,1,31),'valid'),(dt.date(2026,2,1),'expired')]:
            self.assertEqual(self.check(raw,day)['state'],state)

    def test_tampering_and_wrong_key(self):
        raw=self.signed()
        envelope=json.loads(raw)
        envelope['payload']['edition']='server'
        with self.assertRaises(LicenseError):self.check(json.dumps(envelope).encode())
        with self.assertRaises(LicenseError):self.check(raw,key=Ed25519PrivateKey.generate().public_key())

    def test_invalid_claims_and_input(self):
        for changes in [{'format':True},{'product':'ERP360 Enterprise'},{'edition':[]},{'expires_on':None},{'not_before':'2026-02-01'},{'expires_on':'2026-02-30'},{'license_id':'../../file'},{'extra':1}]:
            with self.subTest(changes=changes):
                with self.assertRaises(LicenseError):self.check(self.signed({**self.payload,**changes}))
        for raw in [b'{}',b'{"payload":{},"payload":{},"signature":""}',b'\xff',b'x'*16385]:
            with self.assertRaises(LicenseError):self.check(raw)

    def test_perpetual_desktop(self):
        result=self.check(self.signed({**self.payload,'edition':'desktop','expires_on':None}))
        self.assertEqual(result['state'],'valid')

if __name__=='__main__':unittest.main()
