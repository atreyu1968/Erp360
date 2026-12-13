from fastapi.testclient import TestClient
import test_v03 as base
from deploy import SCHEMA as EXPECTED_SCHEMA
import sqlite3

class Portal(base.V03):
 def test_isolation_and_revocation(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  ep=pa+'/hr';other=pb+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  def worker(code):return q(a,'POST',ep+'/workers',{'code':code,'given_name':'Persona','surnames':code,'center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  i,j=worker('T1'),worker('T2');p=ep+'/workers/'+str(i)+'/portal';p2=ep+'/workers/'+str(j)+'/portal'
  d={'revision':-1,'username':'worker-one','password':base.PW,'enabled':True}
  q(b,'PUT',p,d,403);q(b,'PUT',other+'/workers/'+str(i)+'/portal',d,404)
  q(a,'PUT',p,d);q(a,'PUT',p2,d,409);q(a,'PUT',p2,{**d,'username':'worker-two'})
  v=TestClient(base.erp.app,headers=base.H);v2=TestClient(base.erp.app,headers=base.H)
  root='/api/worker';q(v,'GET',root+'/me',status=401);q(a,'GET',root+'/me',status=401)
  q(v,'POST',root+'/login',{'username':'worker-one','password':base.PW})
  q(v2,'POST',root+'/login',{'username':'worker-two','password':base.PW})
  self.assertEqual(q(v,'GET',root+'/me')['code'],'T1')
  q(v,'GET','/api/me',status=401);q(v,'GET',ep+'/workers',status=401)
  self.assertEqual(q(v,'GET',root+'/me?worker_id='+str(j))['code'],'T1')
  punch={'kind':'in','ordinal':0,'request_key':'portal-ficticio-0001'}
  q(v,'POST',root+'/attendance',{**punch,'worker_id':j},422)
  x=q(v,'POST',root+'/attendance',punch);self.assertEqual(x['event']['source'],'worker')
  self.assertTrue(q(v,'POST',root+'/attendance',punch)['replayed'])
  self.assertEqual(q(v2,'GET',root+'/attendance')['total'],0)
  self.assertEqual(q(a,'GET',ep+'/workers/'+str(i)+'/attendance')['items'][0]['source'],'worker')
  q(a,'POST',ep+'/schedules',{'worker_id':i,'center_id':z,'day':'2027-03-01','start_min':480,'end_min':720})
  self.assertEqual(q(v,'GET',root+'/schedules?start=2027-03-01&end=2027-03-31')['total'],1)
  self.assertEqual(q(v2,'GET',root+'/schedules?start=2027-03-01&end=2027-03-31')['total'],0)
  req={'kind':'vacation','start_date':'2027-03-02','end_date':'2027-03-03'}
  q(v,'POST',root+'/leave',{**req,'worker_id':j},422)
  k=q(v,'POST',root+'/leave',req)['id']
  self.assertEqual(q(v,'GET',root+'/leave?year=2027')['total'],1)
  self.assertEqual(q(v2,'GET',root+'/leave?year=2027')['total'],0)
  self.assertEqual(q(a,'GET',ep+'/leave/'+str(k))['request']['worker_id'],i)
  q(v,'POST',ep+'/leave/'+str(k)+'/transition',{'revision':0,'state':'approved'},401)
  with base.erp.db() as c:
   actor=c.execute('SELECT actor_id FROM hr_portal_accounts WHERE worker_id=?',(i,)).fetchone()[0]
   email=c.execute('SELECT email FROM users WHERE id=?',(actor,)).fetchone()[0]
   self.assertEqual(c.execute('SELECT COUNT(*) FROM memberships WHERE user_id=?',(actor,)).fetchone()[0],0)
  q(a,'POST',pa+'/users',{'email':email,'role':'admin','password':base.PW},409)
  q(a,'PUT',p,{**d,'revision':0,'password':'','enabled':False})
  q(v,'GET',root+'/me',status=401)
  q(v,'POST',root+'/login',{'username':'worker-one','password':base.PW},401)
  q(v2,'POST',root+'/logout',{});q(v2,'GET',root+'/me',status=401)
 def test_migration_preserves_supervisor_records(self):
  # Recreate an original schema-65 attendance table with a real synthetic event.
  q=self.req;a=self.a;pa=self.pa;ep=pa+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  p=ep+'/workers/'+str(w)+'/attendance'
  original=q(a,'POST',p,{'kind':'in','ordinal':0,'request_key':'migration-test-0001'})['event']
  with base.erp.db() as c:
   saved=[tuple(x) for x in c.execute('SELECT * FROM hr_attendance_events')]
   sql=c.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='hr_attendance_events'").fetchone()[0]
   triggers=[x[0] for x in c.execute("SELECT sql FROM sqlite_master WHERE type='trigger' AND tbl_name='hr_attendance_events'")]
   c.execute('DROP TABLE hr_qr_redemptions')
   c.execute('DROP TABLE hr_qr_challenges')
   c.execute('DROP TABLE hr_qr_terminals')
   c.execute('DROP VIEW hr_effective_attendance')
   c.execute('DROP TABLE hr_applied_corrections')
   c.execute('DROP TABLE hr_correction_requests')
   c.execute('DROP TABLE hr_attendance_events')
   c.execute(sql.replace("CHECK(source IN ('supervisor','worker'))","CHECK(source='supervisor')"))
   c.executemany('INSERT INTO hr_attendance_events VALUES(?,?,?,?,?,?,?,?,?,?)',saved)
   for t in triggers:c.execute(t)
   c.execute('PRAGMA user_version=65')
  base.erp.init();base.erp.init()
  with base.erp.db() as c:
   self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],EXPECTED_SCHEMA)
   self.assertIn("CHECK(source IN ('supervisor','worker'))",c.execute("SELECT sql FROM sqlite_master WHERE name='hr_attendance_events'").fetchone()[0])

  self.assertEqual(q(a,'GET',p)['items'][0],original)
