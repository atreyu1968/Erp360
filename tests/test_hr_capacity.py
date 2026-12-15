"""Repeatable, disposable multi-company capacity and restore scenario."""
from contextlib import closing as close_connection
from datetime import date,timedelta
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from unittest.mock import patch
from io import BytesIO
from reportlab.pdfgen import canvas
import os,json,sqlite3
import test_v03 as base
from deploy import snapshot
from hr_recovery import verify
import hr_private

class HRCapacity(base.V03):
 def test_capacity_and_restore(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  start=perf_counter();companies=[]
  for client,path in [(a,pa),(b,pb)]:
   co=int(path.rsplit('/',1)[1]);ep=path+'/hr'
   centers=[q(client,'POST',path+'/centers',{'code':str(n),'name':'Centro '+str(n)})['id'] for n in (1,2)]
   dep=q(client,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
   pos=q(client,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
   actor=q(client,'GET',path+'/users')[0]['id'];workers=[]
   with base.erp.db() as c:
    for n in range(50):
     z=centers[n%2]
     w=c.execute("INSERT INTO hr_workers(company_id,code,given_name,surnames,center_id,position_id) VALUES(?,?,?,?,?,?)",(co,'SIM-'+str(n).zfill(3),'Persona','Ficticia',z,pos)).lastrowid
     workers.append(w)
     c.execute("INSERT INTO hr_assignment_events(company_id,worker_id,revision,center_id,position_id,active,reason,created_by) VALUES(?,?,0,?,?,1,'Simulación',?)",(co,w,z,pos,actor))
     for day in range(20):
      stamp=(date(2025,3,1)+timedelta(days=day)).isoformat()
      for order,(kind,hour) in enumerate([('in','08:00'),('pause','12:00'),('resume','13:00'),('out','17:00')],1):
       ordinal=day*4+order
       c.execute("INSERT INTO hr_attendance_events(company_id,worker_id,center_id,ordinal,kind,occurred,actor,request_key,source) VALUES(?,?,?,?,?,?,?,?, 'supervisor')",(co,w,z,ordinal,kind,stamp+'T'+hour+':00.000000+00:00',actor,'synthetic-'+str(ordinal)))
   companies.append((client,ep,workers))
  query='?start=2025-03-01&end=2025-03-31&zone=UTC'
  started=perf_counter()
  def report(n):
   client,ep,_=companies[n%2]
   result=client.get(ep+'/reports'+query)
   return result.status_code,result.json()['totals']
  with ThreadPoolExecutor(max_workers=8) as pool:
   results=list(pool.map(report,range(16)))
  elapsed=perf_counter()-started
  for status,t in results:
   self.assertEqual(status,200)
   self.assertEqual(t['workers'],50);self.assertEqual(t['worked_seconds_closed'],50*20*8*3600)
  first=companies[0];second=companies[1]
  q(a,'GET',second[1]+'/workers/'+str(second[2][0]),status=403)
  q(a,'GET',first[1]+'/workers/'+str(second[2][0]),status=404)
  closing={'revision':0,'zone':'UTC','reason':'Cierre sintético'}
  path=first[1]+'/periods/2025-03'
  with ThreadPoolExecutor(max_workers=2) as pool:
   res=list(pool.map(lambda _:a.post(path+'/close',json=closing),range(2)))
  self.assertEqual(sorted(r.status_code for r in res),[200,409])
  key=Path(self.tmp.name)/'synthetic.key';hr_private.init_key(key)
  path=first[1]+'/workers/'+str(first[2][0])
  with patch.dict(os.environ,{'ERP_HR_PRIVATE_LAB':'1','ERP_HR_KEY_FILE':str(key)}):
   q(a,'PUT',path+'/private',{'revision':0,'data':{'document_type':'OTRO','document_number':'FICTICIO','social_security':'','address':'','iban':''}})
   out=BytesIO();pdf=canvas.Canvas(out);pdf.drawString(40,700,'Documento sintético');pdf.save()
   r=a.post(path+'/documents?category=contract',content=out.getvalue(),headers={'Content-Type':'application/pdf'})
   self.assertEqual(r.status_code,200)
   copy=Path(self.tmp.name)/'backup.sqlite3';restored=Path(self.tmp.name)/'restored.sqlite3'
   snapshot(base.erp.DB,copy);snapshot(copy,restored)
   verified=verify(restored);self.assertTrue(verified['ok'])
   self.assertEqual(verified['verified']['hr_private_records'],1)
   self.assertEqual(verified['verified']['hr_document_versions'],1)
   self.assertEqual(verified['verified']['hr_period_events'],1)
   with close_connection(sqlite3.connect(restored)) as c, c:
    self.assertEqual(c.execute('SELECT COUNT(*) FROM hr_attendance_events').fetchone()[0],8000)
   with self.assertRaises(sqlite3.ProgrammingError):c.execute('SELECT 1')
   restored.unlink()
  print('HR_CAPACITY '+json.dumps({'workers':100,'companies':2,'centers':4,'events':8000,'report_requests':16,'concurrent_readers':8,'report_batch_seconds':round(elapsed,3),'scenario_seconds':round(perf_counter()-start,3),'restore_verified':True}),flush=True)
