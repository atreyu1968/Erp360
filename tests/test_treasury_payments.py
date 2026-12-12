from concurrent.futures import ThreadPoolExecutor
import test_v03 as base
import test_treasury_portfolio as portfolio
from integrity_report import inspect

class Payments(base.V03):
 def fixtures(self):return portfolio.Portfolio.fixtures(self)
 def register(self,d,key):return portfolio.Portfolio.register(self,d,key)
 def make_document(self,*args,**kw):return portfolio.Portfolio.make_document(self,*args,**kw)
 def setup_payments(self):
  q=self.req;a=self.a;pa=self.pa;y,chart,c,s,p,day=self.fixtures()
  cash=q(a,'POST',pa+'/accounting/accounts',{'code':'57000001','name':'Caja'})['id']
  tid=q(a,'POST',pa+'/treasury/accounts',{'code':'CAJA','name':'Caja','kind':'caja','account_id':cash})['id']
  mid=q(a,'POST',pa+'/treasury/methods',{'code':'EF','name':'Efectivo','kind':'efectivo','treasury_id':tid})['id']
  docs=[]
  for key in ('R1','R2'):
   i=self.make_document(chart,s,p,day,False,key);path=pa+'/treasury/portfolio/documents/'+str(i)
   x=q(a,'GET',path);q(a,'POST',path+'/admit',{'request_key':'payment-admit-'+key+'-0001','confirm_unpaid':True,'document_hash':x['data_hash'],'journal_hash':x['posted_hash'],'evidence':'Revisado','due_date':day})
   docs.append((i,path))
  return y,cash,tid,mid,day,docs
 def test_partial_multiple_and_reversal(self):
  q=self.req;a=self.a;pa=self.pa;y,cash,tid,mid,day,docs=self.setup_payments();ep=pa+'/treasury/payments'
  i,path=docs[0];j,path2=docs[1]
  mat=path+'/maturities';d={'revision':0,'mode':'manual','reason':'Acuerdo','installments':[{'due_date':day,'amount':4000},{'due_date':'%s-12-31'%day[:4],'amount':5200}]}
  # On 31 December use the next day instead of a duplicate date.
  if d['installments'][1]['due_date']==day:d['installments'][1]['due_date']=str(int(day[:4])+1)+'-01-01'
  p=q(a,'POST',mat+'/preview',d);q(a,'POST',mat,{**d,'preview_hash':p['preview_hash'],'confirm':True,'request_key':'payment-maturity-plan'})
  payload={'date':day,'treasury_id':tid,'method_id':mid,'reference':'PAG-001','evidence':'Justificante de pago','allocations':[{'document_id':i,'maturity_revision':1,'ordinal':1,'amount':2000},{'document_id':j,'maturity_revision':0,'ordinal':1,'amount':9200}]}
  q(a,'POST',pa+'/treasury/receipts/preview',payload,409)
  q(a,'POST',ep+'/preview',{**payload,'allocations':[{**payload['allocations'][0],'amount':4001}]},409)
  p=q(a,'POST',ep+'/preview',payload);self.assertEqual(p['proposal']['amount'],11200)
  req={**payload,'preview_hash':p['preview_hash'],'confirm':True,'request_key':'payment-post-0001'}
  q(a,'POST',ep,{**req,'preview_hash':'bad'},409)
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.post(ep,json=req),range(2)))
  self.assertEqual([r.status_code for r in rs],[200,200]);self.assertEqual(rs[0].json()['id'],rs[1].json()['id'])
  rid=rs[0].json()['id'];eid=rs[0].json()['entry_id']
  journal=q(a,'GET',pa+'/accounting/journal/'+str(eid));self.assertEqual(journal['payment']['id'],rid);self.assertEqual(journal['lines'][0]['debit'],11200);self.assertEqual(journal['lines'][1]['account_id'],cash);self.assertEqual(journal['lines'][1]['credit'],11200)
  x=q(a,'GET',path);self.assertEqual(x['pending'],7200);self.assertEqual(x['installments'][0]['pending'],2000);self.assertEqual(x['settlement_status'],'parcial')
  self.assertEqual(q(a,'GET',path2)['settlement_status'],'liquidado')
  self.assertEqual(q(a,'GET',pa+'/treasury/balances?year_id='+str(y))['total_mapped'],-11200)
  self.assertEqual(q(a,'GET',pa+'/treasury/portfolio')['totals']['compra']['confirmed_pending'],7200)
  q(a,'POST',ep+'/preview',payload,409);q(a,'POST',mat+'/preview',{**d,'revision':1},409)
  q(a,'POST',ep+'/preview',{**payload,'reference':'PAG-002','allocations':[{'document_id':i,'maturity_revision':1,'ordinal':1,'amount':2001}]},409)
  self.assertEqual(q(a,'GET',pa+'/treasury/receipts'),[])
  self.assertEqual(q(a,'GET',pa+'/treasury/portfolio')['totals']['venta']['confirmed_pending'],0)
  for entry in (eid,x['entry_id']):q(a,'POST',pa+'/accounting/journal/'+str(entry)+'/reverse',{'date':day,'reason':'No','request_key':'payment-generic-reverse-'+str(entry)},409)
  r=a.get(ep+'/'+str(rid)+'/pdf');self.assertEqual(r.status_code,200);self.assertTrue(r.content.startswith(b'%PDF-'))
  rpath=ep+'/'+str(rid)+'/reverse';d={'date':day,'reference':'RECT-001','reason':'Pago duplicado en evidencia'}
  v=q(a,'POST',rpath+'/preview',d);rr={**d,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'payment-reverse-0001'}
  q(a,'POST',rpath,rr);self.assertTrue(q(a,'POST',rpath,rr)['replayed'])
  q(a,'POST',rpath+'/preview',d,409)
  self.assertEqual(q(a,'GET',path)['pending'],9200);self.assertEqual(q(a,'GET',path2)['pending'],9200)
  self.assertEqual(q(a,'GET',pa+'/treasury/balances?year_id='+str(y))['total_mapped'],0)
  self.assertTrue(inspect(base.erp.DB)['ok'])
 def test_permissions(self):
  q=self.req;a=self.a;pa=self.pa;y,cash,tid,mid,day,docs=self.setup_payments();ep=pa+'/treasury/payments'
  i,path=docs[0];d={'date':day,'treasury_id':tid,'method_id':mid,'reference':'PERM','evidence':'Prueba','allocations':[{'document_id':i,'maturity_revision':0,'ordinal':1,'amount':100}]}
  q(self.b,'GET',ep,status=403);q(self.b,'POST',ep.replace(pa,self.pb)+'/preview',d,404)
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'v@example.org','password':base.PW});q(self.v,'GET',ep,status=403)
  per={k:'none' for k in base.erp.MODULES};per['tesoreria']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(self.v,'GET',ep)
  q(self.v,'POST',ep+'/preview',d,403)
