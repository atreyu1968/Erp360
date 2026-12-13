import io
from openpyxl import load_workbook
from management_variances import ratio
import test_v03 as base

class Variances(base.V03):
 def test_ratios(self):
  self.assertEqual(ratio(1,3),3333)
  self.assertEqual(ratio(-1,32),-313)
  self.assertIsNone(ratio(1,0))
  self.assertIsNone(ratio(1,-1))
 def test_execution(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  year=q(a,'POST',pa+'/accounting/years',{'label':'2025','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
  periods=q(a,'GET',pa+'/accounting/years/'+str(year))['periods']
  accounts={}
  for code in ('572','600','621','700'):
   accounts[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  center=q(a,'POST',pa+'/centers',{'code':'C1','name':'Central'})['id']
  foreign=q(b,'POST',pb+'/centers',{'code':'C2','name':'Otra'})['id']
  plan=[]
  for p,code,cents,z in [(0,'600',10000,None),(0,'700',20000,None),(1,'600',10000,center),(1,'621',0,center)]:
   plan.append({'period_id':periods[p]['id'],'account_id':accounts[code],'center_id':z,'planned_cents':cents})
  i=q(a,'POST',pa+'/management/budgets',{'year_id':year,'code':'BASE','name':'Presupuesto','items':plan,'reason':'Ensayo'})['id']
  journal=pa+'/accounting/journal'
  for n,(dr,cr,cents,day,z,post) in enumerate([('600','572',12000,'2025-01-05',None,True),('572','700',25000,'2025-01-05',None,True),('600','572',9000,'2025-02-05',center,True),('621','572',500,'2025-02-05',center,True),('572','700',1000,'2025-02-05',center,True),('600','572',99999,'2025-02-05',center,False)]):
   j=q(a,'POST',journal,{'request_key':'variance-create-%04d'%n,'date':day,'center_id':z,'description':'Prueba','lines':[{'account_id':accounts[dr],'debit':cents,'credit':0},{'account_id':accounts[cr],'debit':0,'credit':cents}]})['id']
   if post:q(a,'POST',journal+'/'+str(j)+'/post',{'request_key':'variance-post-%04d'%n,'revision':0})
  url=pa+'/management/budgets/'+str(i)+'/execution'
  q(a,'GET',url,status=409)
  params='?revision=1&first=1&last=2'
  d=q(a,'GET',url+params)
  self.assertEqual(d['totals']['actual_income_cents'],26000)
  self.assertEqual(d['totals']['actual_expense_cents'],21500)
  self.assertEqual(d['totals']['margin_variance_cents'],4500)
  self.assertEqual(d['periods'][0]['totals']['margin_variance_cents'],3000)
  self.assertEqual(d['periods'][1]['cumulative'],d['totals'])
  self.assertEqual(d['alerts'],{'unbudgeted':1,'zero_budget':1,'unfavorable':1})
  self.assertEqual(q(a,'GET',url+params+'&alerts_only=true')['row_count'],3)
  self.assertEqual(q(a,'GET',url+params+'&threshold=2001')['alerts']['unfavorable'],0)
  self.assertEqual(q(a,'GET',url+params+'&center_id=0')['totals']['actual_income_cents'],25000)
  self.assertEqual(q(a,'GET',url+params+'&center_id='+str(center))['totals']['actual_expense_cents'],9500)
  self.assertEqual(q(a,'GET',url+params+'&as_of=0')['totals']['actual_income_cents'],0)
  self.assertEqual(q(a,'GET',url+'?revision=1&first=2&last=2')['totals']['margin_variance_cents'],1500)
  q(a,'GET',url+params+'&center_id='+str(foreign),status=404)
  q(a,'GET',url+'?revision=1&first=3&last=2',status=422)
  q(b,'GET',url+params,status=403)
  q(b,'GET',url+'/export'+params+'&format=xlsx',status=403)
  x=a.get(url+'/export'+params+'&format=xlsx')
  self.assertEqual(x.status_code,200,x.text if x.status_code!=200 else '')
  self.assertEqual(x.headers['cache-control'],'no-store')
  wb=load_workbook(io.BytesIO(x.content))
  self.assertEqual(wb.sheetnames,['Identificación','Resumen','Períodos','Acumulado','Cuentas','Centros','Partidas'])
  self.assertEqual(wb['Resumen']['G2'].value,45)
  self.assertEqual(wb['Acumulado']['H3'].value,45)
  pdf=a.get(url+'/export'+params+'&format=pdf')
  self.assertEqual(pdf.status_code,200)
  self.assertTrue(pdf.content.startswith(b'%PDF'))
