import sqlite3
from concurrent.futures import ThreadPoolExecutor
from lxml import etree as E
import test_v03 as base
from verifactu_xml import SI

class IssuanceLab(base.V03):
 def test_chain_and_isolation(self):
  q=self.req;a,b=self.a,self.b;path=self.pa+'/billing/issuance-lab'
  def data(k,region='IGIC',amount=10001):return {'request_key':'lab-issuance-request-'+str(k),'region':region,'base_cents':amount}
  i=q(a,'POST',path,data(1))['id']
  self.assertTrue(q(a,'POST',path,data(1))['replayed'])
  q(a,'POST',path,data(1,amount=10),409)
  q(a,'POST',path,data(2,amount=-1),422)
  x=q(a,'GET',path+'/'+str(i));self.assertEqual(x['payload']['tax_cents'],700)
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda k:a.post(path,json=data(k,'IVA')).status_code,[3,4]))
  self.assertEqual(results,[200,200])
  self.assertEqual(q(a,'GET',path+'/verify')['count'],3)
  cancel={'request_key':'lab-cancellation-0001','reason':'error_simulado'}
  j=q(a,'POST',path+'/'+str(i)+'/cancel',cancel)['id']
  self.assertTrue(q(a,'POST',path+'/'+str(i)+'/cancel',cancel)['replayed'])
  q(a,'POST',path+'/'+str(i)+'/cancel',{**cancel,'request_key':'lab-cancellation-0002'},409)
  self.assertEqual(q(a,'GET',path+'/'+str(i)),x)
  d=q(a,'GET',path+'/'+str(j));self.assertEqual(d['payload']['identity'],x['payload']['identity'])
  self.assertTrue(q(a,'GET',path+'/verify')['ok'])
  self.assertTrue(q(a,'GET',self.pa+'/billing/readiness')['internal_checks_ok'])
  r=a.get(path+'/'+str(j)+'/xml');self.assertEqual(r.status_code,200)
  self.assertEqual(E.fromstring(r.content).findtext('.//{'+SI+'}RegistroAnulacion/{'+SI+'}Huella'),d['hash'])
  other=self.pb+'/billing/issuance-lab'
  self.assertEqual(q(b,'GET',other+'/verify')['count'],0)
  q(b,'GET',other+'/'+str(i),status=404);q(b,'GET',path,status=403)
  k=q(a,'POST',path,data(5))['id']
  self.assertTrue(q(a,'GET',path+'/'+str(k))['payload']['identity']['number'].endswith('-000002'))
  with base.erp.db() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM invoice_preparations').fetchone()[0],0)
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM fiscal_lab_issues WHERE id=?',(i,))
   with self.assertRaises(sqlite3.IntegrityError):c.execute('UPDATE fiscal_lab_issues SET hash=? WHERE id=?',('X',i))
   c.execute('DROP TRIGGER fiscal_lab_no_update')
   c.execute('UPDATE fiscal_lab_issues SET hash=? WHERE id=?',('X',i))
  self.assertFalse(q(a,'GET',path+'/verify')['ok'])
  q(a,'POST',path,data(6),409)
