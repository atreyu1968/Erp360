import sqlite3
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
import test_v03 as base
import app as erp

class B2BLab(base.V03):
 def create(self,region='IGIC'):
  i=self.req(self.a,'POST',self.pa+'/billing/issuance-lab',{'request_key':'b2b-issue-'+region+'-0001','region':region,'base_cents':10000})['id']
  ep=self.pa+'/billing/issuance-lab/'+str(i)+'/b2b'
  return i,ep,self.req(self.a,'GET',ep)
 def event(self,s,kind,key,amount=0,reason=''):
  return {'request_key':'b2b-event-'+key+'-0001','revision':s['revision'],'kind':kind,'effective_date':s['issued'],'amount_cents':amount,'reason':reason}
 def test_lifecycle(self):
  q=self.req;a,b=self.a,self.b
  for region,total in [('IGIC',10700),('IVA',12100)]:
   i,ep,s=self.create(region);self.assertEqual(s['total_cents'],total);self.assertFalse(s['transmission'])
   accepted=self.event(s,'aceptada','accept-'+region);t=q(a,'POST',ep,accepted)['state']
   self.assertEqual(t['commercial_status'],'aceptada')
   self.assertTrue(q(a,'POST',ep,accepted)['replayed'])
   q(a,'POST',ep,{**accepted,'kind':'pago_parcial','amount_cents':100},409)
   q(a,'POST',ep,self.event(s,'pago_parcial','stale-'+region,500),409)
   q(a,'POST',ep,self.event(t,'pago_parcial','overflow-'+region,total),422)
   t=q(a,'POST',ep,self.event(t,'pago_parcial','part-'+region,500))['state']
   self.assertEqual(t['outstanding_cents'],total-500)
   q(a,'POST',ep,self.event(t,'pago_completo','wrong-'+region,total),422)
   t=q(a,'POST',ep,self.event(t,'pago_completo','full-'+region,total-500))['state']
   self.assertEqual((t['paid_cents'],t['outstanding_cents'],t['payment_status'],t['revision']),(total,0,'pagada',3))
   self.assertFalse(t['accounting_posted']);self.assertFalse(t['official_validation'])
   q(a,'POST',ep,self.event(t,'pago_completo','extra-'+region,1),409)
   q(b,'GET',ep,status=403);q(b,'POST',ep,self.event(t,'pago_completo','other-'+region,1),403)
   q(b,'GET',ep.replace(self.pa,self.pb),status=404)
   q(a,'POST',ep.removesuffix('/b2b')+'/cancel',{'request_key':'b2b-cancel-'+region+'-0001','reason':'error_simulado'})
   t=q(a,'GET',ep);self.assertTrue(t['cancelled']);self.assertEqual(t['revision'],3);self.assertEqual(t['allowed_events'],[])
   q(a,'POST',ep,self.event(t,'pago_completo','cancelled-'+region,1),409)
  with erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('UPDATE b2b_lab_events SET amount_cents=0')
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM b2b_lab_events')
 def test_rejection_permissions_and_dates(self):
  q=self.req;a=self.a
  _,ep,s=self.create()
  q(a,'POST',ep,self.event(s,'rechazada','no-reason'),422)
  q(a,'POST',ep,{**self.event(s,'aceptada','future'),'effective_date':'9999-12-31'},422)
  q(a,'POST',ep,{**self.event(s,'aceptada','past'),'effective_date':'2000-01-01'},422)
  q(a,'POST',ep,{**self.event(s,'aceptada','invalid'),'amount_cents':True},422)
  q(a,'POST',self.pa+'/users',{'email':'reader@example.org','password':base.PW,'role':'consulta'})
  q(self.v,'POST','/api/login',{'email':'reader@example.org','password':base.PW})
  q(self.v,'GET',ep,status=403);q(self.v,'POST',ep,self.event(s,'aceptada','reader'),403)
  t=q(a,'POST',ep,self.event(s,'rechazada','reject',reason='Desacuerdo ficticio'))['state']
  self.assertEqual(t['commercial_status'],'rechazada');self.assertEqual(t['allowed_events'],[])
  q(a,'POST',ep,self.event(t,'pago_parcial','after-reject',100),409)
 def test_concurrent_payments(self):
  _,ep,s=self.create();clients=[TestClient(erp.app,headers=base.H) for _ in range(2)]
  for client in clients:self.req(client,'POST','/api/login',{'email':'a@example.org','password':base.PW})
  def submit(n):return clients[n].post(ep,json=self.event(s,'pago_parcial','race-'+str(n),6000)).status_code
  with ThreadPoolExecutor(max_workers=2) as pool:codes=list(pool.map(submit,range(2)))
  self.assertEqual(sorted(codes),[200,409])
  t=self.req(self.a,'GET',ep);self.assertEqual((t['paid_cents'],t['revision']),(6000,1))
