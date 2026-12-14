"""API lab only: compare full response, not merely counts."""
import ast
import os
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode
import test_v03 as base
import lab_catalogue_search as lab
import paging

class CatalogueSearchLab(base.V03):
 def test_api_equivalence_and_fail_closed(self):
  lab._DISABLED.clear();self.addCleanup(lab._DISABLED.clear)
  tree=ast.parse(Path(paging.__file__).read_text(encoding='utf-8'))
  fun=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='products_page')
  sql={n.targets[0].id:ast.literal_eval(n.value) for n in ast.walk(fun) if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('join','searchable')}
  co=int(self.pa.rsplit('/',1)[1]);other=int(self.pb.rsplit('/',1)[1])
  def compare(params,expected=None,client=None,path=None):
   url=(path or self.pa)+'/products-page?'+urlencode(params)
   c=client or self.a
   with patch.dict(os.environ,{'ERP360_LAB_FTS5':'0'}):
    old=self.req(c,'GET',url)
   with patch.dict(os.environ,{'ERP360_LAB_FTS5':'1'}):
    new=self.req(c,'GET',url)
   self.assertEqual(old,new)
   if expected is not None:self.assertEqual(new['total'],expected)
   return new
  with base.erp.db() as c:
   c.executemany('INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,?,?,?,?)',[(co,'A1','Café especial',100,700),(co,'A2','Teclado común',100,700),(co,'A3','a'+chr(0)+'secreto',100,700),(other,'B1','Exclusivo otra empresa',100,700)])
   c.execute("INSERT INTO product_families(id,company_id,code,name) VALUES(101,?,'F','Familia inicial')",(co,))
   pid=c.execute("SELECT id FROM products WHERE company_id=? AND sku='A1'",(co,)).fetchone()[0]
   c.execute("INSERT INTO product_classifications(product_id,company_id,family_id,brand) VALUES(?,?,101,'Marca única')",(pid,co))
  compare({'q':'cafe'},1)
  with base.erp.db() as c:
   c.create_function('erp_fold',1,paging.fold,deterministic=True)
   c.execute('BEGIN IMMEDIATE');lab.install(c,sql['join'],sql['searchable'])
  with base.erp.db() as c:
   c.execute('BEGIN');self.assertEqual(lab.candidates(c,['cafe']),sorted([pid]+[r[0] for r in c.execute('SELECT id FROM lab_search_nul')]))
  for params,expected in [({'q':'CAFÉ'},1),({'q':'marca unica','local':'café'},1),({'q':'secreto'},1),({'q':'exclusivo'},0),({'q':'ca'},1),({'q':'café','page':999,'size':50},1),({'q':'inexistente'},0)]:
   compare(params,expected)
  compare({'q':'exclusivo'},1,self.b,self.pb)
  with patch.dict(os.environ,{'ERP360_LAB_FTS5':'1'}):
   self.req(self.b,'GET',self.pa+'/products-page?q=cafe',status=403)
  with base.erp.db() as c:
   c.execute("UPDATE products SET name='Ratón nuevo',active=0 WHERE id=?",(pid,))
  compare({'q':'raton','status':'archived'},1);compare({'q':'café'},0)
  with base.erp.db() as c:
   c.create_function('erp_fold',1,paging.fold,deterministic=True);c.execute('BEGIN IMMEDIATE')
   self.assertEqual(lab.synchronize(c,sql['join'],sql['searchable']),1)
  compare({'q':'raton'},1)
  with base.erp.db() as c:
   c.execute("UPDATE product_families SET name='Familia renovada' WHERE id=101")
  compare({'q':'familia renovada'},1);compare({'q':'familia inicial'},0)
  with base.erp.db() as c:
   c.create_function('erp_fold',1,paging.fold,deterministic=True);c.execute('BEGIN IMMEDIATE')
   self.assertEqual(lab.synchronize(c,sql['join'],sql['searchable']),0)
   lab.synchronize(c,sql['join'],sql['searchable'],full=True)
  compare({'q':'familia renovada'},1)
  with base.erp.db() as c:
   c.execute('DROP TRIGGER lab_search_products_update')
   c.execute("UPDATE products SET name='Sin trigger' WHERE id=?",(pid,))
  compare({'q':'sin trigger'},1);self.assertTrue(lab._DISABLED.is_set())
  with base.erp.db() as c:
   self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],112)
   self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
