import sqlite3
from concurrent.futures import ThreadPoolExecutor
import test_v03 as base

class Payroll(base.V03):
 def test_draft_scope_and_stale(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb;ep=pa+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  k=q(a,'POST',ep+'/contracts',{'worker_id':w,'code':'CT1','kind':'Ficticio','start_date':'2025-01-01','end_date':'','weekly_minutes':2400,'reason':'Prueba'})['id']
  q(a,'POST',ep+'/contracts/'+str(k)+'/transition',{'revision':0,'state':'recorded','reason':'Prueba'})
  path=pa+'/payroll';period=ep+'/periods/2025-03'
  d={'month':'2025-03','worker_id':w,'contract_id':k,'period_revision':1}
  q(a,'POST',path,d,409)
  q(a,'POST',period+'/close',{'revision':0,'zone':'UTC','reason':'Prueba'})
  self.assertEqual(q(a,'GET',path+'/options?month=2025-03&worker_id='+str(w))['contracts'][0]['id'],k)
  q(b,'POST',path,d,403)
  q(a,'POST',path,{**d,'period_revision':0},409)
  with ThreadPoolExecutor(max_workers=2) as pool:
   rs=list(pool.map(lambda _:a.post(path,json=d),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  i=next(r.json()['id'] for r in rs if r.status_code==200)
  detail=q(a,'GET',path+'/'+str(i));self.assertIsNone(detail['inputs']['calculation']);self.assertFalse(detail['stale'])
  q(b,'GET',pb+'/payroll/'+str(i),status=404)
  q(a,'POST',period+'/reopen',{'revision':1,'reason':'Prueba'})
  self.assertTrue(q(a,'GET',path+'/'+str(i))['stale'])
  self.assertEqual(q(a,'GET',path+'/'+str(i))['digest'],detail['digest'])
  uid=q(a,'POST',pa+'/users',{'email':'payroll-reader@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'payroll-reader@example.org','password':base.PW})
  q(self.v,'GET',path+'?month=2025-03',status=403)
  per={x:'none' for x in base.erp.MODULES};per['nominas']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',path+'/'+str(i));q(self.v,'POST',path+'/'+str(i)+'/cancel',{'revision':0},403)
  q(a,'POST',path+'/'+str(i)+'/cancel',{'revision':0})
  q(a,'POST',period+'/close',{'revision':2,'zone':'UTC','reason':'Prueba'})
  j=q(a,'POST',path,{**d,'period_revision':3})['id']
  self.assertNotEqual(i,j)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_drafts')
