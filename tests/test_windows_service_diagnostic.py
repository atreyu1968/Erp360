import tempfile
import unittest
from pathlib import Path
from windows_service import configuration_checks,service_name

class ServiceConfigurationTest(unittest.TestCase):
    def test_account_command_and_task_separate_from_acl(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            executable=root/'ERP360Service.exe';executable.touch()
            interpreter=root/'python.exe';interpreter.touch()
            args=[str(executable),service_name(root),str(root),str(interpreter)]
            values={'ObjectName':r'NT AUTHORITY\LocalService','Start':2,'DelayedAutoStart':1}
            report=configuration_checks(root,values,args,'stopped',None)
            self.assertTrue(report['configuration_matches'])
            self.assertIsNone(report['logon_task_present'])
            self.assertTrue(report['acl_review_required'])
            self.assertFalse(report['http_health_verified'])
            self.assertFalse(report['commercial_clearance'])
            self.assertFalse(configuration_checks(root,{**values,'ObjectName':'LocalSystem'},args,'running')['configuration_matches'])
            self.assertFalse(configuration_checks(root,{**values,'Start':3},args,'stopped')['configuration_matches'])
            self.assertFalse(configuration_checks(root,values,args+['extra'],'running')['expected_command'])
            interpreter.unlink()
            self.assertFalse(configuration_checks(root,values,args,'running')['configuration_matches'])
            self.assertTrue(configuration_checks(root,values,args,'running',True)['logon_task_present'])

if __name__=='__main__':unittest.main()
