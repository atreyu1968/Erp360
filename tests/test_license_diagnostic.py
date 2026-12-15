from contextlib import closing
import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import app
import deploy
import license_store as s

class LicenseDiagnosticTest(unittest.TestCase):
    def test_inventory_read_only_and_advisory_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertEqual(s.usage(root)['database'],'not_initialized')
            self.assertFalse(deploy.database(root).exists())
            with patch.object(app,'DB',deploy.database(root)):
                app.init()
                with app.db() as c:
                    a=c.execute("INSERT INTO companies(name,tax_id,region) VALUES('A','A','IGIC')").lastrowid
                    b=c.execute("INSERT INTO companies(name,tax_id,region) VALUES('B','B','IVA')").lastrowid
                    u=c.execute("INSERT INTO users(email,password) VALUES('one@example.org','test')").lastrowid
                    c.executemany("INSERT INTO memberships(user_id,company_id,role) VALUES(?,?,'admin')",[(u,a),(u,b)])
                    c.execute("INSERT INTO centers(company_id,code,name) VALUES(?,'C','Centro')",(a,))
                    c.execute("INSERT INTO centers(company_id,code,name,active) VALUES(?,'D','Inactivo',0)",(b,))
            (root/'server-config.json').write_text('{"host":"0.0.0.0","port":8000}')
            with patch.object(s,'status',return_value={'state':'valid','edition':'desktop','enforced':False}):
                report=s.diagnostic(root,dt.date(2026,1,1))
            self.assertEqual(report['usage'],{'database':'available','companies':2,'centers':1,'company_users':1,'memberships':2})
            self.assertEqual(report['configured_network'],'lan')
            self.assertTrue(report['notices'])
            self.assertFalse(report['limits_defined'])
            self.assertFalse(report['enforced'])
            self.assertEqual(s.diagnostic(root)['license']['state'],'no_trust')
            with closing(sqlite3.connect(deploy.database(root))) as c, c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM memberships').fetchone()[0],2)

if __name__=='__main__':unittest.main()
