from management_review import sample
import test_v03 as base

class ManagementReview(base.V03):
 def test_review(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa=self.pa
  year=q(a,'POST',pa+'/accounting/years',{'label':'2025','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
  period=q(a,'GET',pa+'/accounting/years/'+str(year))['periods'][0]['id']
  ids={}
  for code in ('572','700','600'):
   ids[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  for n,(dr,cr,cents) in enumerate([('572','700',20000),('600','572',10001)]):
   j=q(a,'POST',pa+'/accounting/journal',{'request_key':'review-create-request-%04d'%n,'date':'2025-01-05','description':'Prueba','lines':[{'account_id':ids[dr],'debit':cents,'credit':0},{'account_id':ids[cr],'debit':0,'credit':cents}]})['id']
   q(a,'POST',pa+'/accounting/journal/'+str(j)+'/post',{'request_key':'review-post-request-%04d'%n,'revision':0})
  ap=pa+'/management/analytics'
  dim=q(a,'POST',ap+'/dimensions',{'code':'PR','name':'Proyectos'})['id']
  p=q(a,'POST',ap+'/dimensions/'+str(dim)+'/values',{'code':'P1','name':'Proyecto'})['id']
  args='?year_id='+str(year)+'&dimension_id='+str(dim)
  ls=q(a,'GET',ap+'/lines'+args)['items']
  q(a,'PUT',ap+'/lines/'+str(ls[1]['id']),{'dimension_id':dim,'revision':0,'items':[{'value_id':p,'cents':10000}],'reason':'Gastos'})
  bp=pa+'/management/budgets'
  made=q(a,'POST',bp,{'year_id':year,'code':'BASE','name':'Presupuesto','items':[{'period_id':period,'account_id':ids['700'],'center_id':None,'planned_cents':21000}],'reason':'Plan'})
  uid=q(a,'POST',pa+'/users',{'email':'management-audit@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'management-audit@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per.update(contabilidad='read',gestion='read',analitica='read',gestion_aprobacion='write')
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'POST',bp+'/'+str(made['id'])+'/approve',{'revision':1,'digest':made['digest'],'reason':'Aprobado'})
  kp=pa+'/management/kpis/goals/'
  dt='?start=2025-01-01&end=2025-12-31'
  goal={'target':100,'direction':'min','tolerance':0,'active':True}
  for metric in ('income','workers'):q(a,'PUT',kp+metric+dt,{'revision':0,'goal':goal,'reason':'Objetivo'})
  path=pa+'/management/review'
  self.assertEqual(q(a,'GET',path)['status'],'incomplete')
  self.assertEqual(q(a,'GET',path+'/options')['dimensions'][0]['id'],dim)
  d=q(a,'GET',path+args)
  self.assertEqual(d['status'],'ok')
  self.assertFalse(d['commercial_ready'])
  self.assertEqual(d['checks']['budgets']['checked'],2)
  self.assertEqual(d['checks']['allocations']['checked'],1)
  self.assertEqual(d['checks']['goals']['checked'],2)
  self.assertEqual(d['reconciliation']['analytic_difference'],{'income_cents':0,'expense_cents':0,'margin_cents':0})
  self.assertEqual(d['reconciliation']['budget_difference'],d['reconciliation']['analytic_difference'])
  self.assertEqual(q(v,'GET',path+args)['checks']['goals']['total'],1)
  q(b,'GET',path+args,status=403)
  q(a,'GET',path+'?year_id='+str(year),status=422)
  per['analitica']='none';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',path+args,status=403)
  q(v,'GET',path+'/options',status=403)
  with base.erp.db() as c:
   c.execute('CREATE TEMP TABLE review_samples(id INTEGER PRIMARY KEY)')
   c.executemany('INSERT INTO review_samples VALUES(?)',[(i,) for i in range(201)])
   self.assertEqual(sample(c,'review_samples','1=1',(),'id',lambda c,v:None),{'total':201,'checked':200,'errors':0,'status':'partial'})
   # Deliberately tamper with a disposable test database, never production.
   c.execute('DROP TRIGGER management_kpi_goals_no_update')
   c.execute("UPDATE management_kpi_goals SET digest=? WHERE metric='income'",('0'*64,))
  d=q(a,'GET',path+args)
  self.assertEqual(d['status'],'issues')
  self.assertEqual(d['checks']['goals']['errors'],1)
  from integrity_report import inspect
  self.assertFalse(inspect(base.erp.DB)['ok'])
