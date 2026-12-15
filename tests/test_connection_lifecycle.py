"""Regression: successful and exceptional paths must close database handles."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
import app
import integrity_report

class ConnectionLifecycle(unittest.TestCase):
    def test_integrity_report_closes_read_connection(self):
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'erp.sqlite3'
            with patch.object(app,'DB',db):
                app.init()
            opened=[]
            original=sqlite3.connect
            def connect(*args,**kwargs):
                c=original(*args,**kwargs);opened.append(c);return c
            with patch.object(integrity_report.sqlite3,'connect',side_effect=connect):
                self.assertTrue(integrity_report.inspect(db)['ok'])
            self.assertEqual(len(opened),1)
            with self.assertRaises(sqlite3.ProgrammingError):
                opened[0].execute('SELECT 1')
            db.unlink()  # Windows rejects removal while a database handle remains.

    def test_integrity_report_closes_on_exception(self):
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'incomplete.sqlite3'
            with closing(sqlite3.connect(db)) as c,c:
                c.execute('CREATE TABLE unrelated(id INTEGER)')
            opened=[]
            original=sqlite3.connect
            def connect(*args,**kwargs):
                c=original(*args,**kwargs);opened.append(c);return c
            with patch.object(integrity_report.sqlite3,'connect',side_effect=connect):
                with self.assertRaises(sqlite3.OperationalError):integrity_report.inspect(db)
            self.assertEqual(len(opened),1)
            with self.assertRaises(sqlite3.ProgrammingError):
                opened[0].execute('SELECT 1')
            db.unlink()

    def test_app_db_closes_after_exception(self):
        with tempfile.TemporaryDirectory() as td:
            db=Path(td)/'erp.sqlite3'
            with patch.object(app,'DB',db):
                app.init()
                with self.assertRaises(ValueError):
                    with app.db() as c:
                        c.execute("INSERT INTO companies(name,tax_id,region) VALUES('Rollback','LAB','IGIC')")
                        raise ValueError('synthetic rollback')
                with self.assertRaises(sqlite3.ProgrammingError):c.execute('SELECT 1')
                with app.db() as check:
                    self.assertEqual(check.execute('SELECT COUNT(*) FROM companies').fetchone()[0],0)
            db.unlink()
if __name__=='__main__':unittest.main()
