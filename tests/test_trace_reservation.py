import test_v03 as base

class TraceReservation(base.V03):
 def test_traced_reservation(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  z=q(a,'POST',pa+'/warehouses',{'code':'Z','name':'Sucursal'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'30','tax':'7','cost':'5'})['id']
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'10','reason':'Inicial'})
  tid=q(a,'POST',pa+'/trace',{'product_id':p,'kind':'lote','code':'L1'})['id']
  move={'warehouse_id':w,'kind':'asignar','quantity':'8','reason':'Identificar','request_key':'trace'}
  q(a,'POST',pa+f'/trace/{tid}/move',move)
  def order(n):return q(a,'POST',pa+'/documents',{'kind':'pedido','contact_id':cl,'lines':[{'product_id':p,'quantity':str(n)}]})['id']
  i=order(6);j=order(3)
  path=pa+f'/documents/{i}'
  plan=q(a,'GET',path+f'/reserve-plan?warehouse_id={w}')
  self.assertTrue(plan['ready'])
  d={'warehouse_id':w,'trace_mode':'fefo','fingerprint':plan['fingerprint']}
  q(a,'POST',path+'/reserve',{**d,'fingerprint':'bad'},409)
  rid=q(a,'POST',path+'/reserve',d)['id']
  self.assertEqual(q(a,'GET',pa+'/reservations')[0]['allocations'][0]['quantity'],6000)
  row=q(a,'GET',pa+'/stock')[0]
  self.assertEqual((row['reserved_qty'],row['traced_qty'],row['available_qty']),(6000,8000,2000))
  self.assertFalse(q(a,'GET',pa+f'/documents/{j}/reserve-plan?warehouse_id={w}')['ready'])
  q(a,'POST',pa+f'/trace/{tid}/move',{**move,'kind':'traspaso','quantity':'3','target_id':z,'request_key':'move'},409)
  delivery=q(a,'POST',path+'/convert')['id'];sale=pa+f'/documents/{delivery}'
  q(a,'POST',sale+'/dispatch',{'warehouse_id':w},409)
  q(a,'POST',pa+f'/trace/{tid}/hold',{'reason':'Inspección'})
  self.assertFalse(q(a,'GET',sale+f'/dispatch-plan?warehouse_id={w}')['ready'])
  q(a,'POST',pa+f'/trace/{tid}/release-hold',{'reason':'Inspección superada'})
  plan=q(a,'GET',sale+f'/dispatch-plan?warehouse_id={w}')
  self.assertTrue(plan['ready'])
  q(a,'POST',sale+'/dispatch',{'warehouse_id':w,'trace_mode':'fefo','fingerprint':plan['fingerprint']})
  self.assertEqual(q(a,'GET',pa+'/reservations'),[])
  self.assertEqual(q(a,'GET',sale+'/dispatch-trace')[0]['quantity'],6000)
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['available_qty'],2000)
  self.assertEqual(q(b,'GET',pb+'/reservations'),[])
