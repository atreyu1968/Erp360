from concurrent.futures import ThreadPoolExecutor
import sqlite3
import test_v03 as base

class Leave(base.V03):
 def test_leave_balance_and_overlap(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  ep=pa+'/hr';other=pb+'/hr'
  center=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':center,'position_id':pos,'reason':'Inicial'})['id']
  bal=ep+'/workers/'+str(w)+'/leave-balance/2027'
  self.assertFalse(q(a,'GET',bal)['configured'])
  d={'worker_id':w,'kind':'vacation','start_date':'2027-01-01','end_date':'2027-01-05'}
  q(a,'POST',ep+'/leave',{**d,'end_date':'2028-01-01'},422)
  q(a,'POST',ep+'/leave',{**d,'reason':'no'},422)
  q(b,'POST',other+'/leave',d,404)
  i=q(a,'POST',ep+'/leave',d)['id'];path=ep+'/leave/'+str(i)
  t={'state':'approved','revision':0}
  q(a,'POST',path+'/transition',t,409)
  q(a,'PUT',bal,{'days':10,'revision':-1})
  q(a,'PUT',bal,{'days':10,'revision':-1},409)
  j=q(a,'POST',ep+'/leave',{**d,'kind':'permission','start_date':'2027-01-05','end_date':'2027-01-06'})['id']
  p2=ep+'/leave/'+str(j)+'/transition'
  with ThreadPoolExecutor(max_workers=2) as pool:
   rs=list(pool.map(lambda p:a.post(p,json=t),[path+'/transition',p2]))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  if q(a,'GET',path)['request']['state']=='pending':
   q(a,'POST',p2,{'state':'cancelled','revision':1})
   q(a,'POST',path+'/transition',t)
  self.assertEqual(q(a,'GET',bal)['available'],5)
  q(a,'PUT',bal,{'days':4,'revision':0},409)
  k=q(a,'POST',ep+'/leave',{**d,'start_date':'2027-02-01','end_date':'2027-02-06'})['id']
  q(a,'POST',ep+'/leave/'+str(k)+'/transition',t,409)
  q(a,'POST',path+'/transition',{'state':'cancelled','revision':1})
  self.assertEqual(q(a,'GET',bal)['available'],10)
  q(a,'POST',ep+'/leave/'+str(k)+'/transition',t)
  self.assertEqual(q(a,'GET',bal)['available'],4)
  self.assertEqual(q(a,'GET',ep+'/leave?year=2027&state=approved')['total'],1)
  q(b,'GET',path,status=403);q(b,'GET',other+'/leave/'+str(i),status=404)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM hr_leave_events WHERE request_id=?',(i,))
  uid=q(a,'POST',pa+'/users',{'email':'leave-reader@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'leave-reader@example.org','password':base.PW})
  q(self.v,'GET',path,status=403)
  per={k:'none' for k in base.erp.MODULES};per['rrhh']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',path);q(self.v,'POST',ep+'/leave',d,403)
