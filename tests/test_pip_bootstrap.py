import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import venv
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
import pip_bootstrap as p

class BootstrapTests(unittest.TestCase):
    def test_absent_offline_no_network(self):
        with tempfile.TemporaryDirectory() as d,patch.object(p.urllib.request,'urlopen') as net:
            with self.assertRaises(FileNotFoundError):p.obtain(pathlib.Path(d),False)
            net.assert_not_called()
    def test_tampered_wheel_no_network_or_execution(self):
        with tempfile.TemporaryDirectory() as d,patch.object(p.urllib.request,'urlopen') as net,patch.object(p.subprocess,'run') as run:
            f=pathlib.Path(d)/p.FILENAME;f.write_bytes(b'wrong')
            with self.assertRaises(ValueError):p.obtain(pathlib.Path(d),True)
            with self.assertRaises(ValueError):p.install(f)
            net.assert_not_called();run.assert_not_called()

if __name__=='__main__':unittest.main()
