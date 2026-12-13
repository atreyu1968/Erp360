from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
from unittest.mock import patch
import sqlite3
import test_v03 as base
import hr_attendance

class Attendance(base.V03):
 def test_events_and_summary(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  ep=pa+'/hr';other=pb+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  p=ep+'/workers/'+str(w)+'/attendance'
  def punch(k,n,key,stamp):
   with patch.object(hr_attendance,'now',return_value=datetime.fromisoformat(stamp)):
    return q(a,'POST',p,{'kind':k,'ordinal':n,'request_key':key})
  d={'kind':'in','ordinal':0,'request_key':'entry-ficticia-0001'}
  q(a,'POST',p,{**d,'occurred':'2027-01-01'},422)
  q(a,'POST',p,{**d,'kind':'out'},409)
  q(b,'GET',p,status=403);q(b,'GET',other+'/workers/'+str(w)+'/attendance',status=404)
  with patch.object(hr_attendance,'now',return_value=datetime(2027,3,1,8,tzinfo=timezone.utc)):
   with ThreadPoolExecutor(max_workers=2) as pool:
    rs=list(pool.map(lambda _:a.post(p,json=d),range(2)))
   self.assertEqual([r.status_code for r in rs],[200,200])
   self.assertEqual(sorted(r.json()['replayed'] for r in rs),[False,True])
  q(a,'POST',p,{**d,'request_key':'otra-ficticia-0001'},409)
  punch('pause',1,'pause-ficticia-0002','2027-03-01T12:00:00+00:00')
  punch('resume',2,'resume-ficticia-0003','2027-03-01T13:00:00+00:00')
  punch('out',3,'salida-ficticia-0004','2027-03-01T17:00:00+00:00')
  q(a,'POST',ep+'/schedules',{'worker_id':w,'center_id':z,'day':'2027-03-01','start_min':480,'end_min':1020})
  s=p+'-summary?start=2027-03-01&end=2027-03-01&zone=Atlantic%2FCanary'
  x=q(a,'GET',s);self.assertEqual(x['worked_seconds_closed'],28800);self.assertEqual(x['planned_minutes'],540);self.assertEqual(x['difference_seconds'],-3600);self.assertFalse(x['incomplete_at_cutoff'])
  self.assertEqual(q(a,'GET',p)['total'],4)
  punch('in',4,'entry-ficticia-0005','2027-03-02T23:00:00+00:00')
  s=p+'-summary?start=2027-03-02&end=2027-03-02&zone=UTC'
  self.assertTrue(q(a,'GET',s)['incomplete_at_cutoff'])
  self.assertEqual(q(a,'GET',s)['worked_seconds_closed'],0)
  punch('out',5,'salida-ficticia-0006','2027-03-03T02:00:00+00:00')
  self.assertEqual(q(a,'GET',s)['worked_seconds_closed'],3600)
  self.assertEqual(q(a,'GET',p+'-summary?start=2027-03-03&end=2027-03-03&zone=UTC')['worked_seconds_closed'],7200)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM hr_attendance_events WHERE worker_id=?',(w,))
  uid=q(a,'POST',pa+'/users',{'email':'attendance-reader@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'attendance-reader@example.org','password':base.PW})
  q(self.v,'GET',p,status=403)
  per={k:'none' for k in base.erp.MODULES};per['rrhh']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',p);q(self.v,'POST',p,d,403)
