from contextlib import closing
import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import admin

class SupportReportTest(unittest.TestCase):
    def test_minimized_report_and_skipped_busy_audit(self):
        with tempfile.TemporaryDirectory(prefix='private-company-') as tmp:
            root=Path(tmp)
            (root/'data').mkdir()
            db=root/'data'/'erp.sqlite3'
            with closing(sqlite3.connect(db)) as c, c:
                c.execute('PRAGMA user_version=112')
                c.execute('CREATE TABLE private_data(name TEXT)')
                c.execute("INSERT INTO private_data VALUES('PRIVATE_CUSTOMER')")
            release=root/'releases'/'fixture'
            meta={'version':'0.11.0-beta.2','schema':112}
            license_result=subprocess.CompletedProcess([],0,json.dumps({'state':'not_yet_valid','license_id':'SECRET_LICENSE'}),'')
            audit=subprocess.CompletedProcess([],0,json.dumps({'environment_ok':True,'packages':[{'name':'example'}],'direct_mismatches':[],'pip_check_ok':True}),'')
            with patch.object(admin.deploy,'active',return_value=(release,meta)), \
                 patch.object(admin,'status',return_value={'occupied':False}), \
                 patch.object(admin,'probe',return_value=False), \
                 patch.object(admin,'command',return_value=['fixture']), \
                 patch.object(admin.subprocess,'run',return_value=license_result), \
                 patch.object(admin.deploy,'runtime_audit',return_value=audit) as runtime:
                report=admin.support_report(root)
                self.assertEqual(report['database_schema'],112)
                self.assertEqual(report['runtime']['packages'],1)
                self.assertEqual(report['license']['state'],'not_yet_valid')
                self.assertFalse(report['commercial_clearance'])
                serialized=json.dumps(report)
                for secret in (tmp,'PRIVATE_CUSTOMER','SECRET_LICENSE'):
                    self.assertNotIn(secret,serialized)
                runtime.assert_called_once_with(release)
                with patch.object(admin,'status',return_value={'occupied':True}):
                    runtime.reset_mock()
                    busy=admin.support_report(root)
                    runtime.assert_not_called()
                    self.assertIn('not_checked',[r['state'] for r in busy['checks'] if r['check']=='Dependencias'])

    def test_absent_installation_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            report=admin.support_report(Path(tmp))
            self.assertTrue(any(c['check']=='Instalación' and c['state']=='error' for c in report['checks']))
            self.assertNotIn(tmp,json.dumps(report))

if __name__=='__main__':unittest.main()
