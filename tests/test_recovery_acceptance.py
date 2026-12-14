"""REC-01: isolated WAL crash, snapshot during write and exclusive backup publication."""
import contextlib
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import deploy
import test_v03 as base
from integrity_report import inspect

class RecoveryAcceptance(base.V03):
 def test_interrupted_writer_and_online_snapshot(self):
  q=self.req;a=self.a;pa=self.pa
  item=q(a,'POST',pa+'/products',dict(sku='REC-A',name='Nombre confirmado',price='10',tax='7'))['id']
  q(self.b,'POST',self.pb+'/products',dict(sku='REC-B',name='Otra empresa',price='20',tax='7'))
  co=int(pa.rsplit('/',1)[1])
  root=Path(self.tmp.name).resolve()
  original=base.erp.DB
  ready=root/'writer-ready'
  # Only the disposable fixture database is passed to the subprocess.
  script="""import sqlite3,sys,time
from pathlib import Path
c=sqlite3.connect(sys.argv[1])
c.execute('PRAGMA foreign_keys=ON')
c.execute('BEGIN IMMEDIATE')
c.execute('UPDATE products SET name=? WHERE id=? AND company_id=?',('NO CONFIRMADO',int(sys.argv[2]),int(sys.argv[3])))
Path(sys.argv[4]).write_text('ready')
time.sleep(60)
"""
  proc=subprocess.Popen([sys.executable,'-c',script,str(original),str(item),str(co),str(ready)])
  try:
   import time
   deadline=time.monotonic()+15
   while not ready.exists() and proc.poll() is None and time.monotonic()<deadline:time.sleep(.02)
   self.assertTrue(ready.is_file())
   self.assertIsNone(proc.poll())
   copy=root/'online.sqlite3'
   deploy.snapshot(original,copy,timeout_seconds=15)
   self.assertTrue(inspect(copy)['ok'])
   with contextlib.closing(sqlite3.connect(copy)) as c:
    self.assertEqual(c.execute('SELECT name FROM products WHERE id=?',(item,)).fetchone()[0],'Nombre confirmado')
    self.assertEqual(c.execute('SELECT COUNT(*) FROM products').fetchone()[0],2)
  finally:
   if proc.poll() is None:proc.kill()
   proc.wait(timeout=10)
  # SQLite rolls back the incomplete transaction on reopening.
  self.assertEqual(q(a,'GET',pa+'/products')[0]['name'],'Nombre confirmado')
  self.assertTrue(inspect(original)['ok'])
  q(a,'PUT',pa+'/products/'+str(item),dict(sku='REC-A',name='Posterior a copia',price='10',tax='7'))
  try:
   base.erp.DB=copy
   base.erp.init()
   self.assertEqual(q(a,'GET',pa+'/products')[0]['name'],'Nombre confirmado')
   self.assertEqual(q(self.b,'GET',self.pb+'/products')[0]['name'],'Otra empresa')
   q(self.b,'GET',pa+'/products',status=403)
  finally:base.erp.DB=original
  self.assertEqual(q(a,'GET',pa+'/products')[0]['name'],'Posterior a copia')
  self.assertTrue(inspect(original)['ok'])

 def test_manual_backup_only_publishes_verified_files(self):
  root=Path(self.tmp.name).resolve()/'installation'
  folder=root/'backups'
  with patch.object(deploy,'database',return_value=base.erp.DB):
   first=deploy.backup(root)
   self.assertTrue(inspect(first)['ok'])
   before=first.read_bytes()
   def interrupted(src,dest,timeout_seconds=None):
    dest.write_bytes(b'partial')
    raise TimeoutError('synthetic interruption')
   with patch.object(deploy,'snapshot',side_effect=interrupted):
    with self.assertRaises(TimeoutError):deploy.backup(root)
   self.assertEqual(list(folder.glob('*.sqlite3')),[first])
   self.assertEqual(first.read_bytes(),before)
   self.assertEqual(list(folder.glob('erp360-backup-*')),[])
   stage=folder/'collision.pending'
   stage.write_bytes(b'other content')
   with self.assertRaises(FileExistsError):deploy.publish_backup(stage,first)
   self.assertEqual(first.read_bytes(),before)
   self.assertTrue(stage.is_file())
   stage.unlink()
   second=deploy.backup(root)
   self.assertNotEqual(first,second)
   self.assertTrue(inspect(second)['ok'])
   self.assertEqual(len(list(folder.glob('*.sqlite3'))),2)
