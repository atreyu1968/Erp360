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
 def test_partial_receipts(self):
  q=self.req;a=self.a;pa=self.pa
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  s=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Proveedor'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7','cost':'5'})['id']
  i=q(a,'POST',pa+'/purchases',{'supplier_id':s,'warehouse_id':w,'lines':[{'product_id':p,'quantity':'10'},{'product_id':p,'quantity':'2'}]})['id']
  path=pa+'/purchases/'+str(i);lines=q(a,'GET',path)['lines'];lid=lines[0]['id'];lid2=lines[1]['id']
  d={'request_key':'partial-1','reference':'ALB-001','lines':[{'line_id':lid,'quantity':'4'}]}
  q(a,'POST',path+'/receipts',d);self.assertTrue(q(a,'POST',path+'/receipts',d)['replayed'])
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],4000)
  q(a,'POST',path+'/receipts',{**d,'lines':[{'line_id':lid,'quantity':'5'}]},409)
  q(a,'POST',path+'/receipts',{'request_key':'over','lines':[{'line_id':lid,'quantity':'7'}]},409)
  q(a,'POST',path+'/receipts',{'request_key':'bad','lines':[{'line_id':lid,'quantity':'1'},{'line_id':999999,'quantity':'1'}]},404)
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],4000)
  q(a,'POST',path+'/cancel',status=409)
  q(a,'POST',path+'/receipts',{'request_key':'partial-2','lines':[{'line_id':lid2,'quantity':'2'}]})
  q(a,'POST',path+'/receive')
  detail=q(a,'GET',path);self.assertEqual(detail['status'],'recibido')
  self.assertEqual([x['received_qty'] for x in detail['lines']],[10000,2000])
  self.assertEqual(len(detail['receipts']),3)
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],12000)
  q(a,'POST',path+'/receive',status=409)
 def test_returns(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  s=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Proveedor'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7','cost':'5'})['id']
  i=q(a,'POST',pa+'/purchases',{'supplier_id':s,'warehouse_id':w,'lines':[{'product_id':p,'quantity':'10'}]})['id']
  q(a,'POST',pa+f'/purchases/{i}/receive')
  mid=q(a,'GET',pa+'/returns')['origins'][0]['id']
  d={'movement_id':mid,'quantity':'2','reason':'Defecto','request_key':'r1'}
  q(b,'POST',pb+'/returns',d,404)
  q(a,'POST',pa+'/returns',d);self.assertTrue(q(a,'POST',pa+'/returns',d)['replayed'])
  q(a,'POST',pa+'/returns',{**d,'quantity':'3'},409)
  q(a,'POST',pa+'/returns',{**d,'quantity':'9','request_key':'over'},409)
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],8000)
  sale=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':cl,'lines':[{'product_id':p,'quantity':'5'}]})['id']
  q(a,'POST',pa+f'/documents/{sale}/dispatch',{'warehouse_id':w})
  q(a,'POST',pa+'/returns',{**d,'quantity':'4','request_key':'no-stock'},409)
  origins=q(a,'GET',pa+'/returns')['origins'];out=next(x for x in origins if x['kind']=='expedicion')
  q(a,'POST',pa+'/returns',{'movement_id':out['id'],'quantity':'1','reason':'Cliente','request_key':'r2'})
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],4000)
  self.assertEqual(len(q(a,'GET',pa+'/returns')['history']),2)
  self.assertEqual(q(b,'GET',pb+'/returns'),{'origins':[],'history':[]})
 def test_supplier_tariffs(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  s=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Proveedor'})['id']
  other=q(b,'POST',pb+'/contacts',{'kind':'proveedor','name':'Ajeno'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'15','tax':'7','cost':'6'})['id']
  d={'supplier_id':s,'product_id':p,'min_qty':'5','list_price':'10','discount':'10','supplier_ref':'EXT-1','lead_days':3}
  j=q(a,'POST',pa+'/tariffs',d)['id']
  q(a,'POST',pa+'/tariffs',d,409)
  q(a,'POST',pa+'/tariffs',{**d,'supplier_id':other},404)
  k=q(a,'POST',pa+'/tariffs',{**d,'min_qty':'10','discount':'20'})['id']
  self.assertEqual([x['net_price'] for x in q(a,'GET',pa+'/tariffs')],[900,800])
  self.assertEqual(q(b,'GET',pb+'/tariffs'),[])
  q(b,'PUT',pb+f'/tariffs/{j}',d,404)
  order={'supplier_id':s,'warehouse_id':w,'lines':[{'product_id':p,'quantity':'4'}]}
  q(a,'POST',pa+'/purchases',order,422)
  order['lines']=[{'product_id':p,'quantity':'12'}]
  i=q(a,'POST',pa+'/purchases',order)['id'];path=pa+f'/purchases/{i}'
  line=q(a,'GET',path)['lines'][0]
  self.assertEqual((line['price'],line['tariff_id'],line['discount'],line['supplier_ref'],line['lead_days']),(800,k,2000,'EXT-1',3))
  self.assertEqual((line['base'],line['tax_amount']),(9600,672))
  q(a,'PUT',pa+f'/tariffs/{k}',{**d,'min_qty':'10','discount':'25'})
  self.assertEqual(q(a,'GET',path)['lines'][0]['price'],800)
  i2=q(a,'POST',pa+'/purchases',order)['id']
  self.assertEqual(q(a,'GET',pa+f'/purchases/{i2}')['lines'][0]['price'],750)
  order['lines']=[{'product_id':p,'quantity':'1','price':'11'}]
  i3=q(a,'POST',pa+'/purchases',order)['id']
  self.assertEqual(q(a,'GET',pa+f'/purchases/{i3}')['lines'][0]['price'],1100)
  q(a,'PUT',pa+f'/tariffs/{k}',{**d,'min_qty':'10','active':0})
  order['lines']=[{'product_id':p,'quantity':'12'}]
  i4=q(a,'POST',pa+'/purchases',order)['id']
  self.assertEqual(q(a,'GET',pa+f'/purchases/{i4}')['lines'][0]['price'],900)
  q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  q(v,'POST',pa+'/tariffs',d,403)
