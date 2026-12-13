from datetime import datetime
from unittest.mock import patch
from io import BytesIO
from openpyxl import load_workbook
import test_v03 as base
import hr_attendance

class HRReports(base.V03):
 def test_indicators_and_export(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  ep=pa+'/hr';other=pb+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  zb=q(b,'POST',pb+'/centers',{'code':'HR','name':'Otra'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  p=ep+'/workers/'+str(w)+'/attendance'
  for k,n,t in [('in',0,'2027-03-01T08:00:00+00:00'),('pause',1,'2027-03-01T12:00:00+00:00'),('resume',2,'2027-03-01T13:00:00+00:00'),('out',3,'2027-03-01T17:00:00+00:00')]:
   with patch.object(hr_attendance,'now',return_value=datetime.fromisoformat(t)):
    q(a,'POST',p,{'kind':k,'ordinal':n,'request_key':'report-ficticio-'+str(n)})
  q(a,'POST',ep+'/schedules',{'worker_id':w,'center_id':z,'day':'2027-03-01','start_min':480,'end_min':1020})
  bal=ep+'/workers/'+str(w)+'/leave-balance/2027'
  q(a,'PUT',bal,{'days':30,'revision':-1})
  i=q(a,'POST',ep+'/leave',{'worker_id':w,'kind':'vacation','start_date':'2027-03-02','end_date':'2027-03-06'})['id']
  q(a,'POST',ep+'/leave/'+str(i)+'/transition',{'revision':0,'state':'approved'})
  q(a,'POST',ep+'/leave',{'worker_id':w,'kind':'permission','start_date':'2027-03-03','end_date':'2027-03-03'})
  k=q(a,'POST',ep+'/contracts',{'worker_id':w,'code':'CT1','kind':'Ficticio','start_date':'2027-01-01','end_date':'2027-03-04','weekly_minutes':2400,'reason':'Prueba'})['id']
  q(a,'POST',ep+'/contracts/'+str(k)+'/transition',{'revision':0,'state':'recorded','reason':'Prueba'})
  query='?start=2027-03-01&end=2027-03-04&zone=UTC'
  url=ep+'/reports'
  d=q(a,'GET',url+query);t=d['totals']
  self.assertEqual(t['workers'],1);self.assertEqual(t['planned_minutes'],540)
  self.assertEqual(t['worked_seconds_closed'],28800);self.assertEqual(t['difference_seconds'],-3600)
  self.assertEqual(t['vacation_days'],3);self.assertEqual(t['pending_requests'],1)
  self.assertEqual(t['ends_in_period'],1);self.assertEqual(t['permission_days'],0)
  self.assertEqual(d['expirations'][0]['code'],'CT1')
  q(a,'GET',url+query+'&center_id='+str(zb),status=404)
  q(b,'GET',url+query,status=403)
  self.assertEqual(q(b,'GET',other+'/reports'+query)['totals']['workers'],0)
  r=a.get(url+'/export'+query);self.assertEqual(r.status_code,200)
  book=load_workbook(BytesIO(r.content));self.assertEqual(book.sheetnames,['Identificación','Resumen','Plantilla','Vencimientos'])
  self.assertEqual(book['Plantilla']['A2'].value,'T1')
  self.assertEqual(book['Plantilla']['H2'].value,540)
  self.assertEqual(book['Plantilla']['I2'].value,28800)
  uid=q(a,'POST',pa+'/users',{'email':'report-reader@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'report-reader@example.org','password':base.PW})
  q(self.v,'GET',url+query,status=403)
  q(self.v,'GET',url+'/export'+query,status=403)
  per={k:'none' for k in base.erp.MODULES};per['rrhh']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',url+query)
