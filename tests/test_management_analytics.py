import sqlite3
from concurrent.futures import ThreadPoolExecutor
import test_v03 as base

class Analytics(base.V03):
 def test_analytic_cycle(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  co=int(pa.rsplit('/',1)[1]);year=q(a,'POST',pa+'/accounting/years',{'label':'2025','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
  accounts={}
  for code in ('572','600','700'):
   accounts[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  journal=pa+'/accounting/journal'
  for n,(dr,cr,cents,post) in enumerate([('600','572',100001,True),('572','700',200000,True),('572','600',10001,True),('600','572',999999,False)]):
   j=q(a,'POST',journal,{'request_key':'analytic-create-%04d'%n,'date':'2025-01-05','description':'Prueba','lines':[{'account_id':accounts[dr],'debit':cents,'credit':0},{'account_id':accounts[cr],'debit':0,'credit':cents}]})['id']
   if post:q(a,'POST',journal+'/'+str(j)+'/post',{'request_key':'analytic-post-%04d'%n,'revision':0})
  path=pa+'/management/analytics'
  cost=q(a,'POST',path+'/dimensions',{'code':'COSTE','name':'Centros de coste'})['id']
  proj=q(a,'POST',path+'/dimensions',{'code':'PROY','name':'Proyectos'})['id']
  q(a,'POST',path+'/dimensions',{'code':'COSTE','name':'Duplicado'},409)
  adm=q(a,'POST',path+'/dimensions/'+str(cost)+'/values',{'code':'ADM','name':'Administración'})['id']
  log=q(a,'POST',path+'/dimensions/'+str(cost)+'/values',{'code':'LOG','name':'Logística'})['id']
  p=q(a,'POST',path+'/dimensions/'+str(proj)+'/values',{'code':'P1','name':'Proyecto 1'})['id']
  other=q(b,'POST',pb+'/management/analytics/dimensions',{'code':'OTRO','name':'Otra empresa'})['id']
  q(a,'POST',path+'/dimensions/'+str(other)+'/values',{'code':'X','name':'No'},404)
  params='?year_id='+str(year)+'&dimension_id='+str(cost)
  ls=q(a,'GET',path+'/lines'+params)['items'];self.assertEqual(len(ls),3)
  expense,income,negative=[x['id'] for x in ls]
  url=path+'/lines/'+str(expense)
  data={'dimension_id':cost,'revision':0,'items':[{'value_id':adm,'cents':60000},{'value_id':log,'cents':40000}],'reason':'Reparto'}
  q(a,'PUT',url,{**data,'items':[{'value_id':p,'cents':1}]},404)
  q(a,'PUT',url,{**data,'items':[{'value_id':adm,'cents':100002}]},422)
  q(a,'PUT',url,{**data,'items':[{'value_id':adm,'cents':1}]*2},422)
  first=q(a,'PUT',url,data)
  q(a,'PUT',url,data,409)
  q(a,'PUT',path+'/lines/'+str(income),{'dimension_id':cost,'revision':0,'items':[{'value_id':adm,'cents':200000}],'reason':'Ingreso'})
  q(a,'PUT',path+'/lines/'+str(negative),{'dimension_id':cost,'revision':0,'items':[{'value_id':log,'cents':10001}],'reason':'Abono'})
  q(a,'PUT',url,{'dimension_id':proj,'revision':0,'items':[{'value_id':p,'cents':100001}],'reason':'Proyecto'})
  report=q(a,'GET',path+'/report'+params)
  self.assertTrue(report['reconciled'])
  self.assertEqual(report['totals'],{'income_cents':200000,'expense_cents':90000,'margin_cents':110000})
  groups={x['value_id']:x for x in report['groups']}
  self.assertEqual(groups[None]['expense_cents'],1)
  self.assertEqual(groups[log]['expense_cents'],29999)
  self.assertEqual(report['fully_allocated_lines'],2)
  self.assertEqual(q(a,'GET',path+'/report?year_id='+str(year)+'&dimension_id='+str(proj))['totals'],report['totals'])
  cut=report['allocation_cut']
  revision={'dimension_id':cost,'revision':1,'items':[],'reason':'Desimputación'}
  with ThreadPoolExecutor(max_workers=2) as pool:
   rs=list(pool.map(lambda _:a.put(url,json=revision),range(2)))
  self.assertEqual(sorted(x.status_code for x in rs),[200,409])
  self.assertEqual(q(a,'GET',path+'/report'+params+'&allocation_cut='+str(cut))['groups'],report['groups'])
  now=q(a,'GET',path+'/report'+params)
  self.assertEqual(next(x for x in now['groups'] if x['value_id'] is None)['expense_cents'],100001)
  self.assertEqual(now['totals'],report['totals'])
  self.assertEqual(q(a,'GET',path+'/report'+params+'&as_of=0')['line_count'],0)
  q(b,'GET',path+'/report'+params,status=403)
  q(b,'GET',pb+'/management/analytics/lines/'+str(expense)+'?dimension_id='+str(other),status=404)
  uid=q(a,'POST',pa+'/users',{'email':'analytics-read@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'analytics-read@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['contabilidad']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',path+'/report'+params,status=403)
  per['analitica']='read';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',path+'/report'+params)
  q(v,'PUT',url,{**data,'revision':2},403)
  with base.erp.db() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries WHERE company_id=?',(co,)).fetchone()[0],4)
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM analytic_allocations')
  from integrity_report import inspect
  result=inspect(base.erp.DB);self.assertTrue(result['ok'],result)
