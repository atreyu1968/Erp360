"""Campaign declared costs, budget variance, reversals and tenant isolation."""
from datetime import datetime
from zoneinfo import ZoneInfo
import sqlite3
import test_v03 as base

class Costs(base.V03):
 def test_campaign_costs(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  today=datetime.now(ZoneInfo('Atlantic/Canary')).date().isoformat()
  admin=q(a,'GET',pa+'/users')[0]['id']
  i=q(a,'POST',pa+'/crm/campaigns',dict(code='MKT-C',name='Campaña económica',objective='Prueba',channel='mixta',start_date='2020-01-01',end_date='2099-12-31',budget_cents=50000,center_id=None,owner_id=admin,state='borrador',reason='Alta'))['id']
  url=pa+'/crm/campaigns/'+str(i)+'/costs'
  d=dict(campaign_revision=1,request_key='cost_key_000000001',date=today,category='publicidad',description='Publicidad digital',reference='Factura de prueba',amount_cents=30000)
  q(a,'POST',url,{**d,'amount_cents':-1},status=422)
  q(a,'POST',url,{**d,'campaign_revision':2},status=409)
  result=q(a,'POST',url,d);j=result['id']
  self.assertFalse(result['repeated'])
  self.assertEqual(q(a,'POST',url,d),dict(id=j,repeated=True))
  q(a,'POST',url,{**d,'amount_cents':30001},status=409)
  q(a,'POST',url,{**d,'request_key':'cost_key_000000002','category':'personal','amount_cents':25000})
  t=q(a,'GET',url)['totals']
  self.assertEqual((t['net_cents'],t['remaining_cents'],t['consumed_bp'],t['over_budget']),(55000,-5000,11000,True))
  self.assertEqual(q(a,'GET',url+'?category=personal')['count'],1)
  r=dict(campaign_revision=1,request_key='cost_key_000000003',date=today,reason='Factura incorrecta')
  v=q(a,'POST',url+'/'+str(j)+'/reverse',r)
  self.assertEqual(q(a,'POST',url+'/'+str(j)+'/reverse',r),dict(id=v['id'],repeated=True))
  q(a,'POST',url+'/'+str(j)+'/reverse',{**r,'request_key':'cost_key_000000004'},status=409)
  q(a,'POST',url+'/'+str(v['id'])+'/reverse',{**r,'request_key':'cost_key_000000005'},status=422)
  t=q(a,'GET',url)['totals']
  self.assertEqual((t['net_cents'],t['gross_cents'],t['reversed_cents'],t['remaining_cents'],t['consumed_bp']),(25000,55000,30000,25000,5000))
  self.assertEqual(t['categories']['publicidad'],0)
  self.assertFalse(t['over_budget'])
  q(b,'GET',url,status=403)
  q(b,'GET',pb+'/crm/campaigns/'+str(i)+'/costs',status=404)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_campaign_costs WHERE id=?',(j,))
