"""Recovery destinations must be new regular files, never symbolic links."""
import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import deploy

class RecoveryDestinationTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.source=self.root/'source.sqlite3'
        with contextlib.closing(sqlite3.connect(self.source)) as c:
            c.execute('PRAGMA user_version=112')
            c.execute('CREATE TABLE demo(x)')
            c.execute('INSERT INTO demo VALUES(42)')
            c.commit()
        self.original=self.source.read_bytes()
        active=patch.object(deploy,'active',return_value=(self.root,{'schema':112}))
        interpreter=patch.object(deploy,'py',return_value=self.root/'python')
        commands=patch.object(deploy.subprocess,'run')
        self.addCleanup(active.stop);active.start()
        self.addCleanup(interpreter.stop);interpreter.start()
        self.addCleanup(commands.stop);self.commands=commands.start()

    def test_dangling_and_existing_symbolic_links(self):
        missing=self.root/'missing.sqlite3'
        link=self.root/'recovery.sqlite3'
        try:link.symlink_to(missing)
        except (OSError,NotImplementedError):self.skipTest('Symbolic links unavailable on this host')
        with self.assertRaises(RuntimeError):deploy.recover(self.root,self.source,link)
        self.assertFalse(missing.exists())
        self.assertTrue(link.is_symlink())
        link.unlink()
        link.symlink_to(self.source)
        with self.assertRaises(RuntimeError):deploy.recover(self.root,self.source,link)
        self.assertEqual(self.source.read_bytes(),self.original)
        self.commands.assert_not_called()

    def test_new_regular_destination_and_no_overwrite(self):
        output=self.root/'new.sqlite3'
        self.assertEqual(deploy.recover(self.root,self.source,output),output)
        with contextlib.closing(sqlite3.connect(output)) as c:
            self.assertEqual(c.execute('SELECT x FROM demo').fetchone()[0],42)
        self.assertEqual(self.commands.call_count,2)
        original=output.read_bytes()
        with self.assertRaises(RuntimeError):deploy.recover(self.root,self.source,output)
        self.assertEqual(output.read_bytes(),original)
        self.assertEqual(self.source.read_bytes(),self.original)
        self.assertEqual(self.commands.call_count,2)

if __name__=='__main__':unittest.main()
