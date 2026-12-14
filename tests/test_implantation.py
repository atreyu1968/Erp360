import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import admin

class ImplantationTest(unittest.TestCase):
    def test_setup_indicators_and_network_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            self.assertFalse(any(admin.initial_setup_status(root).values()))
            (root/'data').mkdir()
            db=root/'data'/'erp.sqlite3'
            with admin.contextlib.closing(sqlite3.connect(db)) as c:
                c.executescript('CREATE TABLE users(platform INTEGER); CREATE TABLE companies(name TEXT); CREATE TABLE centers(active INTEGER);')
                c.execute('INSERT INTO users VALUES(0)')
                c.commit()
            self.assertFalse(admin.initial_setup_status(root)['administrator_exists'])
            with patch.object(admin.deploy,'active',return_value=(root,{})):
                admin.apply_implantation_network(root,'desktop',8123)
                original=(root/'server-config.json').read_bytes()
                with self.assertRaises(ValueError):admin.apply_implantation_network(root,'server',8124)
                self.assertEqual((root/'server-config.json').read_bytes(),original)
                with admin.contextlib.closing(sqlite3.connect(db)) as c:
                    c.executescript("INSERT INTO users VALUES(1); INSERT INTO companies VALUES('PRIVATE'); INSERT INTO centers VALUES(1);")
                self.assertTrue(all(admin.initial_setup_status(root).values()))
                with self.assertRaises(ValueError):admin.apply_implantation_network(root,'server',8124)
                self.assertEqual((root/'server-config.json').read_bytes(),original)
                with patch.object(admin,'tls_config',return_value={'ca':''}), patch.object(admin,'tls_args',return_value=[]), patch.object(admin.ssl,'create_default_context'):
                    admin.apply_implantation_network(root,'server',8124)
                    self.assertEqual(admin.network(root),{'host':'0.0.0.0','port':8124})
                    (root/'portable.json').touch()
                    with self.assertRaises(ValueError):admin.apply_implantation_network(root,'server',8125)
                with self.assertRaises(ValueError):admin.apply_implantation_network(root,'desktop',65536)
                admin.apply_implantation_backup(root,24,14)
                self.assertEqual(admin.deploy.policy(root),{'interval_hours':24,'keep':14})
                with self.assertRaises(ValueError):admin.apply_implantation_backup(root,24,1)
                self.assertEqual(admin.deploy.policy(root),{'interval_hours':24,'keep':14})
                with admin.deploy.locked(root):
                    with self.assertRaises(RuntimeError):admin.apply_implantation_network(root,'desktop',8000)
            self.assertNotIn('PRIVATE',json.dumps(admin.initial_setup_status(root)))

if __name__=='__main__':unittest.main()
