"""CRM sales integrity rules: read-only structural checks."""
import sqlite3,unittest
from crm_sales_integrity import valid_revision,chain

class SalesIntegrityRules(unittest.TestCase):
 def test_link_sequence(self):
  first=dict(revision=1,state='linked',opportunity_id=2,reason='Alta')
  self.assertTrue(valid_revision(None,first))
  self.assertFalse(valid_revision(None,{**first,'state':'revoked'}))
  self.assertFalse(valid_revision(first,{**first,'revision':2}))
  revoked={**first,'revision':2,'state':'revoked'}
  self.assertTrue(valid_revision(first,revoked))
  self.assertFalse(valid_revision(first,{**revoked,'opportunity_id':9}))
  self.assertTrue(valid_revision(revoked,{**first,'revision':3,'opportunity_id':9}))
 def test_chain_scope(self):
  with sqlite3.connect(':memory:') as c:
   c.row_factory=sqlite3.Row
   c.executescript("""
    CREATE TABLE contacts(id INTEGER,company_id INTEGER,kind TEXT);
    CREATE TABLE centers(id INTEGER,company_id INTEGER);
    CREATE TABLE documents(id INTEGER,company_id INTEGER,kind TEXT,contact_id INTEGER,center_id INTEGER,source_id INTEGER);
    INSERT INTO contacts VALUES(1,1,'cliente');
    INSERT INTO centers VALUES(1,1);
    INSERT INTO documents VALUES(1,1,'presupuesto',1,1,NULL),(2,1,'pedido',1,1,1);
   """)
   self.assertEqual([x['id'] for x in chain(c,1,1)],[1,2])
   self.assertIsNone(chain(c,2,1))
   c.execute("INSERT INTO documents VALUES(3,2,'albaran',1,1,2)")
   self.assertIsNone(chain(c,1,1))
