"""SEC-01: application-level tenant boundaries and live session permission changes."""
import hashlib
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import test_v03 as base
import hr_private
from integrity_report import inspect

class SecurityBoundaries(base.V03):
 def test_live_permissions_and_session_invalidation(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  email='security-audit@example.org'
  uid=q(a,'POST',pa+'/users',dict(email=email,password=base.PW,role='consulta'))['id']
  self.assertEqual(q(b,'POST',pb+'/users',dict(email=email,password=base.PW,role='consulta'))['id'],uid)
  q(v,'POST','/api/login',dict(email=email,password=base.PW))
  token=v.cookies.get('erp_session')
  self.assertTrue(token)
  with base.erp.db() as c:
   self.assertIsNotNone(c.execute('SELECT 1 FROM sessions WHERE token=?',(hashlib.sha256(token.encode()).hexdigest(),)).fetchone())
   self.assertIsNone(c.execute('SELECT 1 FROM sessions WHERE token=?',(token,)).fetchone())
  rights={k:'none' for k in base.erp.MODULES}
  def assign(client,path,**grant):
   q(client,'PUT',path+'/users/'+str(uid),dict(role='consulta',permissions={**rights,**grant}))
  assign(a,pa,articulos='read',contabilidad='read')
  assign(b,pb,clientes='read')
  item=q(a,'POST',pa+'/products',dict(sku='SEC-A',name='ARTICULO_A_PRIVADO',price='10',tax='7'))['id']
  q(b,'POST',pb+'/contacts',dict(kind='cliente',name='CLIENTE_B_PRIVADO'))
  year=q(a,'POST',pa+'/accounting/years',dict(label='2026',start_date='2026-01-01',end_date='2026-12-31'))['id']
  self.assertEqual(q(v,'GET',pa+'/products')[0]['id'],item)
  q(v,'GET',pb+'/products',status=403)
  self.assertEqual(q(v,'GET',pb+'/contacts')[0]['name'],'CLIENTE_B_PRIVADO')
  self.assertEqual(q(v,'GET',pa+'/contacts'),[])
  q(v,'GET','/api/companies',status=403)
  q(v,'GET',pa+'/users',status=403)
  q(self.root,'GET',pa+'/products',status=403)
  report=pa+'/accounting/reports?kind=diario&format=xlsx&year_id='+str(year)
  self.assertEqual(v.get(report).status_code,200)
  q(v,'POST',pa+'/products',dict(sku='SEC-NEW',name='No autorizado',price='10',tax='7'),403)
  assign(a,pa,articulos='write',contabilidad='read')
  q(v,'POST',pa+'/products',dict(sku='SEC-NEW',name='Autorizado',price='10',tax='7'))
  assign(a,pa,articulos='read')
  self.assertEqual(v.get(report).status_code,403)
  q(v,'PUT',pa+'/users/'+str(uid),dict(role='admin'),403)
  q(a,'DELETE',pa+'/users/'+str(uid))
  q(v,'GET',pa+'/products',status=403)
  self.assertEqual(q(v,'GET',pb+'/contacts')[0]['name'],'CLIENTE_B_PRIVADO')
  self.assertEqual(len(q(v,'GET','/api/me')['companies']),1)
  # Reuse an independent client with a captured synthetic session cookie.
  with TestClient(base.erp.app,headers=base.H,cookies={'erp_session':token}) as replay:
   self.assertEqual(replay.get('/api/me').status_code,200)
   q(v,'POST','/api/logout',{})
   self.assertEqual(replay.get('/api/me').status_code,401)
  q(v,'POST','/api/login',dict(email=email,password=base.PW))
  with base.erp.db() as c:
   c.execute('UPDATE sessions SET expires=0 WHERE token=?',(hashlib.sha256(v.cookies.get('erp_session').encode()).hexdigest(),))
  q(v,'GET','/api/me',status=401)
  self.assertTrue(inspect(base.erp.DB)['ok'])

 def test_private_hr_permissions_and_security_headers(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  ep=pa+'/hr'
  center=q(a,'POST',pa+'/centers',dict(code='SEC',name='Centro'))['id']
  dep=q(a,'POST',ep+'/departments',dict(code='SEC',name='Departamento'))['id']
  position=q(a,'POST',ep+'/positions',dict(code='SEC',name='Puesto',department_id=dep))['id']
  worker=q(a,'POST',ep+'/workers',dict(code='SEC',given_name='Persona',surnames='Ficticia',center_id=center,position_id=position,reason='Ensayo'))['id']
  url=ep+'/workers/'+str(worker)+'/private'
  key=Path(self.tmp.name).resolve()/'hr-test.key'
  hr_private.init_key(key)
  data=dict(document_type='OTRO',document_number='SYNTHETIC_PRIVATE_ID',social_security='',address='SYNTHETIC_PRIVATE_ADDRESS',iban='')
  with patch.dict('os.environ',{'ERP_HR_PRIVATE_LAB':'1','ERP_HR_KEY_FILE':str(key)}):
   q(a,'PUT',url,dict(revision=0,data=data))
   self.assertEqual(q(a,'GET',url)['data'],data)
   q(b,'GET',url,status=403)
   q(b,'GET',url.replace(pa,pb,1),status=404)
   uid=q(a,'POST',pa+'/users',dict(email='audit-hr@example.org',password=base.PW,role='consulta'))['id']
   q(v,'POST','/api/login',dict(email='audit-hr@example.org',password=base.PW))
   rights={k:'none' for k in base.erp.MODULES}
   def assign(**grant):
    q(a,'PUT',pa+'/users/'+str(uid),dict(role='consulta',permissions={**rights,**grant}))
   assign(rrhh='read')
   self.assertNotIn(data['document_number'],str(q(v,'GET',ep+'/workers')))
   q(v,'GET',url,status=403)
   q(v,'GET',url+'/status',status=403)
   assign(rrhh='read',rrhh_privado='read')
   self.assertEqual(q(v,'GET',url)['data'],data)
   q(v,'PUT',url,dict(revision=1,data=data),403)
   assign(rrhh='read')
   q(v,'GET',url,status=403)
   with base.erp.db() as c:
    ciphertext=c.execute('SELECT ciphertext FROM hr_private_records WHERE worker_id=?',(worker,)).fetchone()[0]
    self.assertNotIn(data['document_number'].encode(),ciphertext)
    events=c.execute("SELECT action,detail FROM audit WHERE company_id=? AND action IN ('hr.private.read','hr.private.write')",(int(pa.rsplit('/',1)[1]),)).fetchall()
    self.assertEqual(sum(x['action']=='hr.private.write' for x in events),1)
    self.assertEqual(sum(x['action']=='hr.private.read' for x in events),2)
    self.assertTrue(all(x['detail']==str(worker) for x in events))
   for response in (a.get(url),v.get(url),a.put(url,json={'revision':1,'data':data},headers={'X-ERP-Request':'0'})):
    self.assertEqual(response.headers['cache-control'],'no-store')
    self.assertEqual(response.headers['x-frame-options'],'DENY')
    self.assertEqual(response.headers['x-content-type-options'],'nosniff')
   self.assertEqual(response.status_code,403)
   self.assertEqual(q(a,'GET',url)['revision'],1)
  self.assertTrue(inspect(base.erp.DB)['ok'])
