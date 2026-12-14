"""Managed backup paths must not redirect copies or retention outside their directory."""
import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import deploy


class BackupDirectoryTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'installation'
        self.root.mkdir()
        self.outside=Path(tmp.name)/'outside'
        self.outside.mkdir()
        self.source=deploy.database(self.root)
        self.source.parent.mkdir()
        with contextlib.closing(sqlite3.connect(self.source)) as conn:
            conn.execute('PRAGMA user_version=112')
            conn.execute('CREATE TABLE demo(x)')
            conn.execute('INSERT INTO demo VALUES(42)')
            conn.commit()
        self.policy={'interval_hours':24,'keep':2}
        self.meta={'schema':112}

    def link(self,path,target):
        try:
            path.symlink_to(target,target_is_directory=True)
        except (OSError,NotImplementedError):
            self.skipTest('Directory symlinks unavailable on this host')

    def test_redirected_parent_rejected_by_both_backup_modes(self):
        folder=self.root/'backups'
        self.link(folder,self.outside)
        marker=self.outside/'auto-20200101T000000Z-000000.sqlite3'
        marker.write_bytes(b'preserve')
        with patch.object(deploy,'snapshot') as snapshot:
            with self.assertRaises(RuntimeError):
                deploy.backup(self.root)
            with self.assertRaises(RuntimeError):
                deploy.backup_due(self.root,self.root,self.meta,self.policy)
            snapshot.assert_not_called()
        self.assertEqual(list(self.outside.iterdir()),[marker])
        self.assertEqual(marker.read_bytes(),b'preserve')

    def test_redirected_automatic_child_rejected(self):
        parent=self.root/'backups'
        parent.mkdir()
        self.link(parent/'automatic',self.outside)
        with patch.object(deploy,'snapshot') as snapshot:
            with self.assertRaises(RuntimeError):
                deploy.backup_due(self.root,self.root,self.meta,self.policy)
            snapshot.assert_not_called()
        self.assertEqual(list(self.outside.iterdir()),[])

    def test_dangling_parent_not_created(self):
        missing=self.outside/'missing'
        self.link(self.root/'backups',missing)
        with self.assertRaises(RuntimeError):
            deploy.backup(self.root)
        self.assertFalse(missing.exists())

    def test_regular_directories_and_manual_snapshot(self):
        target=deploy.checked_backup_folder(self.root,automatic=True)
        self.assertEqual(target,self.root/'backups'/'automatic')
        copy=deploy.backup(self.root)
        with contextlib.closing(sqlite3.connect(copy)) as conn:
            self.assertEqual(conn.execute('SELECT x FROM demo').fetchone()[0],42)

    def test_non_directory_rejected(self):
        (self.root/'backups').write_text('preserve',encoding='utf-8')
        with self.assertRaises(RuntimeError):
            deploy.backup(self.root)
        self.assertEqual((self.root/'backups').read_text(encoding='utf-8'),'preserve')


if __name__=='__main__':
    unittest.main()
