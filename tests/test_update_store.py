import base64
import copy
import datetime as dt
import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import deploy
import update_center as u
import update_store as s


class UpdateStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base=Path(self.temp.name).resolve()
        self.root=base/'installation'
        self.root.mkdir()
        release=self.root/'releases'/'fixture'
        interpreter=deploy.py(release)
        interpreter.parent.mkdir(parents=True)
        interpreter.write_bytes(b'not executable')
        self.active=self.root/'active.json'
        self.active.write_text(json.dumps({'release':'fixture','version':'0.11.0-beta.2','schema':112}),encoding='utf-8')
        self.db=deploy.database(self.root)
        self.db.parent.mkdir()
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('PRAGMA user_version=112')
            c.execute('CREATE TABLE fixture (value TEXT)')
            c.execute("INSERT INTO fixture VALUES ('preserve')")
            c.commit()
        self.original=self.db.read_bytes()
        self.key=Ed25519PrivateKey.generate()
        public=self.key.public_key()
        self.pem=base/'key.pem'
        self.pem.write_bytes(public.public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
        self.fingerprint=hashlib.sha256(public.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
        self.folder=base/'packages'
        self.folder.mkdir()
        self.manifest=base/'manifest.json'
        self.data=b'not an executable'
        self.today=dt.date(2026,12,14)
        self.state=self.root/s.STATE
        self.payload={'format':1,'product':'ERP360 Local','channel':'stable','sequence':7,
            'version':'1.0.0','source_commit':'a'*40,'published_on':'2026-12-01',
            'expires_on':'2026-12-31','min_schema':112,'max_schema':112,'target_schema':113}
        self.make_manifest()

    def make_manifest(self,**changes):
        p={**self.payload,**changes}
        p['packages']=[{'edition':edition,'filename':name,'bytes':len(self.data),
                      'sha256':hashlib.sha256(self.data).hexdigest()}
                      for edition,name in u.expected_names(p['version']).items()]
        for item in p['packages']:
            (self.folder/item['filename']).write_bytes(self.data)
        self.manifest.write_text(json.dumps({'payload':p,'signature':base64.b64encode(self.key.sign(u.canonical(p))).decode('ascii')}),encoding='utf-8')
        return p

    def init(self,**kwargs):
        opts={'sequence_floor':6,'confirm':True,'today':self.today}
        opts.update(kwargs)
        return s.initialize(self.root,self.pem,self.fingerprint,**opts)

    def inspect(self,**kwargs):
        opts={'today':self.today}
        opts.update(kwargs)
        return s.inspect(self.root,self.manifest,self.folder,'offline',**opts)

    def test_explicit_trust_and_no_replacement(self):
        with self.assertRaises(u.UpdateError):
            self.init(confirm=False)
        self.assertFalse(self.state.exists())
        self.init()
        old=self.state.read_bytes()
        with self.assertRaises(u.UpdateError):
            self.init(sequence_floor=0)
        self.assertEqual(self.state.read_bytes(),old)

    def test_missing_state_does_not_initialize(self):
        with self.assertRaises(FileNotFoundError):
            self.inspect()
        self.assertFalse(self.state.exists())

    def test_observation_and_exact_retry(self):
        self.init()
        result=self.inspect()
        self.assertEqual(result['installed_version'],'0.11.0-beta.2')
        self.assertEqual(result['installed_schema'],112)
        self.assertFalse(result['installed'])
        self.assertFalse(result['installation_authorized'])
        self.assertEqual(result['observed_sequence'],7)
        self.assertEqual(self.inspect()['observed_manifest_sha256'],result['observed_manifest_sha256'])
        self.assertEqual(self.db.read_bytes(),self.original)

    def test_floor_and_sequence_equivocation(self):
        self.init()
        self.make_manifest(sequence=6)
        with self.assertRaises(u.UpdateError):
            self.inspect()
        self.make_manifest()
        self.inspect()
        old=self.state.read_bytes()
        self.make_manifest(source_commit='b'*40)
        with self.assertRaises(u.UpdateError):
            self.inspect()
        self.make_manifest(sequence=6)
        with self.assertRaises(u.UpdateError):
            self.inspect()
        self.assertEqual(self.state.read_bytes(),old)

    def test_higher_sequence_cannot_rollback_version(self):
        self.init()
        self.make_manifest(version='1.1.0')
        self.inspect()
        old=self.state.read_bytes()
        self.make_manifest(sequence=8,version='1.0.0')
        with self.assertRaises(u.UpdateError):
            self.inspect()
        self.assertEqual(self.state.read_bytes(),old)
        self.make_manifest(sequence=8,version='1.2.0')
        self.assertEqual(self.inspect()['observed_sequence'],8)

    def test_clock_regression(self):
        self.init()
        self.inspect(today=dt.date(2026,12,15))
        old=self.state.read_bytes()
        with self.assertRaises(u.UpdateError):
            self.inspect(today=self.today)
        self.assertEqual(self.state.read_bytes(),old)

    def test_failed_package_preserves_floor(self):
        self.init()
        old=self.state.read_bytes()
        (self.folder/u.expected_names('1.0.0')['offline']).write_bytes(b'corrupt')
        with self.assertRaises(u.UpdateError):
            self.inspect()
        self.assertEqual(self.state.read_bytes(),old)

    def test_schema_mismatch_and_pending_installation(self):
        self.init()
        old=self.state.read_bytes()
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('PRAGMA user_version=111')
        with self.assertRaises(u.UpdateError):
            self.inspect()
        with closing(sqlite3.connect(self.db)) as c:
            c.execute('PRAGMA user_version=112')
        (self.root/deploy.INSTALL_PENDING).write_text('{}')
        with self.assertRaises(u.UpdateError):
            self.inspect()
        self.assertEqual(self.state.read_bytes(),old)

    def test_sidecar_and_busy_lock(self):
        self.init()
        sidecar=Path(str(self.db)+'-wal')
        sidecar.write_bytes(b'fixture')
        with self.assertRaises(u.UpdateError):
            self.inspect()
        sidecar.unlink()
        with deploy.locked(self.root):
            with self.assertRaises(RuntimeError):
                self.inspect()

    def test_clean_wal_database_is_read_without_sidecars(self):
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute('PRAGMA journal_mode=WAL').fetchone()[0],'wal')
            c.execute("INSERT INTO fixture VALUES ('wal fixture')")
            c.commit()
        original=self.db.read_bytes()
        sidecars=[Path(str(self.db)+suffix) for suffix in ('-wal','-shm','-journal')]
        self.assertFalse(any(os.path.lexists(p) for p in sidecars))
        self.init()
        self.inspect()
        self.assertEqual(self.db.read_bytes(),original)
        self.assertFalse(any(os.path.lexists(p) for p in sidecars))

    def test_invalid_state_rejected(self):
        self.init()
        state=json.loads(self.state.read_text())
        state['fingerprint']='0'*64
        self.state.write_text(json.dumps(state))
        old=self.state.read_bytes()
        with self.assertRaises(u.UpdateError):
            self.inspect()
        self.assertEqual(self.state.read_bytes(),old)

    def test_state_publication_failure(self):
        self.init()
        old=self.state.read_bytes()
        with patch.object(s.os,'replace',side_effect=OSError('simulated failure')):
            with self.assertRaises(OSError):
                self.inspect()
        self.assertEqual(self.state.read_bytes(),old)
        self.assertEqual(list(self.root.glob('.update-trust-*.tmp')),[])

    def test_linked_state_rejected(self):
        self.init()
        other=self.root/'other.json'
        self.state.rename(other)
        try:
            self.state.symlink_to(other)
        except OSError:
            self.skipTest('Host cannot create symlinks')
        with self.assertRaises(u.UpdateError):
            self.inspect()


if __name__=='__main__':
    unittest.main()
