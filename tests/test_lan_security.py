"""LAN protection must hold at both administration and actual launch boundaries."""
import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import admin
import deploy

class LanSecurityTest(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root=Path(temporary.name).resolve()

    def initialize(self):
        db=deploy.database(self.root)
        db.parent.mkdir(exist_ok=True)
        with contextlib.closing(sqlite3.connect(db)) as c:
            c.executescript('PRAGMA user_version=112; CREATE TABLE users(platform INTEGER); CREATE TABLE companies(name TEXT); CREATE TABLE centers(active INTEGER); INSERT INTO users VALUES(1); INSERT INTO companies VALUES("Fixture");')
            c.commit()

    def test_direct_start_rejects_plaintext_even_with_secure_cookie(self):
        with patch.object(deploy,'active') as active, patch.object(deploy.subprocess,'run') as launch:
            for host in ('0.0.0.0','192.0.2.10','::'):
                for secure in (False,True):
                    with self.assertRaisesRegex(ValueError,'HTTPS directo'):
                        deploy.start(self.root,host,8000,secure)
            active.assert_not_called()
            launch.assert_not_called()

    def test_direct_start_requires_setup_and_nonportable_installation(self):
        tls=['--ssl-certfile','fixture.pem','--ssl-keyfile','fixture-key.pem']
        with patch.object(deploy,'tls_pair',return_value=tls), \
             patch.object(deploy,'active',return_value=(self.root,{'version':'fixture','schema':112})), \
             patch.object(deploy,'verify'), patch.object(deploy,'py',return_value=self.root/'python'), \
             patch.object(deploy,'env_for',return_value={}) as env, \
             patch.object(deploy.subprocess,'run') as launch:
            with self.assertRaises(RuntimeError):deploy.start(self.root,'0.0.0.0',8000,False)
            self.initialize()
            with contextlib.closing(sqlite3.connect(deploy.database(self.root))) as c:
                c.execute('DELETE FROM companies');c.commit()
            with self.assertRaises(RuntimeError):deploy.start(self.root,'0.0.0.0',8000,False)
            with contextlib.closing(sqlite3.connect(deploy.database(self.root))) as c:
                c.execute('INSERT INTO companies VALUES("Fixture")');c.commit()
            marker=self.root/'portable.json';marker.touch()
            with self.assertRaises(ValueError):deploy.start(self.root,'0.0.0.0',8000,False)
            launch.assert_not_called()
            marker.unlink()
            deploy.start(self.root,'0.0.0.0',8000,False)
            launch.assert_called_once()
            env.assert_called_once_with(deploy.database(self.root),True)
            self.assertEqual(launch.call_args.args[0][-4:],tls)

    def test_standard_configuration_cannot_bypass_wizard_or_disable_lan_tls(self):
        with patch.object(deploy,'active',return_value=(self.root,{})):
            admin.save_network(self.root,'127.0.0.1',8000)
            config=self.root/'server-config.json'
            original=config.read_bytes()
            with self.assertRaises(ValueError):admin.save_network(self.root,'0.0.0.0',8001)
            self.initialize()
            with self.assertRaises(ValueError):admin.save_network(self.root,'0.0.0.0',8001)
            self.assertEqual(config.read_bytes(),original)
            tls=self.root/'tls-config.json'
            deploy.write_json(tls,{'certificate':str(self.root/'fixture.pem'),'key':str(self.root/'fixture-key.pem'),'hostname':'localhost','ca':''})
            with patch.object(admin,'tls_args',return_value=['fixture']),patch.object(admin.ssl,'create_default_context'):
                admin.save_network(self.root,'0.0.0.0',8001)
            previous=tls.read_bytes()
            with self.assertRaises(ValueError):admin.save_tls(self.root,'','','')
            self.assertEqual(tls.read_bytes(),previous)
            self.assertEqual(admin.network(self.root)['host'],'0.0.0.0')
            admin.save_network(self.root,'127.0.0.1',8000)
            admin.save_tls(self.root,'','','')
            self.assertFalse(tls.exists())

if __name__=='__main__':unittest.main()
