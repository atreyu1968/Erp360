import sqlite3
from concurrent.futures import ThreadPoolExecutor
import test_v03 as base

class ManagementBudgets(base.V03):
 def test_budget_lifecycle(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  year=q(a,'POST',pa+'/accounting/years',{'label':'2025','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
  period=q(a,'GET',pa+'/accounting/years/'+str(year))['periods'][0]['id']
  expense=q(a,'POST',pa+'/accounting/accounts',{'code':'600','name':'Compras'})['id']
  income=q(a,'POST',pa+'/accounting/accounts',{'code':'700','name':'Ventas'})['id']
  other=q(b,'POST',pb+'/accounting/accounts',{'code':'600','name':'Otra empresa'})['id']
  path=pa+'/management/budgets'
  self.assertEqual(q(a,'GET',path+'/options?year_id='+str(year))['year_id'],year)
  plan=[dict(period_id=period,account_id=expense,center_id=None,planned_cents=10000),dict(period_id=period,account_id=income,center_id=None,planned_cents=20000)]
  payload={'year_id':year,'code':'BASE','name':'Presupuesto base','items':plan,'reason':'Ensayo'}
  q(b,'POST',path,payload,403)
  q(a,'POST',path,{**payload,'items':[{**plan[0],'account_id':other}]},404)
  q(a,'POST',path,{**payload,'items':plan+plan},422)
  q(a,'POST',path,{**payload,'items':[{**plan[0],'planned_cents':True}]},422)
  created=q(a,'POST',path,payload);i=created['id'];url=path+'/'+str(i)
  q(a,'POST',path,payload,409)
  q(b,'GET',url,status=403)
  q(b,'GET',url.replace(pa,pb,1),status=404)
  q(a,'GET',url+'/comparison',status=409)
  self.assertEqual(q(a,'GET',url+'/comparison?revision=1')['totals']['planned_margin_cents'],10000)
  approval={'revision':1,'digest':created['digest'],'reason':'Revisión de dirección'}
  q(a,'POST',url+'/approve',approval,403)
  uid=q(a,'POST',pa+'/users',{'email':'budget-review@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'budget-review@example.org','password':base.PW})
  q(v,'GET',url,status=403)
  per={k:'none' for k in base.erp.MODULES};per.update(contabilidad='read',gestion='read')
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',url);q(v,'POST',url+'/approve',approval,403)
  q(v,'PUT',url,{'revision':1,'items':plan,'reason':'No autorizado'},403)
  per['gestion_aprobacion']='write'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'POST',url+'/approve',{**approval,'digest':'0'*64},409)
  self.assertEqual(q(v,'POST',url+'/approve',approval)['revision'],2)
  self.assertEqual(q(a,'GET',url+'/comparison')['revision'],2)
  # CRM compares only approved budgets and natural-month sales accounts.
  crm=pa+'/crm/forecast/budgets'
  self.assertEqual(q(a,'GET',crm)['items'][0]['revision'],2)
  compare=crm+'/'+str(i)+'?start=2025-01&months=2'
  forecast=q(a,'GET',compare)
  self.assertEqual(forecast['revision'],2)
  self.assertEqual(forecast['monthly'][0]['budget_cents'],20000)
  self.assertEqual(forecast['monthly'][0]['posted_sales_cents'],0)
  self.assertEqual(forecast['monthly'][0]['forecast_gap_cents'],-20000)
  self.assertIsNone(forecast['monthly'][1]['budget_cents'])
  self.assertEqual(forecast['monthly'][0]['alerts'],['posted_shortfall'])
  self.assertEqual(forecast['monthly'][1]['alerts'],['budget_missing'])
  self.assertEqual(forecast['monthly'][0]['posted_execution_bp'],0)
  self.assertIsNone(forecast['monthly'][1]['posted_execution_bp'])
  from crm_forecast_reports import shortfall,execution
  self.assertTrue(shortfall(90,100,1000))
  self.assertFalse(shortfall(91,100,1000))
  self.assertFalse(shortfall(100,100,0))
  self.assertEqual(execution(-25,100),-2500)
  self.assertIsNone(execution(100,0))
  q(a,'GET',compare+'&threshold_bp=10001',status=422)
  from io import BytesIO
  from openpyxl import load_workbook
  export=crm+'/'+str(i)+'/export?start=2025-01&months=2&format='
  for fmt in ('pdf','xlsx'):
   response=a.get(export+fmt)
   self.assertEqual(response.status_code,200)
   self.assertTrue(response.content.startswith(b'%PDF' if fmt=='pdf' else b'PK'))
   self.assertEqual(response.headers['cache-control'],'no-store')
   self.assertEqual(b.get(export+fmt).status_code,403)
   self.assertEqual(v.get(export+fmt).status_code,403)
   if fmt=='xlsx':
    wb=load_workbook(BytesIO(response.content))
    self.assertEqual(wb['Contraste mensual']['E2'].value,200)
    self.assertEqual(wb['Alertas']['B2'].value,'Ventas contabilizadas inferiores al presupuesto')
  q(a,'GET',export+'csv',status=422)
  q(a,'GET',export+'xlsx&revision=1',status=422)
  q(a,'GET',compare+'&revision=1',status=422)
  q(b,'GET',compare,status=403)
  q(v,'GET',compare,status=403)

  new=[{**plan[0],'planned_cents':11000},plan[1]]
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda _:a.put(url,json={'revision':2,'items':new,'reason':'Revisión'}),range(2)))
  self.assertEqual(sorted(r.status_code for r in results),[200,409])
  self.assertEqual(q(a,'GET',url)['latest_revision'],3)
  self.assertEqual(q(a,'GET',url+'/comparison')['totals']['planned_margin_cents'],10000)
  self.assertEqual(q(a,'GET',url+'/comparison?revision=3')['totals']['planned_margin_cents'],9000)
  self.assertEqual(q(a,'GET',url+'?revision=1')['snapshot'],q(a,'GET',url+'?revision=2')['snapshot'])
  with base.erp.db() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],0)
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM management_budget_revisions')
  cash=q(a,'POST',pa+'/accounting/accounts',{'code':'572','name':'Bancos'})['id']
  for n,account in enumerate((income,expense)):
   lines=[dict(account_id=cash,debit=25000,credit=0),dict(account_id=income,debit=0,credit=25000)] if n==0 else [dict(account_id=expense,debit=9000,credit=0),dict(account_id=cash,debit=0,credit=9000)]
   j=q(a,'POST',pa+'/accounting/journal',dict(request_key='crm-budget-create-%04d'%n,date='2025-01-05',description='Prueba',lines=lines))['id']
   q(a,'POST',pa+'/accounting/journal/'+str(j)+'/post',dict(request_key='crm-budget-post-%04d'%n,revision=0))
  actual=q(a,'GET',compare)['monthly'][0]
  self.assertEqual(actual['posted_sales_cents'],25000)
  self.assertEqual(actual['posted_gap_cents'],5000)
  self.assertEqual(actual['posted_execution_bp'],12500)
  self.assertEqual(actual['alerts'],[])
  unified=pa+'/crm/dashboard/integrated?goal_month=2025-01&budget_id='+str(i)+'&revision=2'
  combined=q(a,'GET',unified)
  self.assertEqual(combined['budget']['monthly'][0]['posted_sales_cents'],25000)
  self.assertEqual(combined['budget']['revision'],2)
  response=a.get(pa+'/crm/dashboard/integrated/export?format=xlsx&goal_month=2025-01&budget_id='+str(i)+'&revision=2')
  self.assertEqual(response.status_code,200)
  wb=load_workbook(BytesIO(response.content))
  self.assertEqual(wb['Contraste mensual']['F2'].value,250)
  self.assertIn('Rentabilidad resumen',wb.sheetnames)
  q(v,'GET',unified,status=403)
  q(a,'GET',unified.replace('revision=2','revision=1'),status=422)
  # A reviewer may approve budgets but cannot read commercial data without CRM and customer permissions.
  per.update(crm='read',clientes='read')
  q(a,'PUT',pa+'/users/'+str(uid),dict(role='consulta',permissions=per))
  self.assertEqual(q(v,'GET',compare)['monthly'][0]['posted_sales_cents'],25000)
  self.assertEqual(v.get(export+'xlsx').status_code,200)
  for missing in ('crm','clientes','gestion','contabilidad'):
   q(a,'PUT',pa+'/users/'+str(uid),dict(role='consulta',permissions={**per,missing:'none'}))
   q(v,'GET',crm,status=403)
   q(v,'GET',compare,status=403)
   self.assertEqual(v.get(export+'pdf').status_code,403)
   self.assertEqual(v.get(export+'xlsx').status_code,403)
  q(a,'PUT',pa+'/users/'+str(uid),dict(role='consulta',permissions=per))
  from integrity_report import inspect
  result=inspect(base.erp.DB)
  self.assertTrue(result['ok'],result)
