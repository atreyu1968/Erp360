import test_v03 as base
class PaymentPlan(base.V03):
 def test_payment_plan(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  sid=q(a,'POST',pa+'/billing/series',{'code':'F','label':'General','year':2026,'kind':'ordinaria'})['id']
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'100','tax':'7'})['id']
  source=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':c,'lines':[{'product_id':p,'quantity':'1'}]})['id']
  i=q(a,'POST',pa+'/billing/preparations',{'source_id':source,'series_id':sid})['id']
  path=pa+f'/billing/preparations/{i}';date=q(a,'GET',path)['document_date']
  d={'revision':0,'reason':'Acuerdo de pago','installments':[{'date':date,'method':'transferencia','amount':'50'},{'date':date,'method':'tarjeta','amount':'57'}]}
  q(a,'PUT',path+'/payment-plan',{**d,'installments':d['installments'][:1]},422)
  q(b,'PUT',pb+f'/billing/preparations/{i}/payment-plan',d,404)
  self.assertEqual(q(a,'PUT',path+'/payment-plan',d)['revision'],1)
  q(a,'PUT',path+'/payment-plan',d,409)
  self.assertEqual(sum(x['amount'] for x in q(a,'GET',path)['payment_plan']['installments']),10700)
  q(a,'PUT',path,{'revision':1,'reason':'Cambio precio','lines':[{'description':'Producto','quantity':'1','price':'200','tax':'7'}]})
  self.assertEqual(q(a,'GET',path)['payment_plan']['status'],'requiere_revision')
  self.assertEqual(q(a,'GET',path+'/revisions/1')['payment_plan']['installments'][0]['amount'],5000)
  self.assertIsNone(q(a,'GET',path)['number'])
