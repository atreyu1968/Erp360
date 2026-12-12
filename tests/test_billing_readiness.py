import json
import test_v03 as base
from datetime import date

class Readiness(base.V03):
 def test_diagnostic(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  path=pa+'/billing/readiness'
  d=q(a,'GET',path);self.assertFalse(d['production_ready']);self.assertFalse(d['declaration_issued']);self.assertTrue(d['internal_checks_ok'])
  self.assertGreater(len(d['blockers']),5)
  q(b,'GET',path,status=403)
  sid=q(a,'POST',pa+'/billing/series',{'code':'F','label':'General','year':date.today().year,'kind':'ordinaria'})['id']
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'100','tax':'7'})['id']
  source=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':c,'lines':[{'product_id':p,'quantity':'1'}]})['id']
  i=q(a,'POST',pa+'/billing/preparations',{'source_id':source,'series_id':sid})['id']
  self.assertTrue(q(a,'GET',path)['internal_checks_ok'])
  with base.erp.db() as conn:
   row=conn.execute('SELECT snapshot FROM invoice_preparations WHERE id=?',(i,)).fetchone();s=json.loads(row[0]);s['totals']['total']+=1
   conn.execute('UPDATE invoice_preparations SET snapshot=? WHERE id=?',(json.dumps(s),i))
  d=q(a,'GET',path);self.assertFalse(d['internal_checks_ok']);self.assertEqual(d['checks']['importe_lineas'],1)
  self.assertTrue(q(b,'GET',pb+'/billing/readiness')['internal_checks_ok'])
