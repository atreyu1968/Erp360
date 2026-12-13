from fastapi.testclient import TestClient
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import base64,sqlite3
import test_v03 as base
import hr_qr

class QR(base.V03):
 def test_center_expiry_revocation_and_replay(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb;ep=pa+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  z2=q(a,'POST',pa+'/centers',{'code':'HR2','name':'Otro'})['id']
  zb=q(b,'POST',pb+'/centers',{'code':'HR','name':'Ajeno'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  p=ep+'/workers/'+str(w)
  q(a,'PUT',p+'/portal',{'revision':-1,'username':'qr-worker','password':base.PW,'enabled':True})
  v=TestClient(base.erp.app,headers=base.H);root='/api/worker'
  q(v,'POST',root+'/login',{'username':'qr-worker','password':base.PW})
  tpath=ep+'/qr-terminals'
  q(a,'POST',tpath,{'center_id':zb,'label':'Ajeno'},404)
  q(b,'GET',tpath,status=403)
  t=q(a,'POST',tpath,{'center_id':z,'label':'Tablet'})
  other=q(a,'POST',tpath,{'center_id':z2,'label':'Otra tablet'})
  foreign=q(b,'POST',pb+'/hr/qr-terminals',{'center_id':zb,'label':'Ajena'})
  self.assertNotIn('secret',q(a,'GET',tpath)[0])
  self.assertNotIn('secret_hash',q(a,'GET',tpath)[0])
  terminal=TestClient(base.erp.app,headers=base.H)
  def issue(x,stamp):
   with patch.object(hr_qr,'clock',return_value=stamp):
    r=terminal.post('/api/terminal/challenge',headers={'X-Terminal-Key':x['secret'],'Origin':'http://testserver'})
   self.assertEqual(r.status_code,200,r.text)
   self.assertIn(b'<svg',base64.b64decode(r.json()['qr_svg']))
   return r.json()['token']
  q(terminal,'POST','/api/terminal/challenge',{},401)
  token=issue(t,100);wrong=issue(other,100);alien=issue(foreign,100)
  data={'kind':'in','ordinal':0,'request_key':'qr-test-ficticio-01','token':token}
  with patch.object(hr_qr,'clock',return_value=101):
   q(v,'POST',root+'/qr-punch',{**data,'token':wrong},403)
   q(v,'POST',root+'/qr-punch',{**data,'token':alien},409)
   q(terminal,'POST',root+'/qr-punch',data,401)
   with ThreadPoolExecutor(max_workers=2) as pool:
    rs=list(pool.map(lambda _:v.post(root+'/qr-punch',json=data),range(2)))
   self.assertEqual(sorted(r.status_code for r in rs),[200,409])
   q(v,'POST',root+'/qr-punch',{'kind':'out','ordinal':1,'request_key':'qr-test-ficticio-02','token':token},409)
  token2=issue(t,150)
  with patch.object(hr_qr,'clock',return_value=195):
   q(v,'POST',root+'/qr-punch',{'kind':'out','ordinal':1,'request_key':'qr-test-ficticio-03','token':token2},409)
  token3=issue(t,200)
  q(a,'POST',tpath+'/'+str(t['id'])+'/revoke',{})
  with patch.object(hr_qr,'clock',return_value=201):
   q(v,'POST',root+'/qr-punch',{'kind':'out','ordinal':1,'request_key':'qr-test-ficticio-04','token':token3},409)
  self.assertEqual(terminal.post('/api/terminal/challenge',headers={'X-Terminal-Key':t['secret']}).status_code,401)
  self.assertEqual(q(v,'GET',root+'/attendance')['total'],1)
  with base.erp.db() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM hr_qr_redemptions').fetchone()[0],1)
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM hr_qr_redemptions')
  self.assertEqual(terminal.get('/terminal').status_code,200)
  self.assertEqual(terminal.get('/worker-sw.js').status_code,200)
  self.assertEqual(terminal.get('/static/worker.webmanifest').json()['start_url'],'/worker')
