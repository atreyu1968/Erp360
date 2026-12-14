"""Recovery into a new installation: no overwrite, no revived sessions."""
import contextlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import deploy

class TransferRecoveryTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.root=base/'target'
        self.root.mkdir()
        self.release=self.root/'releases'/'fixture'
        interpreter=deploy.py(self.release)
        interpreter.parent.mkdir(parents=True)
        interpreter.touch()
        (self.root/'active.json').write_text(json.dumps({'release':'fixture','version':'test','schema':112}),encoding='utf-8')
        self.source=base/'backup.sqlite3'
        with contextlib.closing(sqlite3.connect(self.source)) as conn:
            conn.executescript('PRAGMA user_version=112; CREATE TABLE sessions(token); CREATE TABLE hr_portal_sessions(token); CREATE TABLE demo(value); INSERT INTO sessions VALUES("old"); INSERT INTO hr_portal_sessions VALUES("old-hr"); INSERT INTO demo VALUES(42);')
            conn.commit()
        self.original=self.source.read_bytes()
        self.live=deploy.database(self.root)
        commands=patch.object(deploy.subprocess,'run')
        self.addCleanup(commands.stop)
        self.commands=commands.start()

    def test_transfer_preserves_records_and_invalidates_sessions(self):
        self.assertEqual(deploy.restore_new(self.root,self.source,True),self.live)
        with contextlib.closing(sqlite3.connect(self.live)) as conn:
            self.assertEqual(conn.execute('SELECT value FROM demo').fetchone()[0],42)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM sessions').fetchone()[0],0)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM hr_portal_sessions').fetchone()[0],0)
        self.assertEqual(self.source.read_bytes(),self.original)
        self.assertEqual(self.commands.call_count,3)
        before=self.live.read_bytes()
        with self.assertRaises(RuntimeError):deploy.restore_new(self.root,self.source,True)
        self.assertEqual(self.live.read_bytes(),before)

    def test_confirmation_and_local_only(self):
        with self.assertRaises(RuntimeError):deploy.restore_new(self.root,self.source)
        (self.root/'server-config.json').write_text(json.dumps({'host':'0.0.0.0','port':8000}))
        with self.assertRaises(RuntimeError):deploy.restore_new(self.root,self.source,True)
        (self.root/'server-config.json').unlink()
        (self.root/'tls-config.json').write_text('{}')
        with self.assertRaises(RuntimeError):deploy.restore_new(self.root,self.source,True)
        self.assertFalse(self.live.exists())
        self.commands.assert_not_called()

    def test_sidecar_blocks_publication(self):
        self.live.parent.mkdir()
        sidecar=Path(str(self.live)+'-wal')
        sidecar.write_bytes(b'preserve')
        with self.assertRaises(RuntimeError):deploy.restore_new(self.root,self.source,True)
        self.assertFalse(self.live.exists())
        self.assertEqual(sidecar.read_bytes(),b'preserve')

    def test_verification_failure_never_publishes(self):
        import subprocess
        self.commands.side_effect=subprocess.CalledProcessError(1,['hr_recovery.py'])
        with self.assertRaises(subprocess.CalledProcessError):
            deploy.restore_new(self.root,self.source,True)
        self.assertFalse(self.live.exists())
        self.assertEqual(self.source.read_bytes(),self.original)
        self.assertEqual(list(self.live.parent.iterdir()),[])

    def test_concurrent_destination_is_not_overwritten(self):
        original=deploy.publish_backup
        def collision(stage,dest):
            dest.write_bytes(b'other data')
            original(stage,dest)
        with patch.object(deploy,'publish_backup',side_effect=collision):
            with self.assertRaises(FileExistsError):deploy.restore_new(self.root,self.source,True)
        self.assertEqual(self.live.read_bytes(),b'other data')
        self.assertEqual(self.source.read_bytes(),self.original)

    def test_incompatible_schema_rejected(self):
        with contextlib.closing(sqlite3.connect(self.source)) as conn:
            conn.execute('PRAGMA user_version=111')
        with self.assertRaises(RuntimeError):deploy.restore_new(self.root,self.source,True)
        self.assertFalse(self.live.exists())
        self.commands.assert_not_called()

if __name__=='__main__':unittest.main()
