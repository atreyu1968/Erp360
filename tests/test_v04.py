"""Regression tests for the first logistics milestone."""
import test_v03 as base
class Logistics(base.V03):
 def test_purchase_stock_dispatch(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'A','name':'Central'})['id']
  z=q(a,'POST',pa+'/warehouses',{'code':'B','name':'Sucursal'})['id']
  other=q(b,'POST',pb+'/warehouses',{'code':'A','name':'Privado'})['id']
  s=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Proveedor'})['id']
  customer=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  product=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7','cost':'5'})['id']
  order={'supplier_id':s,'warehouse_id':other,'lines':[{'product_id':product,'quantity':'10'}]}
  q(a,'POST',pa+'/purchases',order,404);order['warehouse_id']=w
  i=q(a,'POST',pa+'/purchases',order)['id']
  self.assertEqual(q(a,'GET',pa+'/stock'),[])
  self.assertEqual(q(a,'GET',pa+'/purchases')[0]['total'],5350)
  q(b,'GET',pb+f'/purchases/{i}',status=404)
  q(a,'POST',pa+f'/purchases/{i}/receive');q(a,'POST',pa+f'/purchases/{i}/receive',status=409)
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],10000)
  d={'kind':'traspaso','warehouse_id':w,'target_id':other,'product_id':product,'quantity':'3','reason':'Prueba'}
  q(a,'POST',pa+'/stock-move',d,404)
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],10000)
  d['target_id']=z;q(a,'POST',pa+'/stock-move',d)
  self.assertEqual({x['warehouse_id']:x['quantity'] for x in q(a,'GET',pa+'/stock')},{w:7000,z:3000})
  sale=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':customer,'lines':[{'product_id':product,'quantity':'4'}]})['id']
  q(a,'POST',pa+f'/documents/{sale}/dispatch',{'warehouse_id':z},409)
  q(a,'POST',pa+f'/documents/{sale}/dispatch',{'warehouse_id':w})
  q(a,'POST',pa+f'/documents/{sale}/dispatch',{'warehouse_id':w},409)
  self.assertEqual({x['warehouse_id']:x['quantity'] for x in q(a,'GET',pa+'/stock')},{w:3000,z:3000})
  self.assertEqual(q(b,'GET',pb+'/stock'),[])
  j=q(a,'POST',pa+'/purchases',order)['id'];q(a,'POST',pa+f'/purchases/{j}/cancel');q(a,'POST',pa+f'/purchases/{j}/receive',status=409)
 def test_warehouse_permissions(self):
  q=self.req;a,v=self.a,self.v;pa=self.pa
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  q(v,'POST',pa+'/warehouses',{'code':'X','name':'No'},403)
  per={k:'none' for k in base.erp.MODULES};per['compras']='write';per['almacen']='read'
  q(a,'PUT',pa+f'/users/{uid}',{'role':'consulta','permissions':per})
  q(v,'GET',pa+'/stock');q(v,'POST',pa+'/warehouses',{'code':'X','name':'No'},403)
