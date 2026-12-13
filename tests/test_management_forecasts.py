import io
from openpyxl import load_workbook
from management_forecasts import factor
from fastapi import HTTPException
import test_v03 as base

class Forecasts(base.V03):
 def test_factor(self):
  self.assertEqual(factor(101,5000),51)
  self.assertEqual(factor(-101,5000),-51)
  with self.assertRaises(HTTPException):factor(100,30001)
  with self.assertRaises(HTTPException):factor(100,True)
 def test_forecast(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  year=q(a,'POST',pa+'/accounting/years',{'label':'2025','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
  periods=q(a,'GET',pa+'/accounting/years/'+str(year))['periods']
  ids={}
  for code in ('572','600','700','570','57000001'):
   ids[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  q(a,'POST',pa+'/treasury/accounts',{'code':'CAJA','name':'Caja','kind':'caja','account_id':ids['57000001']})
  plan=[]
  for p,inc,exp in [(0,20000,10000),(1,30000,20000)]:
   for code,cents in [('700',inc),('600',exp)]:
    plan.append(dict(period_id=periods[p]['id'],account_id=ids[code],center_id=None,planned_cents=cents))
  root=pa+'/management/budgets'
  made=q(a,'POST',root,{'year_id':year,'code':'BASE','name':'Presupuesto','items':plan,'reason':'Ensayo'})
  journal=pa+'/accounting/journal'
  for n,(dr,cr,cents,day) in enumerate([('57000001','700',25000,'2025-01-05'),('600','57000001',12000,'2025-01-06'),('57000001','700',5000,'2025-02-05')]):
   j=q(a,'POST',journal,{'request_key':'forecast-create-request-%04d'%n,'date':day,'description':'Prueba','lines':[{'account_id':ids[dr],'debit':cents,'credit':0},{'account_id':ids[cr],'debit':0,'credit':cents}]})['id']
   q(a,'POST',journal+'/'+str(j)+'/post',{'request_key':'forecast-post-request-%04d'%n,'revision':0})
  path=root+'/'+str(made['id'])+'/forecast'
  q(a,'GET',path,status=409)
  args='?revision=1&completed=1'
  d=q(a,'GET',path+args)
  s=d['scenarios']
  self.assertEqual(s['base']['totals']['actual_margin_cents'],13000)
  self.assertEqual(s['base']['totals']['projected_margin_cents'],23000)
  self.assertEqual(s['base']['totals']['future_posted_income_cents'],5000)
  self.assertEqual(s['base']['totals']['variance_cents'],3000)
  self.assertEqual(s['conservador']['totals']['projected_margin_cents'],16500)
  self.assertEqual(s['favorable']['totals']['projected_margin_cents'],27000)
  self.assertEqual(d['missing_future_periods'],list(range(3,13)))
  self.assertEqual(q(a,'GET',path+args+'&base_income=0')['scenarios']['base']['totals']['projected_income_cents'],25000)
  self.assertEqual(q(a,'GET',path+'?revision=1&completed=12')['scenarios']['base']['totals']['projected_margin_cents'],18000)
  q(a,'GET',path+args+'&base_expense=30001',status=422)
  q(a,'GET',path+'?revision=1&completed=99',status=422)
  q(b,'GET',path+args,status=403)
  cash='&cash_cutoff=2025-01-31&cash_horizon=30&cash_minimum=15000'
  c=q(a,'GET',path+args+cash)
  self.assertEqual(c['liquidity']['scenarios']['base']['opening'],13000)
  self.assertEqual(c['liquidity']['scenarios']['base']['maximum_gap'],2000)
  self.assertEqual(c['scenarios'],s)
  q(a,'GET',path+args+cash+'&center_id=0',status=422)
  uid=q(a,'POST',pa+'/users',{'email':'forecast-review@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'forecast-review@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per.update(contabilidad='read',gestion='read')
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',path+args);q(v,'GET',path+args+cash,status=403)
  q(v,'GET',path+'/export'+args+cash+'&format=xlsx',status=403)
  x=a.get(path+'/export'+args+cash+'&format=xlsx');self.assertEqual(x.status_code,200)
  wb=load_workbook(io.BytesIO(x.content))
  self.assertEqual(wb.sheetnames,['Identificación','Escenarios','Conservador','Base','Favorable','Liquidez','Exclusiones liquidez','Advertencias liquidez'])
  self.assertEqual(wb['Escenarios']['F3'].value,230)
  p=a.get(path+'/export'+args+'&format=pdf');self.assertEqual(p.status_code,200);self.assertTrue(p.content.startswith(b'%PDF'))
