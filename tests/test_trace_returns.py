import test_v03 as base

class TraceReturns(base.V03):
 def test_traced_receipt_and_returns(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  s=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Proveedor'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'30','tax':'7','cost':'5'})['id']
  tid=q(a,'POST',pa+'/trace',{'product_id':p,'kind':'lote','code':'L1'})['id']
  sid=q(a,'POST',pa+'/trace',{'product_id':p,'kind':'serie','code':'S1'})['id']
  order=q(a,'POST',pa+'/purchases',{'supplier_id':s,'warehouse_id':w,'lines':[{'product_id':p,'quantity':'10'}]})['id']
  path=pa+f'/purchases/{order}';line=q(a,'GET',path)['lines'][0]['id']
  d={'request_key':'receipt','lines':[{'line_id':line,'quantity':'10','allocations':[{'trace_id':tid,'quantity':'6'},{'trace_id':sid,'quantity':'1'}]}]}
  q(a,'POST',path+'/receipts',d)
  self.assertTrue(q(a,'POST',path+'/receipts',d)['replayed'])
  hist=q(a,'GET',path+'/receipt-trace')
  self.assertEqual(len(hist),2);mid=hist[0]['movement_id']
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['available_qty'],3000)
  q(a,'POST',pa+'/returns',{'movement_id':mid,'quantity':'1','reason':'Prueba','request_key':'ordinary'},409)
  ret={'movement_id':mid,'reason':'Proveedor','request_key':'supplier','allocations':[{'trace_id':tid,'quantity':'2'}],'untraced_quantity':'1'}
  q(a,'POST',pa+'/returns/traced',ret);self.assertTrue(q(a,'POST',pa+'/returns/traced',ret)['replayed'])
  opt=q(a,'GET',pa+f'/returns/{mid}/trace-options')
  self.assertEqual(opt['untraced_remaining'],2000)
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],7000)
  i=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':cl,'lines':[{'product_id':p,'quantity':'6'}]})['id']
  sale=pa+f'/documents/{i}'
  plan=q(a,'GET',sale+f'/dispatch-plan?warehouse_id={w}')
  q(a,'POST',sale+'/dispatch',{'warehouse_id':w,'trace_mode':'fefo','fingerprint':plan['fingerprint']})
  hist=q(a,'GET',sale+'/dispatch-trace');m=hist[0]['movement_id']
  d={'movement_id':m,'reason':'Cliente','request_key':'customer','allocations':[{'trace_id':sid,'quantity':'1'}],'untraced_quantity':'1'}
  q(a,'POST',pa+'/returns/traced',d)
  self.assertTrue(q(a,'POST',pa+'/returns/traced',d)['replayed'])
  q(a,'POST',pa+'/returns/traced',{**d,'request_key':'over'},409)
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],3000)
  q(b,'GET',pb+f'/returns/{m}/trace-options',status=404)
