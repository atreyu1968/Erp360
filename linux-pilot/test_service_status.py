import unittest
from types import SimpleNamespace
import runpy
from pathlib import Path
status=runpy.run_path(str(Path(__file__).with_name("service-status.py")))["status"]
class Status(unittest.TestCase):
    def test_running(self):
        r=status(lambda *a,**k:SimpleNamespace(returncode=0,stdout="LoadState=loaded\nActiveState=active\nSubState=running\nMainPID=42\n"))
        self.assertTrue(r["available"])
        self.assertEqual(r["pid"],42)
        self.assertFalse(r["http_verified"])
    def test_unavailable(self):
        self.assertFalse(status(lambda *a,**k:SimpleNamespace(returncode=1))["available"])
