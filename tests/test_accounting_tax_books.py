from concurrent.futures import ThreadPoolExecutor
import test_v03 as base
from test_accounting_documents import ExternalDocuments as Fixtures
from integrity_report import inspect

class TaxBooks(base.V03):
 fixtures=Fixtures.fixtures
 payload=Fixtures.payload
 register=Fixtures.register
 def review_data(self,day,h,name='Tercero',sale=True,rate=700):
  return {'request_key':'tax-review-'+('sale' if sale else 'purchase'),'revision':0,'confirm':True,'document_hash':h,
    'contact_name':name,'operation_date':day,'fiscal_date':day,'received_date':None if sale else day,'reason':'',
    'lines':[{'treatment':'sujeta','rate_bp':rate,'reason':''}]}
 def document(self,chart,contact,p,day,sale):
  d=self.payload(chart,contact,p,day,sale);i,h=self.register(d,'tax-document-'+str(sale))
  j=self.req(self.a,'POST',self.pa+'/accounting/external-documents/'+str(i)+'/post',
   {'confirm':True,'data_hash':h,'request_key':'tax-post-document-'+str(sale)})['entry_id']
  return i,h,j
 def test_books_revisions_and_reconciliation(self):
  q=self.req;a=self.a;y,chart,c,s,p,day=self.fixtures();ep=self.pa+'/accounting/tax-books'
  path=ep+'?start='+day[:4]+'-01-01&end='+day[:4]+'-12-31'
  i,h,j=self.document(chart,c,p,day,True);k,h2,j2=self.document(chart,s,p,day,False)
  self.assertEqual(len(q(a,'GET',path)['pending']),2)
  p1=ep+'/documents/'+str(i);p2=ep+'/documents/'+str(k)
  d=self.review_data(day,h,'=Cliente')
  q(a,'POST',p1,{**d,'lines':[{'treatment':'sujeta','rate_bp':2100}]},422)
  q(a,'POST',p1,{**d,'lines':[{'treatment':'exenta','rate_bp':0,'reason':'Exenta'}]},422)
  q(a,'POST',p1,d);self.assertTrue(q(a,'POST',p1,d)['replayed'])
  q(a,'POST',p2,self.review_data(day,h2,sale=False))
  x=q(a,'GET',path);self.assertEqual(len(x['registers']),2);self.assertEqual(x['pending'],[])
  self.assertEqual(x['by_tax']['IGIC']['indicative_net'],0);self.assertEqual(x['by_tax']['IGIC']['output'],700);self.assertEqual(x['by_tax']['IGIC']['deductible'],700)
  self.assertEqual(x['reconciliation'],{'input':700,'output':700,'expected_input':700,'expected_output':700});self.assertFalse(x['official_ready'])
  self.assertEqual(len(x['groups']),2)
  r=a.get(path.replace('/tax-books?','/tax-books/export?'));self.assertEqual(r.status_code,200);self.assertIn("'=Cliente",r.text);self.assertIn('NO OFICIAL',r.text)
  changed={**d,'revision':1,'reason':'Rectificación de nombre','contact_name':'Cliente corregido','request_key':'tax-review-revision-2'}
  q(a,'POST',p1,changed);self.assertEqual(len(q(a,'GET',p1)['history']),2)
  q(a,'POST',p1,{**changed,'request_key':'tax-stale-revision'},409)
  self.assertEqual(q(a,'GET',path)['registers'][1]['revision'] if q(a,'GET',path)['registers'][1]['id']==i else q(a,'GET',path)['registers'][0]['revision'],2)
  q(a,'POST',self.pa+'/accounting/journal/'+str(j)+'/reverse',{'date':day,'reason':'Corrección contable','request_key':'tax-reverse-entry'})
  x=q(a,'GET',path);self.assertEqual(x['by_tax']['IGIC']['output'],700)
  self.assertTrue(any(z['type']=='contraasiento_sin_rectificacion_fiscal' for z in x['issues']))
  self.assertEqual(x['reconciliation']['output'],0)
  self.assertTrue(inspect(base.erp.DB)['ok'])
 def test_scope_and_concurrent_review(self):
  q=self.req;a,b,v=self.a,self.b,self.v;y,chart,c,s,p,day=self.fixtures();ep=self.pa+'/accounting/tax-books'
  i,h,j=self.document(chart,c,p,day,True);path=ep+'/documents/'+str(i);d=self.review_data(day,h)
  q(b,'GET',path,status=403);q(b,'GET',path.replace(self.pa,self.pb),status=404)
  q(a,'GET',ep+'?start=2025-01-01&end=2026-01-01',status=422)
  uid=q(a,'POST',self.pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['contabilidad']='read'
  q(a,'PUT',self.pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(v,'GET',path)
  q(v,'POST',path,d,403)
  per['contabilidad']='write';q(a,'PUT',self.pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda x:x.post(path,json=d),(a,v)))
  self.assertEqual([x.status_code for x in results],[200,200])
  self.assertEqual(len(q(a,'GET',path)['history']),1)
