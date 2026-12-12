from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
import test_v03 as base
import test_accounting_documents as documents
from integrity_report import inspect

class Portfolio(base.V03):
 def fixtures(self):return documents.ExternalDocuments.fixtures(self)
 def register(self,d,key):return documents.ExternalDocuments.register(self,d,key)
 def make_document(self,chart,contact,product,day,sale,key,post=True):
  q=self.req;a=self.a
  d=documents.ExternalDocuments.payload(self,chart,contact,product,day,sale)
  d['number']=key
  i,h=self.register(d,'portfolio-create-'+key)
  if post:q(a,'POST',self.pa+'/accounting/external-documents/'+str(i)+'/post',{'confirm':True,'data_hash':h,'request_key':'portfolio-doc-post-'+key})
  return i
 def test_admission_aging_and_unallocated(self):
  q=self.req;a=self.a;pa=self.pa;y,chart,c,s,p,day=self.fixtures();ep=pa+'/treasury/portfolio'
  i=self.make_document(chart,c,p,day,True,'A1');j=self.make_document(chart,s,p,day,False,'B1')
  k=self.make_document(chart,c,p,day,True,'DRAFT',False)
  d=q(a,'GET',ep+'?as_at='+day);self.assertEqual(len(d['items']),2);self.assertEqual(d['totals']['venta']['unconfirmed_amount'],9200)
  q(a,'GET',ep+'/documents/'+str(k),status=404)
  x=q(a,'GET',ep+'/documents/'+str(i));path=ep+'/documents/'+str(i)+'/admit'
  data={'request_key':'portfolio-admission-0001','confirm_unpaid':True,'document_hash':x['data_hash'],'journal_hash':x['posted_hash'],'evidence':'Factura y revisión de cobros','due_date':day}
  q(a,'POST',path,{**data,'confirm_unpaid':False},422)
  q(a,'POST',path,{**data,'due_date':(date.fromisoformat(day)-timedelta(days=1)).isoformat()},422)
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.post(path,json=data),range(2)))
  self.assertEqual([r.status_code for r in rs],[200,200]);self.assertEqual(rs[0].json()['id'],rs[1].json()['id'])
  q(a,'POST',path,{**data,'request_key':'portfolio-admission-duplicate'},409)
  future=(date.fromisoformat(day)+timedelta(days=45)).isoformat()
  d=q(a,'GET',ep+'?as_at='+future)
  self.assertEqual(d['totals']['venta']['aging']['31_60'],9200);self.assertEqual(d['totals']['compra']['confirmed_pending'],0)
  yx=q(a,'GET',ep+'/documents/'+str(j));q(a,'POST',ep+'/documents/'+str(j)+'/admit',{**data,'request_key':'portfolio-admission-0002','document_hash':yx['data_hash'],'journal_hash':yx['posted_hash'],'due_date':None})
  self.assertEqual(q(a,'GET',ep)['totals']['compra']['aging']['sin_fecha'],9200)
  e=pa+'/accounting/journal'
  n=q(a,'POST',e,{'request_key':'portfolio-manual-0001','date':day,'description':'Cobro sin asignación','lines':[{'account_id':chart['572'],'debit':100,'credit':0},{'account_id':x['account_id'],'debit':0,'credit':100}]})['id']
  q(a,'POST',e+'/'+str(n)+'/post',{'request_key':'portfolio-manual-post','revision':0})
  self.assertEqual(q(a,'GET',ep+'/documents/'+str(i))['state'],'por_revisar')
  self.assertIsNone(q(a,'GET',ep+'/documents/'+str(i))['pending'])
  q(a,'POST',e+'/'+str(yx['entry_id'])+'/reverse',{'date':day,'reason':'Reversión contable','request_key':'portfolio-doc-reverse'})
  self.assertEqual(q(a,'GET',ep+'/documents/'+str(j))['state'],'revertido')
  self.assertTrue(inspect(base.erp.DB)['ok'])
 def test_permissions(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa=self.pa;y,chart,c,s,p,day=self.fixtures();ep=pa+'/treasury/portfolio'
  i=self.make_document(chart,c,p,day,True,'A2')
  path=ep+'/documents/'+str(i)
  q(b,'GET',path,status=403);q(b,'GET',path.replace(pa,self.pb),status=404)
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW});q(v,'GET',ep,status=403)
  per={k:'none' for k in base.erp.MODULES};per['tesoreria']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(v,'GET',path)
  q(v,'POST',path+'/admit',{},403)
  q(v,'GET',pa+'/accounting/external-documents',status=403)
