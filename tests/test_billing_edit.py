import test_v03 as base
from concurrent.futures import ThreadPoolExecutor

class BillingEdit(base.V03):
 def test_revision_and_calculation(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  sid=q(a,'POST',pa+'/billing/series',{'code':'F','label':'General','year':2026,'kind':'ordinaria'})['id']
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7'})['id']
  source=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':c,'lines':[{'product_id':p,'quantity':'2'}]})['id']
  i=q(a,'POST',pa+'/billing/preparations',{'source_id':source,'series_id':sid})['id']
  path=pa+f'/billing/preparations/{i}'
  d={'revision':0,'reason':'Revisión de precios','withholding_rate':'15','lines':[{'description':'Servicio','quantity':'2','price':'100','tax':'7','discount':'10','withholding':True},{'description':'Producto','quantity':'1','price':'50','tax':'3','discount':'0'}]}
  q(a,'PUT',path,{**d,'lines':[]},422)
  q(a,'PUT',path,{**d,'withholding_rate':'101'},422)
  q(b,'PUT',pb+f'/billing/preparations/{i}',d,404)
  self.assertEqual(q(a,'PUT',path,d)['revision'],1)
  snap=q(a,'GET',path);t=snap['totals']
  self.assertEqual((t['gross'],t['discount'],t['base'],t['tax'],t['total'],t['withholding'],t['payable']),(25000,2000,23000,1410,24410,2700,21710))
  self.assertIsNone(snap['number'])
  self.assertEqual(q(a,'GET',path+'/revisions/0')['totals']['total'],2140)
  self.assertEqual(q(a,'GET',path+'/revisions')[0]['reason'],'Revisión de precios')
  q(a,'PUT',path,d,409)
  self.assertEqual(q(a,'GET',pa+f'/documents/{source}')['lines'][0]['price'],1000)
  self.assertEqual(q(a,'GET',pa+'/billing')['preparations'][0]['total'],21710)
  q(b,'GET',pb+f'/billing/preparations/{i}/revisions/0',status=404)
  q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'admin'})
  q(self.v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda client:client.put(path,json={**d,'revision':1}).status_code,(a,self.v)))
  self.assertEqual(sorted(results),[200,409])
  self.assertEqual(q(a,'GET',path)['revision'],2)
