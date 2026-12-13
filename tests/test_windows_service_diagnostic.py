import tempfile
import unittest
from pathlib import Path
from windows_service import configuration_checks,service_name,wait_state,require_task_review,manage_service
from unittest.mock import patch
import windows_service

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

    def test_wait_state_and_timeout(self):
        ticks=[0]
        def clock():return ticks[0]
        def pause(seconds):ticks[0]+=seconds
        states=iter(['stop_pending','stop_pending','stopped'])
        wait_state('fixture','stopped',10,query=lambda _:next(states),clock=clock,pause=pause)
        self.assertEqual(ticks[0],2)
        with self.assertRaises(TimeoutError):
            wait_state('fixture','stopped',2,query=lambda _:'stop_pending',clock=clock,pause=pause)
        with self.assertRaises(RuntimeError):
            wait_state('fixture','running',10,query=lambda _:'stopped',clock=clock,pause=pause)

    def test_task_review_and_no_unsafe_removal(self):
        with patch.object(windows_service,'logon_task_present',return_value=True):
            with self.assertRaises(RuntimeError):require_task_review(Path('.'),True)
        with patch.object(windows_service,'logon_task_present',return_value=None):
            with self.assertRaises(RuntimeError):require_task_review(Path('.'),False)
            require_task_review(Path('.'),True)
        with patch.object(windows_service,'scm_state',return_value='running'), \
             patch.object(windows_service.subprocess,'run') as run:
            with self.assertRaises(RuntimeError):manage_service(Path('.'),'remove',Path('python.exe'))
            run.assert_not_called()
        with patch.object(windows_service,'scm_state',return_value='stopped'), \
             patch.object(windows_service,'diagnose',return_value={'configuration_matches':False}), \
             patch.object(windows_service.subprocess,'run') as run:
            with self.assertRaises(RuntimeError):manage_service(Path('.'),'start',Path('python.exe'))
            run.assert_not_called()

    def test_stop_waits_for_scm_and_lock(self):
        with patch.object(windows_service,'scm_state',return_value='running'), \
             patch.object(windows_service.subprocess,'run') as run, \
             patch.object(windows_service,'wait_state') as wait, \
             patch.object(windows_service,'wait_unlocked') as unlock:
            root=Path('.').resolve()
            manage_service(root,'stop',Path('python.exe'))
            run.assert_called_once_with(['sc.exe','stop',service_name(root)],check=True,timeout=60)
            wait.assert_called_once_with(service_name(root),'stopped',480)
            unlock.assert_called_once_with(root)

if __name__=='__main__':unittest.main()
