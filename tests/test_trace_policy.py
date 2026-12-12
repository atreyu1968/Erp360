import test_v03 as base

class TracePolicy(base.V03):
 def test_mandatory_serial(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  z=q(a,'POST',pa+'/warehouses',{'code':'Z','name':'Sucursal'})['id']
  s=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Proveedor'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'30','tax':'7','cost':'5'})['id']
  policy=pa+f'/products/{p}/trace-policy'
  q(b,'PUT',pb+f'/products/{p}/trace-policy',{'mode':'serie'},404)
  q(a,'PUT',policy,{'mode':'serie'})
  self.assertEqual(q(a,'GET',pa+'/products')[0]['trace_mode'],'serie')
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'2','reason':'Inicial'},409)
  q(a,'POST',pa+'/trace',{'product_id':p,'kind':'lote','code':'L'},409)
  ids=[q(a,'POST',pa+'/trace',{'product_id':p,'kind':'serie','code':n})['id'] for n in ('S1','S2')]
  order=q(a,'POST',pa+'/purchases',{'supplier_id':s,'warehouse_id':w,'lines':[{'product_id':p,'quantity':'2'}]})['id']
  path=pa+f'/purchases/{order}';line=q(a,'GET',path)['lines'][0]['id']
  q(a,'POST',path+'/receive',status=409)
  d={'request_key':'r1','lines':[{'line_id':line,'quantity':'2','allocations':[{'trace_id':ids[0],'quantity':'1'}]}]}
  q(a,'POST',path+'/receipts',d,409)
  d['lines'][0]['allocations'].append({'trace_id':ids[1],'quantity':'1'})
  q(a,'POST',path+'/receipts',d)
  q(a,'PUT',policy,{'mode':'voluntaria'},409)
  m={'warehouse_id':w,'kind':'desasignar','quantity':'1','reason':'Prueba','request_key':'move'}
  q(a,'POST',pa+f'/trace/{ids[0]}/move',m,409)
  q(a,'POST',pa+f'/trace/{ids[0]}/move',{**m,'kind':'traspaso','target_id':z})
  i=q(a,'POST',pa+'/documents',{'kind':'pedido','contact_id':cl,'lines':[{'product_id':p,'quantity':'1'}]})['id']
  q(a,'POST',pa+f'/documents/{i}/reserve',{'warehouse_id':w},409)
  delivery=q(a,'POST',pa+f'/documents/{i}/convert')['id'];sale=pa+f'/documents/{delivery}'
  q(a,'POST',sale+'/dispatch',{'warehouse_id':w},409)
  plan=q(a,'GET',sale+f'/dispatch-plan?warehouse_id={w}')
  self.assertTrue(plan['ready'])
  self.assertEqual(plan['lines'][0]['untraced'],0)
  q(a,'POST',sale+'/dispatch',{'warehouse_id':w,'trace_mode':'fefo','fingerprint':plan['fingerprint']})
  hist=q(a,'GET',sale+'/dispatch-trace')[0]
  q(a,'POST',pa+'/returns/traced',{'movement_id':hist['movement_id'],'reason':'Devolución','request_key':'ret','allocations':[{'trace_id':hist['trace_id'],'quantity':'1'}]})
  self.assertEqual(sum(x['quantity'] for x in q(a,'GET',pa+'/stock')),2000)
