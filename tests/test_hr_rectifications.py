from datetime import datetime
from unittest.mock import patch
from fastapi.testclient import TestClient
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from openpyxl import load_workbook
import sqlite3
import test_v03 as base
import hr_attendance

class Rectifications(base.V03):
 def test_effective_hours_and_original(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb;ep=pa+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  p=ep+'/workers/'+str(w)
  q(a,'PUT',p+'/portal',{'revision':-1,'username':'rect-worker','password':base.PW,'enabled':True})
  v=TestClient(base.erp.app,headers=base.H);root='/api/worker'
  q(v,'POST',root+'/login',{'username':'rect-worker','password':base.PW})
  for k,n,t in [('in',0,'2025-03-01T08:30:00+00:00'),('pause',1,'2025-03-01T12:00:00+00:00'),('resume',2,'2025-03-01T13:00:00+00:00'),('out',3,'2025-03-01T17:00:00+00:00')]:
   with patch.object(hr_attendance,'now',return_value=datetime.fromisoformat(t)):
    q(v,'POST',root+'/attendance',{'kind':k,'ordinal':n,'request_key':'rectification-'+str(n)+'-test'})
  originals=q(v,'GET',root+'/attendance')['items']
  query='?start=2025-03-01&end=2025-03-01&zone=UTC'
  self.assertEqual(q(a,'GET',p+'/attendance-summary'+query)['worked_seconds_closed'],27000)
  def request(n,t):
   i=q(v,'POST',root+'/corrections',{'ordinal':n,'proposed_at':t,'reason':'time_error'})['id']
   path=ep+'/corrections/'+str(i)
   q(a,'POST',path+'/review',{'revision':0,'state':'accepted_for_review'})
   return path
  invalid=request(2,'2025-03-01T14:00:00+00:00')
  q(a,'POST',invalid+'/apply',{'revision':1},409)
  valid=request(1,'2025-03-01T08:00:00+00:00')
  q(b,'POST',valid+'/apply',{'revision':1},403)
  q(b,'POST',valid.replace(pa,pb,1)+'/apply',{'revision':1},404)
  with ThreadPoolExecutor(max_workers=2) as pool:
   rs=list(pool.map(lambda _:a.post(valid+'/apply',json={'revision':1}),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  self.assertEqual(q(v,'GET',root+'/attendance')['items'],originals)
  eff=q(v,'GET',root+'/effective-attendance')['items'][-1]
  self.assertEqual(eff['effective_at'],'2025-03-01T08:00:00.000000+00:00')
  self.assertEqual(eff['occurred'],'2025-03-01T08:30:00.000000+00:00')
  self.assertEqual(q(a,'GET',p+'/attendance-summary'+query)['worked_seconds_closed'],28800)
  self.assertEqual(q(a,'GET',ep+'/reports'+query)['totals']['worked_seconds_closed'],28800)
  res=a.get(ep+'/reports/export'+query);self.assertEqual(res.status_code,200)
  self.assertEqual(load_workbook(BytesIO(res.content))['Plantilla']['I2'].value,28800)
  self.assertEqual(q(a,'GET',ep+'/readiness')['issues']['accepted_not_applied'],1)
  q(v,'POST',root+'/corrections',{'ordinal':1,'proposed_at':'2025-03-01T07:50:00+00:00','reason':'time_error'},409)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM hr_applied_corrections')
