import test_v03 as base

class Valuation(base.V03):
 def test_fifo_pmp_transfer_and_unknown(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  z=q(a,'POST',pa+'/warehouses',{'code':'Z','name':'Sucursal'})['id']
  s=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Proveedor'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'30','tax':'7','cost':'5'})['id']
  for price in ['10','20']:
   i=q(a,'POST',pa+'/purchases',{'supplier_id':s,'warehouse_id':w,'lines':[{'product_id':p,'quantity':'10','price':price}]})['id']
   q(a,'POST',pa+f'/purchases/{i}/receive')
  d={'warehouse_id':w,'product_id':p,'reason':'Prueba'}
  q(a,'POST',pa+'/stock-move',{**d,'kind':'salida','quantity':'5'})
  v=q(a,'GET',pa+'/valuation')
  self.assertEqual((v['fifo_total'],v['pmp_total']),(25000,22500))
  q(a,'POST',pa+'/stock-move',{**d,'kind':'traspaso','quantity':'6','target_id':z})
  v=q(a,'GET',pa+'/valuation');by={x['warehouse_id']:x for x in v['rows']}
  self.assertEqual((by[w]['fifo_value'],by[z]['fifo_value']),(18000,7000))
  self.assertEqual((by[w]['pmp_value'],by[z]['pmp_value']),(13500,9000))
  q(a,'POST',pa+'/stock-move',{**d,'kind':'entrada','quantity':'1'})
  v=q(a,'GET',pa+'/valuation');self.assertIsNone(v['fifo_total']);self.assertIsNone(v['pmp_total'])
  self.assertEqual(v['fifo_known_total'],7000)
  q(a,'POST',pa+'/stock-move',{**d,'kind':'salida','quantity':'10'})
  q(a,'POST',pa+'/stock-move',{**d,'kind':'entrada','quantity':'2','unit_cost':'12'})
  v=q(a,'GET',pa+'/valuation');self.assertEqual((v['fifo_total'],v['pmp_total']),(9400,11400))
  self.assertEqual(q(b,'GET',pb+'/valuation')['rows'],[])
 def test_customer_return_original_cost(self):
  q=self.req;a=self.a;pa=self.pa
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'30','tax':'7','cost':'5'})['id']
  for price in ['10','20']:
   q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'10','unit_cost':price,'reason':'Inicial'})
  i=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':cl,'lines':[{'product_id':p,'quantity':'5'}]})['id']
  q(a,'POST',pa+f'/documents/{i}/dispatch',{'warehouse_id':w})
  mid=next(x['id'] for x in q(a,'GET',pa+'/returns')['origins'] if x['kind']=='expedicion')
  q(a,'POST',pa+'/returns',{'movement_id':mid,'quantity':'2','reason':'Devolución','request_key':'r1'})
  v=q(a,'GET',pa+'/valuation');self.assertEqual((v['fifo_total'],v['pmp_total']),(27000,25500))
