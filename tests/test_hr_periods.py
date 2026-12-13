from datetime import datetime
from unittest.mock import patch
from io import BytesIO
from openpyxl import load_workbook
import sqlite3
import test_v03 as base
import hr_attendance

class HRPeriods(base.V03):
 def test_closure_and_historical_exports(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb;ep=pa+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  i=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  p=ep+'/workers/'+str(i)+'/attendance'
  url=ep+'/periods/2025-03'
  d={'revision':0,'zone':'UTC','reason':'Cierre ficticio'}
  def punch(k,n,t,status=200):
   with patch.object(hr_attendance,'now',return_value=datetime.fromisoformat(t)):
    return q(a,'POST',p,{'kind':k,'ordinal':n,'request_key':'period-test-'+str(n)+'-ficticio'},status)
  punch('in',0,'2025-03-01T08:00:00+00:00')
  q(a,'POST',url+'/close',d,409)
  punch('out',1,'2025-03-01T16:00:00+00:00')
  q(b,'POST',url+'/close',d,403)
  q(a,'POST',ep+'/periods/2999-01/close',d,409)
  x=q(a,'POST',url+'/close',d)
  self.assertEqual(len(x['digest']),64)
  self.assertEqual(q(a,'GET',url)['state'],'closed')
  q(a,'POST',url+'/close',d,409)
  punch('in',2,'2025-03-02T08:00:00+00:00',409)
  q(b,'GET',url,status=403)
  q(b,'GET',url.replace(pa,pb,1)+'/export?revision=1',status=404)
  def excel(rev):
   r=a.get(url+'/export?revision='+str(rev))
   self.assertEqual(r.status_code,200)
   return load_workbook(BytesIO(r.content))
  self.assertEqual(excel(1)['Jornada']['D2'].value,28800)
  r=a.get(url+'/export?revision=1&format=pdf&worker_id='+str(i))
  self.assertEqual(r.status_code,200);self.assertTrue(r.content.startswith(b'%PDF-'))
  q(a,'POST',url+'/reopen',{'revision':0,'reason':'Prueba'},409)
  q(a,'POST',url+'/reopen',{'revision':1,'reason':'Prueba'})
  punch('in',2,'2025-03-02T08:00:00+00:00')
  punch('out',3,'2025-03-02T10:00:00+00:00')
  q(a,'POST',url+'/close',{'revision':2,'reason':'Nuevo cierre','zone':'Europe/Madrid'},409)
  q(a,'POST',url+'/close',{'revision':2,'reason':'Nuevo cierre','zone':'UTC'})
  self.assertEqual(excel(1)['Jornada']['D2'].value,28800)
  self.assertEqual(excel(3)['Jornada']['D2'].value,36000)
  self.assertEqual(q(a,'GET',url+'?export_revision=1')['workers'][0]['id'],i)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM hr_period_events')
