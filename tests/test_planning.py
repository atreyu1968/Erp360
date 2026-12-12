import test_v03 as base

class Planning(base.V03):
 def test_policy_replenishment(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  z=q(b,'POST',pb+'/warehouses',{'code':'W','name':'Ajeno'})['id']
  s=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Proveedor'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'30','tax':'7','cost':'5'})['id']
  d={'warehouse_id':w,'product_id':p,'safety_qty':'5','min_qty':'10','reorder_qty':'20','max_qty':'50','lead_days':7}
  q(a,'PUT',pa+'/stock-policy',{**d,'max_qty':'15'},422)
  q(a,'PUT',pa+'/stock-policy',{**d,'warehouse_id':z},404)
  q(a,'PUT',pa+'/stock-policy',d)
  row=q(a,'GET',pa+'/planning')['rows'][0]
  self.assertEqual((row['physical_qty'],row['suggested_qty'],row['alert']),(0,50000,'sin_stock'))
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'8','reason':'Inicial'})
  i=q(a,'POST',pa+'/purchases',{'supplier_id':s,'warehouse_id':w,'lines':[{'product_id':p,'quantity':'10'}]})['id']
  row=q(a,'GET',pa+'/planning')['rows'][0]
  self.assertEqual((row['physical_qty'],row['incoming_qty'],row['projected_qty'],row['suggested_qty'],row['alert']),(8000,10000,18000,32000,'bajo_minimo'))
  line=q(a,'GET',pa+f'/purchases/{i}')['lines'][0]
  q(a,'POST',pa+f'/purchases/{i}/receipts',{'request_key':'r1','lines':[{'line_id':line['id'],'quantity':'4'}]})
  row=q(a,'GET',pa+'/planning')['rows'][0]
  self.assertEqual((row['physical_qty'],row['incoming_qty'],row['projected_qty'],row['suggested_qty']),(12000,6000,18000,32000))
  q(a,'POST',pa+f'/purchases/{i}/receive')
  row=q(a,'GET',pa+'/planning')['rows'][0]
  self.assertEqual((row['physical_qty'],row['incoming_qty'],row['alert']),(18000,0,'reponer'))
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'40','reason':'Exceso'})
  self.assertEqual(q(a,'GET',pa+'/planning')['rows'][0]['alert'],'exceso')
  self.assertEqual(q(b,'GET',pb+'/planning')['rows'],[])
  q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  q(v,'PUT',pa+'/stock-policy',d,403)
  q(v,'GET',pa+'/planning')
  q(a,'DELETE',pa+f'/stock-policy/{w}/{p}')
  self.assertEqual(q(a,'GET',pa+'/planning')['rows'],[])
