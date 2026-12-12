from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
from treasury_maturities import allocate
from integrity_report import inspect
import test_v03 as base
import test_treasury_portfolio as portfolio

class Maturities(base.V03):
 def fixtures(self):return portfolio.Portfolio.fixtures(self)
 def register(self,d,key):return portfolio.Portfolio.register(self,d,key)
 def make_document(self,*args,**kw):return portfolio.Portfolio.make_document(self,*args,**kw)
 def test_rounding(self):
  self.assertEqual(allocate('2026-01-31',10001,[{'days':0,'basis_points':3333},{'days':30,'basis_points':3333},{'days':60,'basis_points':3334}]),[{'due_date':'2026-01-31','amount':3333},{'due_date':'2026-03-02','amount':3334},{'due_date':'2026-04-01','amount':3334}])
 def test_terms_and_schedule(self):
  q=self.req;a=self.a;pa=self.pa;y,chart,c,s,p,day=self.fixtures()
  i=self.make_document(chart,c,p,day,True,'M1')
  ep=pa+'/treasury/portfolio';doc=ep+'/documents/'+str(i);terms=pa+'/treasury/terms/'+str(c);path=doc+'/maturities'
  x=q(a,'GET',doc)
  q(a,'POST',path+'/preview',{'revision':0,'mode':'manual'},409)
  q(a,'POST',doc+'/admit',{'request_key':'maturity-admission-0001','confirm_unpaid':True,'document_hash':x['data_hash'],'journal_hash':x['posted_hash'],'evidence':'Revisado','due_date':day})
  d={'revision':0,'terms':[{'days':30,'basis_points':3333},{'days':60,'basis_points':3333},{'days':90,'basis_points':3334}],'reason':'Acuerdo de pago','request_key':'maturity-terms-create'}
  q(a,'POST',terms,{**d,'terms':[{'days':30,'basis_points':9999}]},422)
  q(a,'POST',terms,d);self.assertTrue(q(a,'POST',terms,d)['replayed'])
  q(a,'POST',terms,{**d,'request_key':'maturity-terms-stale'},409)
  self.assertEqual(q(a,'GET',path)['revision'],0)
  v={'revision':0,'mode':'condiciones','reason':'Aplicar acuerdo'}
  pv=q(a,'POST',path+'/preview',v);ls=pv['proposal']['installments']
  self.assertEqual(sum(r['amount'] for r in ls),9200)
  req={**v,'preview_hash':pv['preview_hash'],'confirm':True,'request_key':'maturity-plan-create'}
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.post(path,json=req),range(2)))
  self.assertEqual([r.status_code for r in rs],[200,200])
  self.assertEqual(rs[0].json()['id'],rs[1].json()['id'])
  day45=(date.fromisoformat(day)+timedelta(days=45)).isoformat()
  totals=q(a,'GET',ep+'?as_at='+day45)['totals']['venta']
  self.assertEqual(totals['confirmed_pending'],9200)
  self.assertEqual(totals['aging']['1_30'],ls[0]['amount'])
  self.assertEqual(totals['aging']['no_vencido'],ls[1]['amount']+ls[2]['amount'])
  # New customer terms must not change an already approved invoice.
  q(a,'POST',terms,{**d,'revision':1,'terms':[{'days':0,'basis_points':10000}],'request_key':'maturity-terms-update'})
  self.assertEqual(q(a,'GET',path)['installments'],ls)
  manual={'revision':1,'mode':'manual','reason':'Renegociación','installments':[{'due_date':day45,'amount':9200}]}
  q(a,'POST',path+'/preview',{**manual,'installments':[{'due_date':day45,'amount':9199}]},422)
  v=q(a,'POST',path+'/preview',manual)
  q(a,'POST',path,{**manual,'preview_hash':'bad','confirm':True,'request_key':'maturity-plan-update'},409)
  q(a,'POST',path,{**manual,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'maturity-plan-update'})
  x=q(a,'GET',path);self.assertEqual(x['revision'],2);self.assertEqual(x['history'][0]['installments'],ls)
  self.assertEqual(q(a,'GET',ep+'?as_at='+day45)['totals']['venta']['aging']['no_vencido'],9200)
  self.assertTrue(inspect(base.erp.DB)['ok'])
  q(self.b,'GET',path,status=403);q(self.b,'GET',path.replace(pa,self.pb),status=404)
  # A treasury read-only user can view the plan but cannot revise it.
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['tesoreria']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(self.v,'GET',path)
  q(self.v,'POST',path+'/preview',manual,403)
