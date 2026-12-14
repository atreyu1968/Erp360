import base64
import datetime as dt
import hashlib
import json
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import deploy
import update_center as u
import update_store as s
import update_rotation as r
import test_update_store as fixtures


def pem(key):
    return key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode('ascii')


def fingerprint(key):
    return hashlib.sha256(key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()


class RotationTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.UpdateStoreTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.f.init()
        self.old=self.f.key
        self.new=Ed25519PrivateKey.generate()
        self.document=self.f.folder/'rotation.json'
        self.payload={'format':1,'product':'ERP360 Local','channel':'stable','sequence':8,
            'previous_fingerprint':fingerprint(self.old),'next_fingerprint':fingerprint(self.new),
            'next_public_key':pem(self.new),'published_on':'2026-12-01','expires_on':'2026-12-31'}
        self.write()

    def write(self,previous=None,next_key=None,**changes):
        previous=self.old if previous is None else previous
        next_key=self.new if next_key is None else next_key
        p={**self.payload,**changes}
        body=r.canonical(p)
        e={'payload':p,'previous_signature':base64.b64encode(previous.sign(body)).decode('ascii'),
            'next_signature':base64.b64encode(next_key.sign(body)).decode('ascii')}
        self.document.write_text(json.dumps(e),encoding='utf-8')
        return e

    def rotate(self,**kwargs):
        opts={'confirm':True,'today':self.f.today}
        opts.update(kwargs)
        return r.rotate(self.f.root,self.document,fingerprint(self.new),**opts)

    def rejected(self):
        old=self.f.state.read_bytes()
        with self.assertRaises(u.UpdateError):
            self.rotate()
        self.assertEqual(self.f.state.read_bytes(),old)
        self.assertEqual(self.f.db.read_bytes(),self.f.original)

    def test_valid_transition_preserves_floor_and_version(self):
        self.f.make_manifest(version='1.1.0')
        self.f.inspect()
        result=self.rotate()
        state,key=s.load(self.f.root)
        self.assertEqual(state['format'],2)
        self.assertEqual(state['sequence'],8)
        self.assertEqual(state['observed_version'],'1.1.0')
        self.assertIsNone(state['manifest_sha256'])
        self.assertEqual(state['retired_fingerprints'],[fingerprint(self.old)])
        self.assertEqual(result['fingerprint'],fingerprint(self.new))
        self.assertFalse(result['installed'])
        self.assertFalse(result['installation_authorized'])
        self.assertEqual(self.f.db.read_bytes(),self.f.original)
        # Even with a greater sequence, the old signing key is no longer trusted.
        self.f.make_manifest(sequence=9,version='1.2.0')
        with self.assertRaises(u.UpdateError):
            self.f.inspect()
        self.f.key=self.new
        self.f.make_manifest(sequence=9,version='1.0.0')
        with self.assertRaises(u.UpdateError):
            self.f.inspect()
        self.f.make_manifest(sequence=8,version='1.2.0')
        with self.assertRaises(u.UpdateError):
            self.f.inspect()
        self.f.make_manifest(sequence=9,version='1.2.0')
        self.assertEqual(self.f.inspect()['observed_sequence'],9)

    def test_confirmation_and_external_fingerprint(self):
        old=self.f.state.read_bytes()
        with self.assertRaises(u.UpdateError):
            self.rotate(confirm=False)
        with self.assertRaises(u.UpdateError):
            r.rotate(self.f.root,self.document,'0'*64,confirm=True,today=self.f.today)
        self.assertEqual(self.f.state.read_bytes(),old)

    def test_both_signatures_required(self):
        unrelated=Ed25519PrivateKey.generate()
        self.write(previous=unrelated)
        self.rejected()
        self.write(next_key=unrelated)
        self.rejected()

    def test_modified_payload_and_duplicate_field(self):
        e=self.write()
        e['payload']['sequence']=9
        self.document.write_text(json.dumps(e))
        self.rejected()
        self.document.write_text('{"payload":{},"payload":{},"previous_signature":"","next_signature":""}')
        self.rejected()

    def test_sequence_and_dates(self):
        for changes in [{'sequence':6},{'sequence':True},{'published_on':'2026-12-15'},
                        {'expires_on':'2026-12-13'},{'expires_on':'2027-01-15'},
                        {'previous_fingerprint':'0'*64},{'channel':'beta'}]:
            with self.subTest(changes=changes):
                self.write(**changes)
                self.rejected()

    def test_replay_and_retired_key(self):
        self.rotate()
        self.rejected()
        # A correctly double-signed attempt to restore the retired key is also rejected.
        self.old,self.new=self.new,self.old
        self.write(sequence=9,previous_fingerprint=fingerprint(self.old),
                   next_fingerprint=fingerprint(self.new),next_public_key=pem(self.new))
        self.rejected()

    def test_second_rotation_preserves_history(self):
        original=fingerprint(self.old)
        self.rotate()
        middle=fingerprint(self.new)
        self.old,self.new=self.new,Ed25519PrivateKey.generate()
        self.write(sequence=9,previous_fingerprint=fingerprint(self.old),
                   next_fingerprint=fingerprint(self.new),next_public_key=pem(self.new))
        self.rotate()
        state,_=s.load(self.f.root)
        self.assertEqual(state['retired_fingerprints'],[original,middle])
        self.assertEqual(state['sequence'],9)

    def test_state_publication_failure(self):
        original=self.f.state.read_bytes()
        with patch.object(s.os,'replace',side_effect=OSError('simulated failure')):
            with self.assertRaises(OSError):
                self.rotate()
        self.assertEqual(self.f.state.read_bytes(),original)
        self.assertEqual(list(self.f.root.glob('.update-trust-*.tmp')),[])

    def test_busy_or_incomplete_installation(self):
        original=self.f.state.read_bytes()
        with deploy.locked(self.f.root):
            with self.assertRaises(RuntimeError):
                self.rotate()
        (self.f.root/deploy.INSTALL_PENDING).write_text('{}')
        self.rejected()
        self.assertEqual(self.f.state.read_bytes(),original)

    def test_clock_regression(self):
        self.f.inspect(today=dt.date(2026,12,15))
        self.rejected()

    def test_key_and_fingerprint_mismatch(self):
        self.write(next_public_key=pem(Ed25519PrivateKey.generate()))
        self.rejected()


if __name__=='__main__':
    unittest.main()
