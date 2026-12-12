import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import test_v03 as base

class BillingLab(base.V03):
 def test_chain(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  sid=q(a,'POST',pa+'/billing/series',{'code':'F','label':'General','year':date.today().year,'kind':'ordinaria'})['id']
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'100','tax':'7'})['id']
  def draft():
   source=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':c,'lines':[{'product_id':p,'quantity':'1'}]})['id']
   return q(a,'POST',pa+'/billing/preparations',{'source_id':source,'series_id':sid})['id']
  i,j=draft(),draft();path=pa+f'/billing/preparations/{i}'
  r=q(a,'POST',path+'/lab',{'revision':0})['id']
  self.assertTrue(q(a,'POST',path+'/lab',{'revision':0})['replayed'])
  q(a,'PUT',path,{'revision':0,'reason':'Cambio','lines':[{'description':'Producto','quantity':'2','price':'100','tax':'7'}]})
  q(a,'POST',path+'/lab',{'revision':0},409)
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda x:a.post(pa+f'/billing/preparations/{x[0]}/lab',json={'revision':x[1]}).status_code,[(i,1),(j,0)]))
  self.assertEqual(results,[200,200])
  self.assertEqual(q(a,'GET',pa+'/billing/lab/verify')['count'],3)
  self.assertTrue(q(a,'GET',pa+'/billing/lab/verify')['ok'])
  item=q(a,'GET',pa+f'/billing/lab/{r}')
  self.assertEqual(item['payload']['snapshot']['totals']['total'],10700)
  self.assertTrue(item['label'].startswith('LAB-'));self.assertIsNone(q(a,'GET',path)['number'])
  self.assertEqual(q(b,'GET',pb+'/billing/lab/verify')['count'],0)
  q(b,'GET',pb+f'/billing/lab/{r}',status=404)
  with base.erp.db() as conn:
   with self.assertRaises(sqlite3.IntegrityError):conn.execute('UPDATE billing_lab_records SET hash=? WHERE id=?',('X',r))
   with self.assertRaises(sqlite3.IntegrityError):conn.execute('DELETE FROM billing_lab_records WHERE id=?',(r,))
   conn.execute('DROP TRIGGER billing_lab_no_update')
   conn.execute('UPDATE billing_lab_records SET hash=? WHERE id=?',('X',r))
  self.assertFalse(q(a,'GET',pa+'/billing/lab/verify')['ok'])
  q(a,'POST',path+'/lab',{'revision':1},409)
