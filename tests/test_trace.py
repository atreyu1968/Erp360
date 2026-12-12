import test_v03 as base

class Traceability(base.V03):
 def test_trace_stock(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  z=q(a,'POST',pa+'/warehouses',{'code':'Z','name':'Sucursal'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7','cost':'5'})['id']
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'10','reason':'Inicial'})
  i=q(a,'POST',pa+'/trace',{'product_id':p,'kind':'lote','code':'L1','manufactured':'2026-01-01','expires':'2027-01-01'})['id']
  path=pa+f'/trace/{i}/move'
  d={'warehouse_id':w,'kind':'asignar','quantity':'8','reason':'Identificar','request_key':'k1'}
  q(a,'POST',path,d);self.assertTrue(q(a,'POST',path,d)['replayed'])
  q(a,'POST',path,{**d,'quantity':'9'},409)
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'salida','quantity':'3','reason':'No reservado'},409)
  q(a,'POST',path,{**d,'kind':'traspaso','quantity':'3','target_id':z,'request_key':'k2'})
  self.assertEqual({x['warehouse_id']:x['quantity'] for x in q(a,'GET',pa+'/stock')},{w:7000,z:3000})
  q(a,'POST',path,{**d,'kind':'salida','quantity':'2','warehouse_id':z,'request_key':'k3'})
  self.assertEqual({x['warehouse_id']:x['quantity'] for x in q(a,'GET',pa+'/stock')},{w:7000,z:1000})
  q(b,'GET',pb+f'/trace/{i}',status=404)
  self.assertEqual(q(b,'GET',pb+'/trace'),{'units':[],'balances':[]})
  j=q(a,'POST',pa+'/trace',{'product_id':p,'kind':'serie','code':'S1'})['id'];sp=pa+f'/trace/{j}/move'
  q(a,'POST',sp,{**d,'quantity':'0.5','request_key':'s0'},422)
  q(a,'POST',sp,{**d,'quantity':'1','request_key':'s1'})
  q(a,'POST',sp,{**d,'quantity':'1','request_key':'s2'},409)
  q(a,'POST',path,{**d,'kind':'desasignar','quantity':'1','request_key':'k4'})
  self.assertEqual(len(q(a,'GET',pa+f'/trace/{i}')['events']),5)
