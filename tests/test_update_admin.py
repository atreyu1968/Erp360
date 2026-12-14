import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import admin
import deploy
import test_update_store as fixtures


class UpdateAdminTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.UpdateStoreTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.root=self.f.root
        self.release=self.root/'releases'/'fixture'
        self.flag=self.root/admin.UPDATE_UI_FLAG
        self.script=self.release/'update_ui.py'

    def enable(self):
        self.flag.write_bytes(admin.UPDATE_UI_FLAG_BYTES)
        self.script.write_text(
            "import json,sys\nfrom pathlib import Path\n"
            "def main():\n"
            "    print(json.dumps({'module':str(Path(__file__)), 'arguments':sys.argv[1:]}))\n"
            "    return 0\n",encoding='utf-8')

    def test_default_hidden_and_rejected(self):
        self.assertFalse(admin.update_ui_enabled(self.root))
        with self.assertRaises(ValueError):
            admin.command(self.root,'update-center-lab')
        self.assertFalse(self.flag.exists())

    def test_exact_indicator_only(self):
        for raw in (b'{}',b'{"synthetic_only":false}',admin.UPDATE_UI_FLAG_BYTES+b'\n',b'x'*100000):
            self.flag.write_bytes(raw)
            self.assertFalse(admin.update_ui_enabled(self.root))
        self.enable()
        self.assertTrue(admin.update_ui_enabled(self.root))

    def test_fixed_command_uses_installed_release(self):
        self.enable()
        cmd=admin.command(self.root,'update-center-lab')
        self.assertEqual(cmd[0],str(deploy.py(self.release)))
        self.assertEqual(cmd[1:3],['-I','-c'])
        self.assertEqual(cmd[-3:],[str(self.release),'--target',str(self.root)])
        with self.assertRaises(ValueError):
            admin.command(self.root,'update-center-lab','--other')
        with self.assertRaises(ValueError):
            admin.command(self.root,'install-update')

    def test_bootstrap_imports_only_expected_release_in_subprocess(self):
        self.enable()
        # Real Python subprocess with a harmless stub to verify the launcher contract.
        # The real GUI and engines are covered by test_update_ui.
        foreign=self.root/'update_ui.py'
        foreign.write_text("raise RuntimeError('wrong module')\n",encoding='utf-8')
        with patch.object(deploy,'py',return_value=Path(sys.executable)):
            cmd=admin.command(self.root,'update-center-lab')
        result=subprocess.run(cmd,cwd=self.root,env={**os.environ,'PYTHONPATH':str(self.root)},
                              capture_output=True,text=True,timeout=20,check=True)
        actual=json.loads(result.stdout)
        self.assertEqual(Path(actual['module']),self.script)
        self.assertEqual(actual['arguments'],['--target',str(self.root)])

    def test_busy_or_incomplete_installation_rejected(self):
        self.enable()
        with deploy.locked(self.root):
            with self.assertRaises(RuntimeError):
                admin.command(self.root,'update-center-lab')
        (self.root/deploy.INSTALL_PENDING).write_text('{}')
        with self.assertRaises(RuntimeError):
            admin.command(self.root,'update-center-lab')

    def test_missing_ui_module_rejected(self):
        self.enable()
        self.script.unlink()
        with self.assertRaises(FileNotFoundError):
            admin.command(self.root,'update-center-lab')

    def test_linked_indicator_rejected(self):
        target=self.root/'external.json'
        target.write_bytes(admin.UPDATE_UI_FLAG_BYTES)
        try:
            self.flag.symlink_to(target)
        except OSError:
            self.skipTest('Host cannot create symlinks')
        self.assertFalse(admin.update_ui_enabled(self.root))
        with self.assertRaises(ValueError):
            admin.command(self.root,'update-center-lab')

    def test_linked_ui_module_rejected(self):
        self.enable()
        other=self.root/'other.py'
        self.script.rename(other)
        try:
            self.script.symlink_to(other)
        except OSError:
            self.skipTest('Host cannot create symlinks')
        with self.assertRaises(ValueError):
            admin.command(self.root,'update-center-lab')


if __name__=='__main__':
    unittest.main()
