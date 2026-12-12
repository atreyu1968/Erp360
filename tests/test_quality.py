import test_v03 as base

class Quality(base.V03):
 def test_hold_expiry_recall(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  s=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Proveedor'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'30','tax':'7','cost':'5'})['id']
  tid=q(a,'POST',pa+'/trace',{'product_id':p,'kind':'lote','code':'L1'})['id']
  expired=q(a,'POST',pa+'/trace',{'product_id':p,'kind':'lote','code':'EXP','expires':'2000-01-01'})['id']
  order=q(a,'POST',pa+'/purchases',{'supplier_id':s,'warehouse_id':w,'lines':[{'product_id':p,'quantity':'10'}]})['id']
  path=pa+f'/purchases/{order}';line=q(a,'GET',path)['lines'][0]['id']
  q(a,'POST',path+'/receipts',{'request_key':'r1','lines':[{'line_id':line,'quantity':'10','allocations':[{'trace_id':tid,'quantity':'6'},{'trace_id':expired,'quantity':'2'}]}]})
  q(a,'PUT',pa+'/stock-policy',{'warehouse_id':w,'product_id':p,'safety_qty':'1','min_qty':'2','reorder_qty':'5','max_qty':'20','lead_days':3})
  q(a,'POST',pa+f'/trace/{tid}/hold',{'reason':'Inspección'})
  q(a,'POST',pa+f'/trace/{tid}/hold',{'reason':'Duplicado'},409)
  self.assertEqual({x['status'] for x in q(a,'GET',pa+'/quality')['rows']},{'cuarentena','caducado'})
  self.assertEqual(q(a,'GET',pa+'/planning')['rows'][0]['blocked_qty'],8000)
  self.assertEqual(q(a,'GET',pa+'/planning')['rows'][0]['suggested_qty'],18000)
  q(a,'POST',pa+f'/trace/{tid}/move',{'warehouse_id':w,'kind':'desasignar','quantity':'1','reason':'Prueba','request_key':'no'},409)
  q(a,'POST',pa+f'/trace/{tid}/move',{'warehouse_id':w,'kind':'salida','quantity':'1','reason':'Prueba','request_key':'no2'},409)
  i=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':cl,'lines':[{'product_id':p,'quantity':'5'}]})['id']
  sale=pa+f'/documents/{i}'
  self.assertFalse(q(a,'GET',sale+f'/dispatch-plan?warehouse_id={w}')['ready'])
  q(b,'POST',pb+f'/trace/{tid}/release-hold',{'reason':'Ajeno'},404)
  q(a,'POST',pa+f'/trace/{tid}/release-hold',{'reason':'Inspección superada'})
  plan=q(a,'GET',sale+f'/dispatch-plan?warehouse_id={w}')
  self.assertTrue(plan['ready'])
  self.assertEqual(plan['lines'][0]['allocations'][0]['trace_id'],tid)
  q(a,'POST',sale+'/dispatch',{'warehouse_id':w,'trace_mode':'fefo','fingerprint':plan['fingerprint']})
  report=q(a,'GET',pa+f'/trace/{tid}/recall')
  self.assertEqual(report['sales'][0]['customer'],'Cliente')
  self.assertEqual(report['sales'][0]['quantity'],5000)
  self.assertEqual(report['receipts'][0]['supplier'],'Proveedor')
  self.assertEqual(report['receipts'][0]['quantity'],6000)
  self.assertEqual(q(b,'GET',pb+'/quality')['rows'],[])
  q(b,'GET',pb+f'/trace/{tid}/recall',status=404)
