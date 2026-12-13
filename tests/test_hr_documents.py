from fastapi.testclient import TestClient
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from io import BytesIO
from reportlab.pdfgen import canvas
import os,sqlite3
import test_v03 as base
import hr_private,hr_documents

def pdf(text):
 b=BytesIO();c=canvas.Canvas(b,pageCompression=0);c.drawString(40,700,text);c.save();return b.getvalue()

class HRDocuments(base.V03):
 def test_encrypted_versions_publication_and_isolation(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb;ep=pa+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  def worker(code):return q(a,'POST',ep+'/workers',{'code':code,'given_name':'Persona','surnames':code,'center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  i,j=worker('T1'),worker('T2');p=ep+'/workers/'+str(i);path=p+'/documents'
  for w,n in [(i,'docs-one'),(j,'docs-two')]:
   q(a,'PUT',ep+'/workers/'+str(w)+'/portal',{'revision':-1,'username':n,'password':base.PW,'enabled':True})
  v=TestClient(base.erp.app,headers=base.H);v2=TestClient(base.erp.app,headers=base.H)
  root='/api/worker/documents'
  for cli,n in [(v,'docs-one'),(v2,'docs-two')]:q(cli,'POST','/api/worker/login',{'username':n,'password':base.PW})
  p1=Path(self.tmp.name)/'docs.key';p2=Path(self.tmp.name)/'wrong.key'
  hr_private.init_key(p1);hr_private.init_key(p2)
  raw=pdf('FICTICIO-DOCUMENTO-ALFA');raw2=pdf('FICTICIO-DOCUMENTO-BETA')
  def upload(url,data,status=200,client=a,ctype='application/pdf'):
   r=client.post(url,content=data,headers={'Content-Type':ctype});self.assertEqual(r.status_code,status,r.text);return r.json()
  with patch.dict(os.environ,{'ERP_HR_PRIVATE_LAB':'0','ERP_HR_KEY_FILE':str(p1)}):
   q(a,'GET',path,status=503)
  with patch.dict(os.environ,{'ERP_HR_PRIVATE_LAB':'1','ERP_HR_KEY_FILE':str(p1)}):
   q(b,'GET',path,status=403);q(b,'GET',path.replace(pa,pb,1),status=404)
   upload(path+'?category=contract',b'no pdf',422)
   upload(path+'?category=contract',raw,415,ctype='text/plain')
   upload(path+'?category=contract',b'%PDF-'+b'X'*(5*1024*1024)+b'%%EOF',413)
   doc=upload(path+'?category=contract',raw)['id'];d=path+'/'+str(doc)
   self.assertEqual(q(v,'GET',root)['total'],0)
   q(v,'GET',root+'/'+str(doc)+'/pdf?version=1',status=404)
   q(a,'POST',d+'/publication',{'revision':0,'version':1})
   self.assertEqual(q(v,'GET',root)['items'][0]['version'],1)
   self.assertEqual(q(v2,'GET',root)['total'],0)
   q(v2,'GET',root+'/'+str(doc)+'/pdf?version=1',status=404)
   r=v.get(root+'/'+str(doc)+'/pdf?version=1');self.assertEqual(r.content,raw)
   self.assertEqual(r.headers.get('cache-control'),'no-store')
   self.assertIn('attachment',r.headers['content-disposition'])
   with ThreadPoolExecutor(max_workers=2) as pool:
    rs=list(pool.map(lambda _:a.post(d+'/versions?expected=1',content=raw2,headers={'Content-Type':'application/pdf'}),range(2)))
   self.assertEqual(sorted(r.status_code for r in rs),[200,409])
   self.assertEqual(q(v,'GET',root)['items'][0]['version'],1)
   q(v,'GET',root+'/'+str(doc)+'/pdf?version=2',status=404)
   q(a,'POST',d+'/publication',{'revision':0,'version':2},409)
   q(a,'POST',d+'/publication',{'revision':1,'version':2})
   self.assertEqual(v.get(root+'/'+str(doc)+'/pdf?version=2').content,raw2)
   q(v,'GET',root+'/'+str(doc)+'/pdf?version=1',status=404)
   self.assertEqual(a.get(d+'/versions/1/pdf').content,raw)
   q(a,'POST',d+'/publication',{'revision':2,'version':None})
   self.assertEqual(q(v,'GET',root)['total'],0)
   q(v,'GET',root+'/'+str(doc)+'/pdf?version=2',status=404)
   with base.erp.db() as c:
    for x in c.execute('SELECT nonce,ciphertext FROM hr_document_versions'):
     self.assertEqual(len(x['nonce']),12);self.assertNotIn(b'%PDF-',x['ciphertext']);self.assertNotIn(b'FICTICIO-DOCUMENTO',x['ciphertext'])
    with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM hr_document_versions')
    self.assertEqual(c.execute("SELECT COUNT(*) FROM audit WHERE action='hr.document.worker_download'").fetchone()[0],2)
   self.assertEqual(hr_documents.verify_database(base.erp.DB),2)
   with patch.dict(os.environ,{'ERP_HR_KEY_FILE':str(p2)}):
    q(a,'GET',path,status=503);upload(path+'?category=contract',raw,503)
    from fastapi import HTTPException
    with self.assertRaises(HTTPException):hr_documents.verify_database(base.erp.DB)
   uid=q(a,'POST',pa+'/users',{'email':'docs-reader@example.org','password':base.PW,'role':'consulta'})['id']
   q(self.v,'POST','/api/login',{'email':'docs-reader@example.org','password':base.PW})
   per={k:'none' for k in base.erp.MODULES};per['rrhh']='read'
   q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
   q(self.v,'GET',path,status=403)
   per['rrhh_privado']='read';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
   q(self.v,'GET',path);upload(path+'?category=contract',raw,403,client=self.v)
