import test_v03 as base

class DocumentTrace(base.V03):
 def test_fefo(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'30','tax':'7','cost':'5'})['id']
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'10','reason':'Inicial'})
  ids={}
  for code,expires,n in [('expired','2000-01-01',2),('later','2099-12-01',3),('early','2099-01-01',3)]:
   tid=q(a,'POST',pa+'/trace',{'product_id':p,'kind':'lote','code':code,'expires':expires})['id'];ids[code]=tid
   q(a,'POST',pa+f'/trace/{tid}/move',{'warehouse_id':w,'kind':'asignar','quantity':str(n),'reason':'Identificar','request_key':code})
  i=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':cl,'lines':[{'product_id':p,'quantity':'7'}]})['id']
  path=pa+f'/documents/{i}'
  plan=q(a,'GET',path+f'/dispatch-plan?warehouse_id={w}')
  self.assertTrue(plan['ready'])
  self.assertEqual([x['code'] for x in plan['lines'][0]['allocations']],['early','later'])
  self.assertEqual(plan['lines'][0]['untraced'],1000)
  d={'warehouse_id':w,'trace_mode':'fefo','fingerprint':plan['fingerprint']}
  q(a,'POST',path+'/dispatch',{**d,'fingerprint':'wrong'},409)
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],10000)
  q(a,'POST',path+'/dispatch',d)
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],3000)
  hist=q(a,'GET',path+'/dispatch-trace')
  self.assertEqual({x['code']:x['quantity'] for x in hist},{'early':3000,'later':3000})
  self.assertEqual(q(a,'GET',pa+'/trace')['balances'][0]['trace_id'],ids['expired'])
  q(a,'POST',path+'/dispatch',d,409)
  q(b,'GET',pb+f'/documents/{i}/dispatch-trace',status=404)
  mid=hist[0]['movement_id']
  q(a,'POST',pa+'/returns',{'movement_id':mid,'quantity':'1','reason':'Devolución','request_key':'r'},409)
  i2=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':cl,'lines':[{'product_id':p,'quantity':'2'}]})['id']
  v=q(a,'GET',pa+f'/documents/{i2}/dispatch-plan?warehouse_id={w}')
  self.assertFalse(v['ready'])
  self.assertEqual(v['lines'][0]['shortage'],1000)
