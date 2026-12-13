import os
from pathlib import Path
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import test_v03 as base
import hr_private

class PrivateHR(base.V03):
 def test_private_security(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  ep=pa+'/hr'
  center=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  def worker(code):return q(a,'POST',ep+'/workers',{'code':code,'given_name':'Persona','surnames':'Ficticia','center_id':center,'position_id':pos,'reason':'Inicial'})['id']
  i=worker('T1');j=worker('T2');path=ep+'/workers/'+str(i)+'/private'
  p=Path(self.tmp.name)/'hr.key';hr_private.init_key(p)
  data={'document_type':'OTRO','document_number':'FICTICIO-PRUEBA-123','social_security':'FICTICIO-SS','address':'Domicilio ficticio','iban':'CUENTA-FICTICIA'}
  d={'revision':0,'data':data}
  with patch.dict(os.environ,{'ERP_HR_PRIVATE_LAB':'0','ERP_HR_KEY_FILE':str(p)}):
   self.assertFalse(q(a,'GET',path+'/status')['configured']);q(a,'GET',path,status=503)
  with patch.dict(os.environ,{'ERP_HR_PRIVATE_LAB':'1','ERP_HR_KEY_FILE':str(p)}):
   q(b,'GET',path,status=403);q(self.root,'GET',path,status=403)
   q(b,'GET',pb+'/hr/workers/'+str(i)+'/private',status=404)
   self.assertEqual(q(a,'GET',path)['revision'],0)
   q(a,'PUT',path,{'revision':0,'data':{**data,'extra':'no'}},422)
   self.assertEqual(q(a,'PUT',path,d)['revision'],1)
   self.assertEqual(q(a,'GET',path)['data'],data)
   self.assertNotIn(data['document_number'],str(q(a,'GET',ep+'/workers/'+str(i))))
   with base.erp.db() as c:
    x=c.execute('SELECT * FROM hr_private_records WHERE worker_id=?',(i,)).fetchone()
    self.assertNotIn(data['document_number'].encode(),x['ciphertext'])
    self.assertEqual(len(x['nonce']),12)
    logs=c.execute("SELECT action,detail FROM audit WHERE action LIKE 'hr.private.%'").fetchall()
    self.assertTrue(any(v['action']=='hr.private.read' for v in logs))
    self.assertNotIn(data['document_number'],str([tuple(v) for v in logs]))
   with ThreadPoolExecutor(max_workers=2) as pool:
    rs=list(pool.map(lambda _:a.put(path,json={**d,'revision':1}),range(2)))
   self.assertEqual(sorted(r.status_code for r in rs),[200,409])
   uid=q(a,'POST',pa+'/users',{'email':'private-reader@example.org','password':base.PW,'role':'consulta'})['id']
   q(self.v,'POST','/api/login',{'email':'private-reader@example.org','password':base.PW})
   per={k:'none' for k in base.erp.MODULES};per['rrhh']='read'
   q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
   q(self.v,'GET',path,status=403)
   per['rrhh_privado']='read'
   q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
   self.assertEqual(q(self.v,'GET',path)['data'],data);q(self.v,'PUT',path,d,403)
   self.assertEqual(hr_private.verify_database(base.erp.DB),1)
   self.assertEqual(a.get(path).headers.get('cache-control'),'no-store')
   # The authenticated context binds the encrypted record to the worker.
   with base.erp.db() as c:
    c.execute('INSERT INTO hr_private_records(company_id,worker_id,revision,nonce,ciphertext,updated_by) SELECT company_id,?,revision,nonce,ciphertext,updated_by FROM hr_private_records WHERE worker_id=?',(j,i))
   q(a,'GET',ep+'/workers/'+str(j)+'/private',status=503)
   from fastapi import HTTPException
   with self.assertRaises(HTTPException):hr_private.verify_database(base.erp.DB)
   p2=Path(self.tmp.name)/'wrong.key';hr_private.init_key(p2)
   with patch.dict(os.environ,{'ERP_HR_KEY_FILE':str(p2)}):
    self.assertFalse(q(a,'GET',path+'/status')['configured'])
    q(a,'GET',path,status=503);q(a,'PUT',path,{**d,'revision':2},503)
    k=worker('T3');q(a,'PUT',ep+'/workers/'+str(k)+'/private',d,503)
   self.assertEqual(q(a,'GET',path)['revision'],2)
