import test_v03 as base
from datetime import date
from recurring import next_period

class Recurring(base.V03):
 def test_group_and_recurring(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  today=date.today().isoformat()
  sid=q(a,'POST',pa+'/billing/series',{'code':'F','label':'General','year':date.today().year,'kind':'ordinaria'})['id']
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'100','tax':'7'})['id']
  def doc():return q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':c,'lines':[{'product_id':p,'quantity':'1'}]})['id']
  x,y,z=doc(),doc(),doc()
  data={'source_ids':[y,x],'series_id':sid}
  i=q(a,'POST',pa+'/billing/group',data)['id']
  self.assertTrue(q(a,'POST',pa+'/billing/group',data)['replayed'])
  q(a,'POST',pa+'/billing/preparations',{'source_id':y,'series_id':sid},409)
  q(a,'POST',pa+'/billing/group',{'source_ids':[x,z],'series_id':sid},409)
  self.assertEqual([v['id'] for v in q(a,'GET',pa+'/billing/sources')],[z])
  snap=q(a,'GET',pa+f'/billing/preparations/{i}')
  self.assertEqual(snap['source_ids'],[x,y]);self.assertEqual(snap['totals']['total'],21400)
  q(b,'GET',pb+f'/billing/preparations/{i}',status=404)
  contract={'label':'Servicio mensual','contact_id':c,'series_id':sid,'start_date':today,'frequency':1,'lines':[{'description':'Servicio','quantity':'1','price':'50','tax':'7'}]}
  k=q(a,'POST',pa+'/billing/contracts',contract)['id']
  path=pa+f'/billing/contracts/{k}'
  q(a,'PUT',path+'/status',{'active':False})
  q(a,'POST',path+'/generate',{'period':today},409)
  q(a,'PUT',path+'/status',{'active':True})
  j=q(a,'POST',path+'/generate',{'period':today})['id']
  self.assertTrue(q(a,'POST',path+'/generate',{'period':today})['replayed'])
  snap=q(a,'GET',pa+f'/billing/preparations/{j}')
  self.assertEqual(snap['totals']['total'],5350);self.assertIsNone(snap['number']);self.assertEqual(snap['contract_id'],k)
  self.assertEqual(q(a,'GET',pa+'/billing/contracts')['contracts'][0]['next_date'],next_period(date.today(),1,date.today().day))
  q(b,'POST',pb+f'/billing/contracts/{k}/generate',{'period':today},404)
 def test_anchor(self):
  self.assertEqual(next_period(date(2027,1,31),1,31),'2027-02-28')
  self.assertEqual(next_period(date(2027,2,28),1,31),'2027-03-31')
