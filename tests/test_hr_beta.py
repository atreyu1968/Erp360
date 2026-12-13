from fastapi.testclient import TestClient
import test_v03 as base
import sqlite3

class HRBeta(base.V03):
 def test_review_preserves_original(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb;ep=pa+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  p=ep+'/workers/'+str(w)
  q(a,'PUT',p+'/portal',{'revision':-1,'username':'beta-worker','password':base.PW,'enabled':True})
  v=TestClient(base.erp.app,headers=base.H)
  root='/api/worker';q(v,'POST',root+'/login',{'username':'beta-worker','password':base.PW})
  original=q(v,'POST',root+'/attendance',{'kind':'in','ordinal':0,'request_key':'beta-ficticio-001'})['event']
  d={'ordinal':1,'proposed_at':'2025-01-01T08:00:00+00:00','reason':'time_error'}
  q(v,'POST',root+'/corrections',{**d,'ordinal':999},404)
  q(v,'POST',root+'/corrections',{**d,'proposed_at':'2025-01-01T08:00:00'},422)
  i=q(v,'POST',root+'/corrections',d)['id']
  q(v,'POST',root+'/corrections',d,409)
  self.assertEqual(q(v,'GET',root+'/corrections')['total'],1)
  q(b,'GET',ep+'/corrections',status=403)
  q(b,'POST',pb+'/hr/corrections/'+str(i)+'/review',{'revision':0,'state':'accepted_for_review'},404)
  ready=q(a,'GET',ep+'/readiness')
  self.assertFalse(ready['production_ready']);self.assertEqual(ready['issues']['pending_corrections'],1)
  self.assertEqual(ready['issues']['open_sessions'],1)
  r=q(a,'POST',ep+'/corrections/'+str(i)+'/review',{'revision':0,'state':'accepted_for_review'})
  self.assertFalse(r['applied'])
  q(a,'POST',ep+'/corrections/'+str(i)+'/review',{'revision':0,'state':'rejected'},409)
  self.assertEqual(q(v,'GET',root+'/attendance')['items'][0],original)
  self.assertEqual(q(v,'GET',root+'/corrections')['items'][0]['state'],'accepted_for_review')
  self.assertEqual(q(a,'GET',ep+'/readiness')['issues']['accepted_not_applied'],1)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM hr_correction_requests WHERE id=?',(i,))
