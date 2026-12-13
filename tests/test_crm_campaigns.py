"""Campaign lifecycle, history and tenant boundaries."""
import sqlite3
import test_v03 as base

class Campaigns(base.V03):
 def test_campaign_registry(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  admin=q(a,'GET',pa+'/users')[0]['id'];foreign=q(b,'GET',pb+'/users')[0]['id']
  root=pa+'/crm/campaigns'
  d=dict(code='MKT-01',name='Campaña invierno',objective='Generar oportunidades',channel='mixta',start_date='2026-12-01',end_date='2027-01-31',budget_cents=500000,center_id=None,owner_id=admin,state='borrador',reason='Alta')
  q(a,'POST',root,{**d,'owner_id':foreign},status=409)
  q(a,'POST',root,{**d,'end_date':'2026-11-30'},status=422)
  q(a,'POST',root,{**d,'state':'activa'},status=422)
  i=q(a,'POST',root,d)['id'];url=root+'/'+str(i)
  q(a,'POST',root,{**d,'code':'mkt-01'},status=409)
  self.assertEqual(q(a,'GET',root+'?q=invierno')['budget_cents'],500000)
  self.assertEqual(q(a,'GET',root+'?state=activa')['count'],0)
  self.assertEqual(q(b,'GET',pb+'/crm/campaigns')['count'],0)
  q(b,'GET',url,status=403)
  q(b,'GET',pb+'/crm/campaigns/'+str(i),status=404)
  x={k:v for k,v in d.items() if k!='code'}
  q(a,'PUT',url,{**x,'revision':1,'state':'activa'},status=409)
  q(a,'PUT',url,{**x,'revision':1,'state':'planificada','owner_id':None},status=422)
  q(a,'PUT',url,{**x,'revision':1,'state':'planificada'})
  q(a,'PUT',url,{**x,'revision':1,'state':'planificada'},status=409)
  q(a,'PUT',url,{**x,'revision':2,'state':'activa'})
  q(a,'PUT',url,{**x,'revision':3,'state':'pausada'})
  q(a,'PUT',url,{**x,'revision':4,'state':'finalizada','budget_cents':0},status=422)
  q(a,'PUT',url,{**x,'revision':4,'state':'finalizada'})
  q(a,'PUT',url,{**x,'revision':5,'state':'activa'},status=409)
  self.assertEqual(len(q(a,'GET',url)['history']),5)
  uid=q(a,'POST',pa+'/users',{'email':'campaign@example.org','password':base.PW,'role':'ventas'})['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='write';per['clientes']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'ventas','permissions':per})
  q(v,'POST','/api/login',{'email':'campaign@example.org','password':base.PW})
  q(v,'GET',root);q(v,'POST',root,{**d,'code':'OTHER'},status=403)
  q(a,'PUT',pa+'/crm/scope-policy',dict(mode='assigned',revision=0,reason='Seguridad'))
  q(v,'GET',root,status=403)
  q(v,'GET',url,status=403)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_campaign_events WHERE campaign_id=?',(i,))
