import test_v03 as base

class Reservations(base.V03):
 def test_reserve_and_dispatch(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  z=q(a,'POST',pa+'/warehouses',{'code':'Z','name':'Sucursal'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'30','tax':'7','cost':'5'})['id']
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'10','reason':'Inicial'})
  q(a,'PUT',pa+'/stock-policy',{'warehouse_id':w,'product_id':p,'safety_qty':'1','min_qty':'2','reorder_qty':'5','max_qty':'20','lead_days':3})
  def order(n):return q(a,'POST',pa+'/documents',{'kind':'pedido','contact_id':cl,'lines':[{'product_id':p,'quantity':str(n)}]})['id']
  i=order(6);j=order(5)
  path=pa+f'/documents/{i}/reserve';data={'warehouse_id':w}
  res=q(a,'POST',path,data);rid=res['id']
  self.assertTrue(q(a,'POST',path,data)['replayed'])
  q(a,'POST',pa+f'/documents/{j}/reserve',data,409)
  row=q(a,'GET',pa+'/stock')[0]
  self.assertEqual((row['quantity'],row['reserved_qty'],row['available_qty']),(10000,6000,4000))
  self.assertEqual(q(a,'GET',pa+'/planning')['rows'][0]['suggested_qty'],16000)
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'salida','quantity':'5','reason':'No libre'},409)
  lot=q(a,'POST',pa+'/trace',{'product_id':p,'kind':'lote','code':'L1'})['id']
  q(a,'POST',pa+f'/trace/{lot}/move',{'warehouse_id':w,'kind':'asignar','quantity':'5','reason':'No libre','request_key':'trace'},409)
  q(b,'POST',pb+f'/reservations/{rid}/release',status=404)
  delivery=q(a,'POST',pa+f'/documents/{i}/convert')['id']
  q(a,'POST',pa+f'/documents/{delivery}/dispatch',{'warehouse_id':z},409)
  self.assertEqual(len(q(a,'GET',pa+'/reservations')),1)
  q(a,'POST',pa+f'/documents/{delivery}/dispatch',data)
  self.assertEqual(q(a,'GET',pa+'/reservations'),[])
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['available_qty'],4000)
  q(a,'POST',path,data,409)
  k=order(4);r=q(a,'POST',pa+f'/documents/{k}/reserve',data)['id']
  q(a,'POST',pa+f'/reservations/{r}/release')
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['available_qty'],4000)
  self.assertEqual(q(b,'GET',pb+'/reservations'),[])
