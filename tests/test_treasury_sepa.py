from concurrent.futures import ThreadPoolExecutor
from datetime import date
from xml.etree import ElementTree as ET
import test_v03 as base
import test_treasury_portfolio as portfolio
from integrity_report import inspect

class Sepa(base.V03):
 def fixtures(self):return portfolio.Portfolio.fixtures(self)
 def register(self,d,key):return portfolio.Portfolio.register(self,d,key)
 def make_document(self,*args,**kw):return portfolio.Portfolio.make_document(self,*args,**kw)
 def test_batch_reservation_and_cancel(self):
  q=self.req;a=self.a;pa=self.pa;y,chart,c,s,p,day=self.fixtures();ep=pa+'/treasury/sepa'
  def iban(n):
   bban=str(n).zfill(20);return 'ES'+str(98-int(bban+'142800')%97).zfill(2)+bban
  aid=q(a,'POST',pa+'/accounting/accounts',{'code':'57200001','name':'Banco'})['id']
  tid=q(a,'POST',pa+'/treasury/accounts',{'code':'BANCO','kind':'banco','name':'Banco','account_id':aid,'iban':iban(1)})['id']
  mid=q(a,'POST',pa+'/treasury/methods',{'code':'TRANSFER','name':'Transferencia','kind':'transferencia','treasury_id':tid})['id']
  docs={}
  for sale,contact,key in [(True,c,'S1'),(False,s,'S2')]:
   i=self.make_document(chart,contact,p,day,sale,key);path=pa+'/treasury/portfolio/documents/'+str(i)
   x=q(a,'GET',path);q(a,'POST',path+'/admit',{'request_key':'sepa-admit-'+key+'-0001','confirm_unpaid':True,'document_hash':x['data_hash'],'journal_hash':x['posted_hash'],'evidence':'Revisado','due_date':day})
   docs[sale]=i
  d={'revision':0,'holder':'Titular de pruebas','iban':iban(2),'active':True,'evidence':'Evidencia ficticia'}
  q(a,'POST',ep+'/profiles/'+str(s),d)
  q(a,'POST',ep+'/profiles/'+str(c),{**d,'iban':iban(3),'mandate':{'scheme':'CORE','sequence':'RCUR','reference':'TEST-MANDATE','creditor_id':'TEST-CREDITOR','signed':day,'evidence':'Prueba ficticia','confirmed':True}})
  req={'kind':'SCT','treasury_id':tid,'code':'SCT-001','execution_date':day,'items':[{'document_id':docs[False],'revision':0,'ordinal':1}]}
  pv=q(a,'POST',ep+'/batches/preview',req)
  self.assertEqual(pv['proposal']['amount'],9200);self.assertFalse(pv['proposal']['bank_execution_enabled'])
  payload={**req,'preview_hash':pv['preview_hash'],'confirm':True,'request_key':'sepa-batch-create-001'}
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.post(ep+'/batches',json=payload),range(2)))
  self.assertEqual([r.status_code for r in rs],[200,200]);i=rs[0].json()['id'];self.assertEqual(i,rs[1].json()['id'])
  q(a,'POST',ep+'/batches/preview',{**req,'code':'SCT-002'},409)
  pay={'date':day,'treasury_id':tid,'method_id':mid,'reference':'PAY-SEPA','evidence':'Prueba','allocations':[{'document_id':docs[False],'maturity_revision':0,'ordinal':1,'amount':9200}]}
  q(a,'POST',pa+'/treasury/payments/preview',pay,409)
  r=a.get(ep+'/batches/'+str(i)+'/xml');self.assertEqual(r.status_code,200);root=ET.fromstring(r.content);self.assertEqual(root.attrib['noAptoBanco'],'true');self.assertNotIn(iban(2).encode(),r.content)
  b=q(a,'GET',ep+'/batches/'+str(i))
  q(a,'POST',ep+'/batches/'+str(i)+'/cancel',{'reason':'Liberación','confirm':True,'data_hash':b['hash']})
  q(a,'POST',pa+'/treasury/payments/preview',pay)
  req={**req,'kind':'CORE','code':'CORE-001','items':[{'document_id':docs[True],'revision':0,'ordinal':1}]}
  q(a,'POST',ep+'/batches/preview',{**req,'kind':'B2B'},409)
  pv=q(a,'POST',ep+'/batches/preview',req)
  q(a,'POST',ep+'/batches',{**req,'preview_hash':pv['preview_hash'],'confirm':True,'request_key':'sepa-batch-create-002'})
  self.assertEqual(q(a,'GET',pa+'/treasury/portfolio')['totals']['venta']['confirmed_pending'],9200)
  self.assertEqual(q(a,'GET',pa+'/treasury/balances?year_id='+str(y))['total_mapped'],0)
  self.assertTrue(inspect(base.erp.DB)['ok'])
  q(self.b,'GET',ep+'/batches',status=403);q(self.b,'GET',ep.replace(pa,self.pb)+'/batches/'+str(i),status=404)
