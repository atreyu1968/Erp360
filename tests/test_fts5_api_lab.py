"""API lab only: compare full response, not merely counts."""
import os
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib.parse import urlencode
import test_v03 as base
import lab_catalogue_search as lab
import paging

class CatalogueSearchLab(base.V03):
 def test_api_equivalence_and_fail_closed(self):
  lab._DISABLED.clear();self.addCleanup(lab._DISABLED.clear)
  sql={'join':paging.CATALOGUE_JOIN,'searchable':paging.CATALOGUE_BODY}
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

 def test_worker_lifecycle_and_concurrent_api(self):
  lab._DISABLED.clear();self.addCleanup(lab._DISABLED.clear)
  co=int(self.pa.rsplit('/',1)[1])
  with base.erp.db() as c:
   c.create_function('erp_fold',1,paging.fold,deterministic=True)
   c.execute('BEGIN IMMEDIATE')
   lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
  worker=lab.SyncWorker(base.erp.DB,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY,paging.fold,interval=0.02,limit=8)
  self.addCleanup(worker.stop)
  def wait_for(pred):
   end=time.monotonic()+10
   while time.monotonic()<end:
    if pred():return
    if worker.error:self.fail('worker failed')
    time.sleep(.02)
   self.fail('worker timeout')
  def dirty():
   with base.erp.db() as c:return c.execute('SELECT COUNT(*) FROM lab_search_dirty').fetchone()[0]
  with base.erp.db() as c:
   c.execute("INSERT INTO products(company_id,sku,name,price,tax) VALUES(?, 'PENDING','Pendiente prueba',100,700)",(co,))
  # Hold an external writer while a committed queue item is visible.
  with base.erp.db() as c:
   c.execute('BEGIN IMMEDIATE')
   worker.start()
   wait_for(lambda:worker.busy>0)
  wait_for(lambda:dirty()==0)
  # Each request uses a fresh SQLite connection. Client contexts are explicitly closed.
  def activity(n):
   from fastapi.testclient import TestClient
   from contextlib import closing
   with closing(TestClient(base.erp.app,headers=base.H)) as client:
    self.req(client,'POST','/api/login',dict(email='a@example.org',password=base.PW))
    for j in range(10):
     key=f'LAB-{n:02}-{j:02}'
     self.req(client,'POST',self.pa+'/products',dict(sku=key,name=key,price='1',tax='7'))
     result=self.req(client,'GET',self.pa+'/products-page?q='+key)
     self.assertEqual(result['total'],1)
  with patch.dict(os.environ,{'ERP360_LAB_FTS5':'1'}):
   with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(activity,range(4)))
   wait_for(lambda:dirty()==0)
   self.assertEqual(self.req(self.a,'GET',self.pa+'/products-page?q=LAB-')['total'],40)
   self.assertEqual(self.req(self.b,'GET',self.pb+'/products-page?q=LAB-')['total'],0)
  self.assertGreaterEqual(worker.processed,41)
  with base.erp.db() as c:
   c.execute("INSERT INTO product_families(id,company_id,code,name) VALUES(101,?,'F','Familia nueva')",(co,))
   c.execute("UPDATE products SET name='Cambio pendiente' WHERE company_id=? AND sku='PENDING'",(co,))
  time.sleep(.15)
  self.assertEqual(dirty(),1)
  with patch.dict(os.environ,{'ERP360_LAB_FTS5':'1'}):
   self.assertEqual(self.req(self.a,'GET',self.pa+'/products-page?q=Cambio%20pendiente')['total'],1)
  worker.stop();self.assertFalse(worker.thread.is_alive());self.assertFalse(worker.error)
  with base.erp.db() as c:
   self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
   c.execute("INSERT INTO lab_search_fts(lab_search_fts) VALUES('integrity-check')")

 def test_content_audit_detects_logical_loss_and_preserves_pending(self):
  lab._DISABLED.clear();self.addCleanup(lab._DISABLED.clear)
  co=int(self.pa.rsplit('/',1)[1])
  def audit():
   with base.erp.db() as c:
    c.create_function('erp_fold',1,paging.fold,deterministic=True)
    c.execute('BEGIN')
    return lab.audit_catalogue(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
  with base.erp.db() as c:
   ids=[]
   for sku,name in [('AUD-A','Artículo íntegro'),('AUD-B','Texto'+chr(0)+'oculto'),('AUD-C','Texto anterior'),('AUD-D','Otro artículo')]:
    ids.append(c.execute('INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,?,?,?,?)',(co,sku,name,100,700)).lastrowid)
   c.create_function('erp_fold',1,paging.fold,deterministic=True)
   lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
  self.assertEqual(audit()['status'],'ok')
  with base.erp.db() as c:
   c.execute("UPDATE products SET name='Texto pendiente' WHERE id=?",(ids[2],))
  result=audit();self.assertEqual(result['status'],'ok');self.assertEqual(result['dirty'],1)
  self.assertFalse(lab._DISABLED.is_set())
  # Valid FTS SQL mutations can silently omit business records while internal
  # FTS integrity still passes. Only synthetic fixture data is touched.
  with base.erp.db() as c:
   c.execute('DELETE FROM lab_search_fts WHERE rowid=?',(ids[0],))
   c.execute("UPDATE lab_search_fts SET body='texto equivocado' WHERE rowid=?",(ids[3],))
   c.execute("INSERT INTO lab_search_fts(rowid,body) VALUES(999999,'huérfano')")
   c.execute('DELETE FROM lab_search_nul WHERE id=?',(ids[1],))
   c.execute('INSERT INTO lab_search_nul(id) VALUES(?)',(ids[3],))
  with base.erp.db() as c:
   self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok')
   c.execute("INSERT INTO lab_search_fts(lab_search_fts) VALUES('integrity-check')")
  result=audit()
  self.assertEqual(result,dict(status='inconsistent',checked=True,dirty=1,missing_or_stale=2,orphan=1,nul_missing=1,nul_extra=1))
  self.assertTrue(lab._DISABLED.is_set())
  with patch.dict(os.environ,{'ERP360_LAB_FTS5':'1'}):
   self.assertEqual(self.req(self.a,'GET',self.pa+'/products-page?q=integro')['total'],1)
   self.assertEqual(self.req(self.a,'GET',self.pa+'/products-page?q=oculto')['total'],1)
  with base.erp.db() as c:
   c.create_function('erp_fold',1,paging.fold,deterministic=True)
   c.execute('BEGIN IMMEDIATE');lab.synchronize(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY,full=True)
  self.assertEqual(audit()['status'],'ok')
  self.assertTrue(lab._DISABLED.is_set(),'repair must not silently re-enable acceleration')
  with base.erp.db() as c:
   c.execute("INSERT INTO product_families(id,company_id,code,name) VALUES(101,?,'F','Familia nueva')",(co,))
  self.assertEqual(audit()['status'],'rebuild_required')

 def test_startup_preflight_lifecycle(self):
  from fastapi.testclient import TestClient
  lab._DISABLED.clear();self.addCleanup(lab._DISABLED.clear)
  co=int(self.pa.rsplit('/',1)[1])
  flags={'ERP360_LAB_FTS5':'1','ERP360_LAB_FTS5_SYNC':'1'}
  with base.erp.db() as c:
   pid=c.execute("INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,'START','Arranque correcto',100,700)",(co,)).lastrowid
  with patch.dict(os.environ,flags):
   with TestClient(base.erp.app,headers=base.H):
    self.assertEqual(base.erp.app.state.lab_search_preflight['status'],'not_installed')
    self.assertIsNone(base.erp.app.state.lab_search_worker)
    self.assertTrue(lab._DISABLED.is_set())
  # Explicit test-only simulation of a fresh process, not a production reset.
  lab._DISABLED.clear()
  with base.erp.db() as c:
   c.create_function('erp_fold',1,paging.fold,deterministic=True)
   c.execute('BEGIN IMMEDIATE');lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
  with patch.dict(os.environ,flags):
   with TestClient(base.erp.app,headers=base.H):
    result=base.erp.app.state.lab_search_preflight
    self.assertEqual(result['status'],'ok')
    self.assertTrue(result['fts_integrity'])
    worker=base.erp.app.state.lab_search_worker
    self.assertTrue(worker.thread.is_alive())
   self.assertFalse(worker.thread.is_alive())
  with base.erp.db() as c:
   c.execute('DELETE FROM lab_search_fts WHERE rowid=?',(pid,))
  with patch.dict(os.environ,flags):
   with TestClient(base.erp.app,headers=base.H):
    self.assertEqual(base.erp.app.state.lab_search_preflight['status'],'inconsistent')
    self.assertIsNone(base.erp.app.state.lab_search_worker)
    self.assertTrue(lab._DISABLED.is_set())
    self.assertEqual(self.req(self.a,'GET',self.pa+'/products-page?q=arranque')['total'],1)
  # A restart of the ASGI lifespan alone is not permitted to clear the latch.
  with patch.dict(os.environ,flags):
   with TestClient(base.erp.app,headers=base.H):
    self.assertEqual(base.erp.app.state.lab_search_preflight['status'],'latched')

 def test_periodic_read_only_audit_detects_loss(self):
  lab._DISABLED.clear();self.addCleanup(lab._DISABLED.clear)
  co=int(self.pa.rsplit('/',1)[1])
  with base.erp.db() as c:
   pid=c.execute("INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,'PER','Control periódico',100,700)",(co,)).lastrowid
   c.create_function('erp_fold',1,paging.fold,deterministic=True)
   lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
  worker=lab.SyncWorker(base.erp.DB,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY,paging.fold,interval=.02,audit_interval=.1)
  self.addCleanup(worker.stop)
  with base.erp.db() as c:
   c.execute('BEGIN IMMEDIATE')
   self.assertEqual(worker.periodic_check()['status'],'ok')
  worker.start()
  def wait_for(pred):
   end=time.monotonic()+10
   while time.monotonic()<end:
    if pred():return
    time.sleep(.02)
   self.fail('audit timeout')
  wait_for(lambda:worker.audits>=2)
  self.assertEqual(worker.last_audit['status'],'ok')
  with base.erp.db() as c:
   c.execute('DELETE FROM lab_search_fts WHERE rowid=?',(pid,))
  wait_for(lambda:worker.error)
  worker.stop()
  self.assertEqual(worker.last_audit['status'],'inconsistent')
  self.assertTrue(lab._DISABLED.is_set())
  with patch.dict(os.environ,{'ERP360_LAB_FTS5':'1'}):
   self.assertEqual(self.req(self.a,'GET',self.pa+'/products-page?q=periodico')['total'],1)

 def test_maintenance_candidate_is_separate_and_preserves_business(self):
  from pathlib import Path
  from lab import fts5_maintenance as maintenance
  lab._DISABLED.clear();self.addCleanup(lab._DISABLED.clear)
  root=Path(self.tmp.name)
  co=int(self.pa.rsplit('/',1)[1])
  with base.erp.db() as c:
   pid=c.execute("INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,'COPY','Copia original',100,700)",(co,)).lastrowid
  with base.erp.db() as c:
   c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
  original=maintenance.digest(base.erp.DB)
  out=root/'index-candidate'
  result=maintenance.prepare(base.erp.DB,out,'create')
  self.assertFalse(result['production_ready'])
  self.assertEqual(maintenance.digest(base.erp.DB),original)
  self.assertEqual(result['audit']['status'],'ok')
  self.assertEqual(result['sha256'],maintenance.digest(out/'candidate.sqlite3'))
  with self.assertRaises(FileExistsError):
   maintenance.prepare(base.erp.DB,out,'create')
  with base.erp.db() as c:
   self.assertIsNone(c.execute("SELECT 1 FROM sqlite_master WHERE name='lab_search_fts'").fetchone())
  with maintenance.connect(out/'candidate.sqlite3') as c:
   c.execute('DELETE FROM lab_search_fts WHERE rowid=?',(pid,))
  damaged=maintenance.digest(out/'candidate.sqlite3')
  repaired=root/'repair-candidate'
  second=maintenance.prepare(out/'candidate.sqlite3',repaired,'rebuild')
  self.assertEqual(second['business_fingerprint'],result['business_fingerprint'])
  self.assertEqual(maintenance.digest(out/'candidate.sqlite3'),damaged)
  with maintenance.connect(repaired/'candidate.sqlite3',readonly=True) as c:
   self.assertEqual(c.execute("SELECT rowid FROM lab_search_fts WHERE lab_search_fts MATCH 'original'").fetchall(),[(pid,)])
  # Reject rebuild if the source lacks index metadata; no partial candidate.
  rejected=root/'reject-candidate'
  with self.assertRaises(Exception):
   maintenance.prepare(base.erp.DB,rejected,'rebuild')
  self.assertFalse(rejected.exists())
  self.assertEqual(maintenance.digest(base.erp.DB),original)

 def test_admin_index_snapshot_read_only_and_bounded(self):
  import admin
  from lab import fts5_maintenance as maintenance
  from pathlib import Path
  co=int(self.pa.rsplit('/',1)[1])
  self.assertEqual(admin.lab_index_snapshot(Path(self.tmp.name)/'missing.sqlite3')['status'],'unavailable')
  self.assertEqual(admin.lab_index_snapshot(base.erp.DB)['status'],'not_installed')
  with base.erp.db() as c:
   c.create_function('erp_fold',1,paging.fold,deterministic=True)
   c.execute('BEGIN IMMEDIATE');lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
   c.executemany('INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,?,?,?,?)',[(co,'ADMIN-%d'%i,'Artículo',100,700) for i in range(520)])
  with base.erp.db() as c:c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
  before=maintenance.digest(base.erp.DB)
  result=admin.lab_index_snapshot(base.erp.DB)
  self.assertEqual(result['status'],'metadata_present')
  self.assertEqual(result['pending_at_most_513'],513)
  self.assertEqual(result['present_trigger_names'],12)
  self.assertEqual(result['runtime_state'],'not_observed')
  self.assertEqual(result['integrity'],'not_checked')
  self.assertEqual(maintenance.digest(base.erp.DB),before)
  with base.erp.db() as c:
   c.execute('UPDATE lab_search_state SET rebuild=1 WHERE id=1')
  self.assertEqual(admin.lab_index_snapshot(base.erp.DB)['status'],'rebuild_required')
  with base.erp.db() as c:c.execute('DROP TRIGGER lab_search_products_update')
  self.assertEqual(admin.lab_index_snapshot(base.erp.DB)['status'],'incomplete')

 def test_staged_read_snapshot_audit(self):
  from lab import fts5_staged_audit as staged
  co=int(self.pa.rsplit('/',1)[1])
  with base.erp.db() as c:
   pid=c.execute("INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,'STAGE','Texto inicial',100,700)",(co,)).lastrowid
   c.execute("INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,'NUL','a'||char(0)||'b',100,700)",(co,))
   c.create_function('erp_fold',1,paging.fold,deterministic=True)
   lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
  worker=lab.SyncWorker(base.erp.DB,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY,paging.fold)
  with base.erp.db() as c:
   c.execute('BEGIN IMMEDIATE')
   result=staged.inspect_snapshot(worker,block=1)
   self.assertEqual(result['status'],'verified_snapshot')
   self.assertFalse(result['activation_authorized'])
   self.assertFalse(result['writer_reserved'])
   self.assertFalse(result['fts_command_executed'])
   self.assertEqual(result['products_checked'],2)
  original=staged.content_scan
  def concurrent_write(c,join,body,block):
   with base.erp.db() as writer:
    writer.execute("UPDATE products SET name='Cambio concurrente' WHERE id=?",(pid,))
   return original(c,join,body,block)
  with patch.object(staged,'content_scan',side_effect=concurrent_write):
   result=staged.inspect_snapshot(worker)
  self.assertEqual(result['status'],'stale_snapshot')
  self.assertTrue(result['concurrent_commit_observed'])
  self.assertFalse(result['activation_authorized'])
  result=staged.inspect_snapshot(worker)
  self.assertEqual(result['status'],'verified_snapshot')
  self.assertEqual(result['dirty'],1)
  with base.erp.db() as c:
   c.execute("DELETE FROM lab_search_nul")
  result=staged.inspect_snapshot(worker)
  self.assertEqual(result['status'],'inconsistent')
  self.assertEqual(result['nul_missing'],1)
  worker.stopping.set()
  self.assertEqual(staged.inspect_snapshot(worker)['status'],'stopped')

 def test_two_phase_gate_rechecks_and_limits_writer(self):
  from lab import fts5_staged_audit as staged
  co=int(self.pa.rsplit('/',1)[1])
  with base.erp.db() as c:
   pid=c.execute("INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,'GATE','Texto inicial',100,700)",(co,)).lastrowid
   c.create_function('erp_fold',1,paging.fold,deterministic=True)
   lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
  worker=lab.SyncWorker(base.erp.DB,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY,paging.fold)
  good=staged.final_gate(worker)
  self.assertEqual(good['status'],'eligible_under_lock',good)
  self.assertTrue(good['fts_command_executed'])
  self.assertFalse(good['activation_authorized'])
  with base.erp.db() as c:
   c.execute('BEGIN IMMEDIATE')
   busy=staged.final_gate(worker)
   self.assertEqual(busy['status'],'writer_busy',busy)
   self.assertFalse(busy['fts_command_executed'])
  original=staged.scan_snapshot
  def changed(c,w,result,block):
   original(c,w,result,block)
   with base.erp.db() as writer:
    writer.execute("UPDATE products SET name='Cambio concurrente' WHERE id=?",(pid,))
  with patch.object(staged,'scan_snapshot',side_effect=changed):
   stale=staged.final_gate(worker)
  self.assertEqual(stale['status'],'stale_snapshot',stale)
  self.assertFalse(stale['fts_command_executed'])
  self.assertFalse(stale['activation_authorized'])
  worker.stopping.set()
  self.assertEqual(staged.final_gate(worker)['status'],'stopped')

 def test_copy_gate_keeps_source_unchanged_and_rechecks_version(self):
  from lab import fts5_staged_audit as staged
  from lab import fts5_maintenance as maintenance
  from pathlib import Path
  co=int(self.pa.rsplit('/',1)[1]);scratch=Path(self.tmp.name)
  with base.erp.db() as c:
   pid=c.execute("INSERT INTO products(company_id,sku,name,price,tax) VALUES(?,'COPYGATE','Texto inicial',100,700)",(co,)).lastrowid
   c.create_function('erp_fold',1,paging.fold,deterministic=True)
   lab.install(c,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY)
  with base.erp.db() as c:c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
  before=maintenance.digest(base.erp.DB)
  worker=lab.SyncWorker(base.erp.DB,paging.CATALOGUE_JOIN,paging.CATALOGUE_BODY,paging.fold)
  good=staged.copy_gate(worker,scratch)
  self.assertEqual(good['status'],'eligible_under_lock',good)
  self.assertTrue(good['fts_command_executed'])
  self.assertFalse(good['activation_authorized'])
  self.assertEqual(maintenance.digest(base.erp.DB),before)
  self.assertFalse(list(scratch.glob('fts-audit-*')))
  with base.erp.db() as c:
   c.execute('BEGIN IMMEDIATE')
   busy=staged.copy_gate(worker,scratch)
   self.assertEqual(busy['status'],'writer_busy',busy)
   self.assertTrue(busy['fts_command_executed'])
  original=staged.scan_snapshot
  def changed(c,w,result,block):
   original(c,w,result,block)
   with base.erp.db() as writer:
    writer.execute("UPDATE products SET name='Cambio concurrente' WHERE id=?",(pid,))
  with patch.object(staged,'scan_snapshot',side_effect=changed):
   stale=staged.copy_gate(worker,scratch)
  self.assertEqual(stale['status'],'stale_snapshot',stale)
  self.assertFalse(stale['writer_reserved'])
  self.assertFalse(stale['activation_authorized'])
  self.assertFalse(list(scratch.glob('fts-audit-*')))
  with base.erp.db() as c:
   c.execute('DELETE FROM lab_search_dirty WHERE id=?',(pid,))
  inconsistent=staged.copy_gate(worker,scratch)
  self.assertEqual(inconsistent['status'],'inconsistent',inconsistent)
  self.assertFalse(inconsistent['writer_reserved'])
  worker.stopping.set()
  self.assertEqual(staged.copy_gate(worker,scratch)['status'],'stopped')
