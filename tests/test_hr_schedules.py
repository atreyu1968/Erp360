from concurrent.futures import ThreadPoolExecutor
import sqlite3
import test_v03 as base

class Schedules(base.V03):
 def test_schedule_conflicts_and_calendar(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  ep=pa+'/hr';other=pb+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  zb=q(b,'POST',pb+'/centers',{'code':'HR','name':'Otra'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  day='2027-03-01';d={'worker_id':w,'center_id':z,'day':day,'start_min':480,'end_min':720}
  p=ep+'/schedules';cal=ep+'/calendar-days'
  q(a,'POST',p,{**d,'center_id':zb},404)
  q(b,'POST',other+'/schedules',d,404)
  q(a,'POST',p,{**d,'end_min':True},422)
  q(a,'POST',p,{**d,'end_min':100},422)
  c={'center_id':z,'day':day,'label':'Cierre ficticio','closed':True,'revision':-1}
  q(a,'PUT',cal,c);q(a,'POST',p,d,409)
  q(a,'PUT',cal,{**c,'closed':False,'revision':0})
  with ThreadPoolExecutor(max_workers=2) as pool:
   rs=list(pool.map(lambda _:a.post(p,json=d),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  i=next(r.json()['id'] for r in rs if r.status_code==200)
  j=q(a,'POST',p,{**d,'start_min':780,'end_min':1020})['id']
  q(a,'POST',p,{**d,'start_min':600,'end_min':800},409)
  q(a,'PUT',cal,{**c,'revision':1},409)
  url=p+'?start=2027-03-01&end=2027-03-31'
  self.assertEqual(q(a,'GET',url)['planned_minutes'],480)
  self.assertEqual(q(a,'GET',url+'&center_id='+str(z))['total'],2)
  q(b,'GET',url,status=403)
  q(b,'GET',other+'/schedules?start=2027-03-01&end=2027-03-31&worker_id='+str(w),status=404)
  leave=q(a,'POST',ep+'/leave',{'worker_id':w,'kind':'permission','start_date':day,'end_date':day})['id']
  lp=ep+'/leave/'+str(leave)+'/transition'
  q(a,'POST',lp,{'state':'approved','revision':0},409)
  q(b,'POST',other+'/schedules/'+str(i)+'/cancel',{'revision':0},404)
  for k in (i,j):q(a,'POST',p+'/'+str(k)+'/cancel',{'revision':0})
  self.assertEqual(q(a,'GET',url)['planned_minutes'],0)
  q(a,'POST',lp,{'state':'approved','revision':0})
  q(a,'POST',p,d,409)
  q(a,'POST',lp,{'state':'cancelled','revision':1})
  q(a,'PUT',cal,{**c,'revision':1})
  q(a,'POST',p,d,409)
  self.assertEqual(q(a,'GET',cal+'?center_id='+str(z)+'&start='+day+'&end='+day)[0]['closed'],1)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM hr_shifts WHERE id=?',(i,))
  uid=q(a,'POST',pa+'/users',{'email':'schedule-reader@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'schedule-reader@example.org','password':base.PW})
  q(self.v,'GET',url,status=403)
  per={k:'none' for k in base.erp.MODULES};per['rrhh']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',url);q(self.v,'POST',p,d,403)
