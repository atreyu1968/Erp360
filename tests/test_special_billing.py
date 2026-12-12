import test_v03 as base
from datetime import date

class SpecialBilling(base.V03):
 def test_simplified_and_reversal(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  year=date.today().year
  sid=q(a,'POST',pa+'/billing/series',{'code':'S','label':'Simplificada','year':year,'kind':'simplificada'})['id']
  rid=q(a,'POST',pa+'/billing/series',{'code':'R','label':'Rectificativa','year':year,'kind':'rectificativa'})['id']
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'100','tax':'7'})['id']
  source=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':c,'lines':[{'product_id':p,'quantity':'1'}]})['id']
  i=q(a,'POST',pa+'/billing/preparations',{'source_id':source,'series_id':sid})['id']
  path=pa+f'/billing/preparations/{i}'
  old=q(a,'GET',path)
  self.assertEqual(old['series']['kind'],'simplificada');self.assertIsNone(old['number'])
  data={'revision':0,'series_id':rid,'reason':'Simulación de devolución'}
  q(a,'POST',path+'/reverse',{**data,'series_id':sid},404)
  j=q(a,'POST',path+'/reverse',data)['id']
  self.assertTrue(q(a,'POST',path+'/reverse',data)['replayed'])
  q(a,'POST',path+'/reverse',{**data,'reason':'Otro'},409)
  target=pa+f'/billing/preparations/{j}'
  snap=q(a,'GET',target)
  self.assertEqual(snap['totals']['total'],-10700)
  self.assertEqual(snap['correction']['original_id'],i)
  self.assertEqual(snap['lines'][0]['quantity'],-1000)
  self.assertEqual(snap['taxes'][0]['tax'],-700)
  self.assertEqual(q(a,'GET',path),old)
  q(a,'PUT',target,{'revision':0,'reason':'Cambio','lines':[]},409)
  q(a,'PUT',target+'/payment-plan',{'revision':0,'reason':'Cambio','installments':[]},409)
  q(b,'GET',pb+f'/billing/preparations/{j}',status=404)
  self.assertEqual(a.get(target+'/pdf').status_code,200)
