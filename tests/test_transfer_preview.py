"""Recovery wizard preflight is advisory, never performs recovery."""
import contextlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
import admin
import deploy

class TransferPreviewTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name).resolve()
        self.root=base/'destination'
        self.root.mkdir()
        release=self.root/'releases'/'fixture'
        interpreter=deploy.py(release)
        interpreter.parent.mkdir(parents=True)
        interpreter.touch()
        (self.root/'active.json').write_text(json.dumps({'release':'fixture','version':'test','schema':112}),encoding='utf-8')
        (self.root/'deploy.py').touch()
        self.source=base/'private-source.sqlite3'
        with contextlib.closing(sqlite3.connect(self.source)) as conn:
            conn.executescript('PRAGMA user_version=112; CREATE TABLE demo(value); INSERT INTO demo VALUES("PRIVATE_RECORD");')
            conn.commit()
        self.live=deploy.database(self.root)

    def test_preview_is_advisory_and_does_not_create_database(self):
        original=self.source.read_bytes()
        result=admin.transfer_preview(self.root,self.source)
        self.assertEqual(result['schema'],112)
        self.assertFalse(result['integrity_verified'])
        self.assertFalse(result['hr_keys_verified'])
        self.assertEqual(result['source_bytes'],len(original))
        self.assertFalse(self.live.exists())
        self.assertEqual(self.source.read_bytes(),original)
        self.assertNotIn('PRIVATE_RECORD',json.dumps(result))
        self.assertNotIn(str(self.source),json.dumps(result))
        cmd=admin.command(self.root,'restore-new','--source',self.source,'--confirm-restore')
        self.assertEqual(cmd[2:],['restore-new','--target',str(self.root),'--source',str(self.source),'--confirm-restore'])

    def test_busy_or_initialized_destination_rejected(self):
        with deploy.locked(self.root):
            with self.assertRaises(RuntimeError):admin.transfer_preview(self.root,self.source)
        self.live.parent.mkdir()
        self.live.write_bytes(b'preserve')
        with self.assertRaises(ValueError):admin.transfer_preview(self.root,self.source)
        self.assertEqual(self.live.read_bytes(),b'preserve')
        self.live.unlink()
        sidecar=Path(str(self.live)+'-wal')
        sidecar.write_bytes(b'preserve')
        with self.assertRaises(ValueError):admin.transfer_preview(self.root,self.source)
        self.assertEqual(sidecar.read_bytes(),b'preserve')

    def test_lan_and_tls_rejected(self):
        cfg=self.root/'server-config.json'
        cfg.write_text(json.dumps({'host':'0.0.0.0','port':8000}))
        with self.assertRaises(ValueError):admin.transfer_preview(self.root,self.source)
        cfg.unlink()
        (self.root/'tls-config.json').write_text('{}')
        with self.assertRaises(ValueError):admin.transfer_preview(self.root,self.source)
        self.assertFalse(self.live.exists())

    def test_wrong_schema_and_missing_file_rejected(self):
        with self.assertRaises(ValueError):admin.transfer_preview(self.root,self.source.with_name('absent.sqlite3'))
        with contextlib.closing(sqlite3.connect(self.source)) as conn:
            conn.execute('PRAGMA user_version=111')
        with self.assertRaises(ValueError):admin.transfer_preview(self.root,self.source)
        self.assertFalse(self.live.exists())

if __name__=='__main__':unittest.main()
