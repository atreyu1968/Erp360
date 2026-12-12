import io,sqlite3,zipfile
from unittest.mock import patch
import test_v03 as base
from fiscal_lab_export import verify_zip,make_zip
from fiscal_lab_pdf import archive_check
from fiscal_issuance_lab import check

class ArchiveTests(base.V03):
 def test_archive_recovery(self):
  q=self.req;a,b=self.a,self.b;path=self.pa+'/billing/issuance-lab';co=int(self.pa.rsplit('/',1)[1])
  data={'request_key':'lab-archive-request-0001','region':'IGIC','base_cents':125000}
  # A rendering failure must roll back numbering, record and archive together.
  with patch('fiscal_lab_pdf.render',side_effect=RuntimeError('Simulated rendering failure')):
   with self.assertRaises(RuntimeError):a.post(path,json=data)
  self.assertEqual(q(a,'GET',path+'/verify')['count'],0)
  i=q(a,'POST',path,data)['id'];original=a.get(path+'/'+str(i)+'/pdf').content
  self.assertTrue(original.startswith(b'%PDF-'))
  with patch('fiscal_lab_pdf.render',side_effect=RuntimeError('Do not render again')):
   self.assertEqual(a.get(path+'/'+str(i)+'/pdf').content,original)
  j=q(a,'POST',path+'/'+str(i)+'/cancel',{'request_key':'lab-archive-cancel-0001','reason':'error_simulado'})['id']
  ep=path+'/archive/zip';r=a.get(ep);self.assertEqual(r.status_code,200)
  result=verify_zip(io.BytesIO(r.content));self.assertTrue(result['ok'],result);self.assertEqual(result['count'],2)
  self.assertEqual(b.get(ep).status_code,403)
  with zipfile.ZipFile(io.BytesIO(r.content)) as z:
   self.assertEqual(z.read('records/000001.pdf'),original)
   tampered=io.BytesIO()
   with zipfile.ZipFile(tampered,'w') as dest:
    for name in z.namelist():dest.writestr(name,b'%PDF-altered' if name=='records/000001.pdf' else z.read(name))
  self.assertFalse(verify_zip(io.BytesIO(tampered.getvalue()))['ok'])
  restored=sqlite3.connect(':memory:');restored.row_factory=sqlite3.Row
  try:
   with base.erp.db() as c:
    self.assertEqual(c.execute('SELECT origin FROM fiscal_lab_pdf_archive WHERE issue_id=?',(i,)).fetchone()[0],'at_issue')
    c.backup(restored)
    with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM fiscal_lab_pdf_archive WHERE issue_id=?',(i,))
   self.assertTrue(check(restored,co)['ok']);self.assertEqual(archive_check(restored,co),[])
   self.assertTrue(verify_zip(io.BytesIO(make_zip(restored,co)))['ok'])
  finally:restored.close()
  with base.erp.db() as c:
   c.execute('DROP TRIGGER fiscal_lab_pdf_no_update');c.execute('UPDATE fiscal_lab_pdf_archive SET pdf=? WHERE issue_id=?',(b'%PDF-tampered',i))
  self.assertEqual(a.get(ep).status_code,409)
  self.assertEqual(a.get(path+'/'+str(i)+'/pdf').status_code,409)
  self.assertFalse(q(a,'GET',self.pa+'/billing/readiness')['internal_checks_ok'])
 def test_backfill(self):
  q=self.req;a=self.a;path=self.pa+'/billing/issuance-lab'
  i=q(a,'POST',path,{'request_key':'lab-migrate-archive-0001','region':'IVA','base_cents':10000})['id']
  original=a.get(path+'/'+str(i)+'/pdf').content
  with base.erp.db() as c:
   c.execute('DROP TABLE fiscal_lab_pdf_archive');c.execute('DROP TABLE fiscal_lab_archive_meta');c.execute('PRAGMA user_version=29')
  base.erp.init();base.erp.init()
  self.assertEqual(a.get(path+'/'+str(i)+'/pdf').content,original)
  with base.erp.db() as c:
   self.assertEqual(c.execute('SELECT origin FROM fiscal_lab_pdf_archive WHERE issue_id=?',(i,)).fetchone()[0],'regenerated')
