import io,sqlite3
from concurrent.futures import ThreadPoolExecutor
from openpyxl import load_workbook
import test_v03 as base

class Projects(base.V03):
 def test_project_budget(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  year=q(a,'POST',pa+'/accounting/years',{'label':'2025','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
  period=q(a,'GET',pa+'/accounting/years/'+str(year))['periods'][0]['id']
  ids={}
  for code in ('572','600','700'):
   ids[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  journal=pa+'/accounting/journal'
  for n,(dr,cr,cents) in enumerate([('600','572',100001),('572','700',200000)]):
   j=q(a,'POST',journal,{'request_key':'project-create-request-%04d'%n,'date':'2025-01-05','description':'Prueba','lines':[{'account_id':ids[dr],'debit':cents,'credit':0},{'account_id':ids[cr],'debit':0,'credit':cents}]})['id']
   q(a,'POST',journal+'/'+str(j)+'/post',{'request_key':'project-post-request-%04d'%n,'revision':0})
  ap=pa+'/management/analytics'
  dim=q(a,'POST',ap+'/dimensions',{'code':'PR','name':'Proyectos'})['id']
  p=q(a,'POST',ap+'/dimensions/'+str(dim)+'/values',{'code':'P1','name':'Proyecto 1'})['id']
  z=q(a,'POST',ap+'/dimensions/'+str(dim)+'/values',{'code':'P2','name':'Proyecto 2'})['id']
  params='?year_id='+str(year)+'&dimension_id='+str(dim)
  ls=q(a,'GET',ap+'/lines'+params)['items']
  q(a,'PUT',ap+'/lines/'+str(ls[0]['id']),{'dimension_id':dim,'revision':0,'items':[{'value_id':p,'cents':60000},{'value_id':z,'cents':40000}],'reason':'Gastos'})
  q(a,'PUT',ap+'/lines/'+str(ls[1]['id']),{'dimension_id':dim,'revision':0,'items':[{'value_id':p,'cents':150000}],'reason':'Ingresos'})
  root=pa+'/management/projects';path=root+'/'+str(p)
  self.assertEqual(len(q(a,'GET',root+'/options'+params)['items']),2)
  budget=path+'/budget'+params;report=path+'/report'+params
  self.assertEqual(q(a,'GET',budget)['revision'],0)
  x=q(a,'GET',report)
  self.assertIsNone(x['totals']['planned_margin_cents'])
  self.assertEqual(x['totals']['margin_cents'],90000)
  self.assertEqual(x['reconciliation']['unassigned']['expense_cents'],1)
  self.assertEqual(x['reconciliation']['unassigned']['income_cents'],50000)
  self.assertEqual(x['reconciliation']['other_values']['expense_cents'],40000)
  self.assertEqual(x['totals']['other_expense_cents'],60000)
  cut=x['allocation_cut']
  plan=[{'period_id':period,'income_cents':140000,'expense_cents':65000}]
  data={'revision':0,'items':plan,'reason':'Plan inicial'}
  q(a,'PUT',budget,{**data,'items':plan+plan},422)
  q(a,'PUT',budget,{**data,'items':[{**plan[0],'income_cents':True}]},422)
  made=q(a,'PUT',budget,data)
  q(a,'PUT',budget,data,409)
  self.assertIsNone(q(a,'GET',report)['revision'])
  self.assertEqual(q(a,'GET',report+'&revision=1')['totals']['variance_cents'],15000)
  approval={'revision':1,'digest':made['digest'],'reason':'Revisado'}
  q(a,'POST',path+'/approve'+params,approval,403)
  uid=q(a,'POST',pa+'/users',{'email':'project-review@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'project-review@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per.update(contabilidad='read',gestion='read',analitica='read',gestion_aprobacion='write')
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'POST',path+'/approve'+params,approval)
  self.assertEqual(q(a,'GET',report)['revision'],2)
  revised={'revision':2,'items':[{**plan[0],'expense_cents':70000}],'reason':'Nuevo plan'}
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.put(budget,json=revised),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  self.assertEqual(q(a,'GET',report)['revision'],2)
  self.assertEqual(q(a,'GET',report+'&revision=3')['totals']['variance_cents'],20000)
  q(a,'PUT',ap+'/lines/'+str(ls[0]['id']),{'dimension_id':dim,'revision':1,'items':[],'reason':'Retirar'})
  self.assertEqual(q(a,'GET',report)['totals']['expense_cents'],0)
  self.assertEqual(q(a,'GET',report+'&allocation_cut='+str(cut))['totals']['expense_cents'],60000)
  self.assertEqual(q(a,'GET',report+'&as_of=0')['totals']['income_cents'],0)
  q(b,'GET',report,status=403)
  q(v,'PUT',budget,{**revised,'revision':3},403)
  x=a.get(path+'/report/export'+params+'&format=xlsx');self.assertEqual(x.status_code,200)
  wb=load_workbook(io.BytesIO(x.content));self.assertEqual(wb.sheetnames,['Identificación','Resumen','Períodos','Conciliación'])
  self.assertEqual(wb['Resumen']['A2'].value,1500)
  y=a.get(path+'/report/export'+params+'&format=pdf');self.assertEqual(y.status_code,200);self.assertTrue(y.content.startswith(b'%PDF'))
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM project_budget_events')
  from integrity_report import inspect
  result=inspect(base.erp.DB);self.assertTrue(result['ok'],result)
