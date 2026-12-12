import test_v03 as base

class Procurement(base.V03):
 def test_review_and_approve(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  s=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Económico'})['id']
  z=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Rápido'})['id']
  products=[]
  for sku in ('P','Q','R'):
   p=q(a,'POST',pa+'/products',{'sku':sku,'name':sku,'price':'30','tax':'7','cost':'5'})['id'];products.append(p)
   q(a,'PUT',pa+'/stock-policy',{'warehouse_id':w,'product_id':p,'safety_qty':'5','min_qty':'10','reorder_qty':'20','max_qty':'50','lead_days':7})
  for p in products[:2]:
   q(a,'POST',pa+'/tariffs',{'supplier_id':s,'product_id':p,'min_qty':'60','list_price':'5','discount':'0','lead_days':7})
   q(a,'POST',pa+'/tariffs',{'supplier_id':z,'product_id':p,'min_qty':'1','list_price':'8','discount':'0','lead_days':2})
  result=q(a,'GET',pa+'/procurement')['rows']
  self.assertEqual(len(result),3)
  self.assertIsNone(result[2]['selected'])
  self.assertEqual(result[0]['selected']['supplier_id'],s)
  self.assertEqual(result[0]['selected']['extra_qty'],10000)
  fast=q(a,'GET',pa+'/procurement?criterion=plazo')['rows']
  self.assertEqual(fast[0]['selected']['supplier_id'],z)
  lines=[{'warehouse_id':x['warehouse_id'],'product_id':x['product_id'],'supplier_id':s,'fingerprint':x['fingerprint']} for x in result[:2]]
  d={'criterion':'coste','request_key':'run1','lines':lines}
  q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  q(v,'POST',pa+'/procurement/approve',d,403)
  q(b,'POST',pb+'/procurement/approve',d,409)
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':products[0],'kind':'entrada','quantity':'1','reason':'Cambio'})
  q(a,'POST',pa+'/procurement/approve',d,409)
  self.assertEqual(q(a,'GET',pa+'/purchases'),[])
  result=q(a,'GET',pa+'/procurement')['rows']
  d['lines']=[{'warehouse_id':x['warehouse_id'],'product_id':x['product_id'],'supplier_id':s,'fingerprint':x['fingerprint']} for x in result[:2]]
  out=q(a,'POST',pa+'/procurement/approve',d)
  self.assertEqual(len(out['orders']),1)
  self.assertEqual(out['orders'][0]['lines'],2)
  i=out['orders'][0]['id'];detail=q(a,'GET',pa+f'/purchases/{i}')
  self.assertEqual([x['quantity'] for x in detail['lines']],[60000,60000])
  self.assertEqual([x['price'] for x in detail['lines']],[500,500])
  self.assertTrue(q(a,'POST',pa+'/procurement/approve',d)['replayed'])
  q(a,'POST',pa+'/procurement/approve',{**d,'request_key':'run2'},409)
  self.assertEqual(len(q(a,'GET',pa+'/purchases')),1)
  self.assertEqual(len(q(a,'GET',pa+'/procurement')['rows']),1)
