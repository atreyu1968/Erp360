import sqlite3
from concurrent.futures import ThreadPoolExecutor
from management_allocations import split
import test_v03 as base

class AllocationRules(base.V03):
 def test_rounding(self):
  self.assertEqual(split(2,[{'value_id':3,'weight':1},{'value_id':2,'weight':1},{'value_id':1,'weight':1}]),[{'value_id':1,'cents':1},{'value_id':2,'cents':1}])
  for total in (0,1,100001,10**12):
   self.assertEqual(sum(v['cents'] for v in split(total,[{'value_id':1,'weight':6000},{'value_id':2,'weight':4000}])),total)
 def test_rule_workflow(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  year=q(a,'POST',pa+'/accounting/years',{'label':'2025','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
  expense=q(a,'POST',pa+'/accounting/accounts',{'code':'600','name':'Compras'})['id']
  bank=q(a,'POST',pa+'/accounting/accounts',{'code':'572','name':'Banco'})['id']
  journal=pa+'/accounting/journal'
  for n,(dr,cr,cents) in enumerate([(expense,bank,100001),(expense,bank,10000),(bank,expense,101)]):
   j=q(a,'POST',journal,{'request_key':'analytic-rule-create-request-%04d'%n,'date':'2025-01-05','description':'Prueba','lines':[{'account_id':dr,'debit':cents,'credit':0},{'account_id':cr,'debit':0,'credit':cents}]})['id']
   q(a,'POST',journal+'/'+str(j)+'/post',{'request_key':'analytic-rule-post-request-%04d'%n,'revision':0})
  ap=pa+'/management/analytics';rp=pa+'/management/rules'
  dim=q(a,'POST',ap+'/dimensions',{'code':'CC','name':'Costes'})['id']
  x=q(a,'POST',ap+'/dimensions/'+str(dim)+'/values',{'code':'A','name':'Área A'})['id']
  y=q(a,'POST',rp+'/tree',{'dimension_id':dim,'parent_id':x,'code':'B','name':'Área B'})['id']
  self.assertEqual(q(a,'GET',rp+'/tree?dimension_id='+str(dim))['items'][1]['parent_id'],x)
  params='?dimension_id='+str(dim)+'&year_id='+str(year)
  ls=q(a,'GET',ap+'/lines'+params)['items']
  q(a,'PUT',ap+'/lines/'+str(ls[1]['id']),{'dimension_id':dim,'revision':0,'items':[{'value_id':x,'cents':1}],'reason':'Manual'})
  rule={'name':'Compras','account_id':expense,'basis':'percent','valid_from':'2025-01-01','valid_to':'2025-12-31','weights':[{'value_id':x,'weight':6000},{'value_id':y,'weight':4000}]}
  d={'dimension_id':dim,'code':'R1','revision':0,'rule':rule}
  q(a,'POST',rp,{**d,'rule':{**rule,'weights':[{'value_id':x,'weight':1}]}},422)
  new=q(a,'POST',rp,d);url=rp+'/'+str(new['id'])
  req={'year_id':year,'start':'2025-01-01','end':'2025-01-31'}
  q(a,'POST',url+'/preview',req,409)
  approval={'digest':new['digest'],'reason':'Revisado'}
  q(a,'POST',url+'/approve',approval,403)
  uid=q(a,'POST',pa+'/users',{'email':'rules-review@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'rules-review@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per.update(contabilidad='read',analitica='read',analitica_aprobacion='write')
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'POST',url+'/approve',approval)
  q(b,'POST',url+'/preview',req,403)
  preview=q(a,'POST',url+'/preview',req)
  self.assertEqual(preview['snapshot']['skipped_existing'],1)
  self.assertEqual(len(preview['snapshot']['items']),2)
  self.assertEqual(preview['snapshot']['items'][0]['items'],[{'value_id':x,'cents':60001},{'value_id':y,'cents':40000}])
  apply={**req,'digest':preview['digest'],'confirm':True,'reason':'Aplicar'}
  q(a,'POST',url+'/apply',{**apply,'digest':'0'*64},409)
  q(v,'POST',url+'/apply',apply,403)
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda _:a.post(url+'/apply',json=apply),range(2)))
  self.assertEqual(sorted(r.status_code for r in results),[200,409])
  batch=next(r.json() for r in results if r.status_code==200)
  self.assertEqual(q(a,'GET',rp+'/batches/'+str(batch['id']))['snapshot'],preview['snapshot'])
  self.assertEqual(q(a,'POST',url+'/preview',req)['snapshot']['skipped_existing'],3)
  report=q(a,'GET',ap+'/report'+params)
  self.assertEqual(report['totals']['expense_cents'],109900)
  self.assertEqual(next(g for g in report['groups'] if g['value_id'] is None)['expense_cents'],9999)
  updated=q(a,'POST',rp,{**d,'revision':1})
  q(v,'POST',rp+'/'+str(updated['id'])+'/approve',{'digest':updated['digest'],'reason':'Nueva'})
  q(a,'POST',url+'/preview',req,409)
  with base.erp.db() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],3)
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM analytic_rule_batches')
  from integrity_report import inspect
  result=inspect(base.erp.DB);self.assertTrue(result['ok'],result)
