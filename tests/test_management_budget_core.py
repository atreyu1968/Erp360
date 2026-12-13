from fastapi import HTTPException
from management_budget_core import compare,compute
import test_v03 as base

class BudgetCore(base.V03):
 def test_variances(self):
  p=[dict(period_id=1,account_id=1,account_code='600',center_id=None,planned_cents=10000),
     dict(period_id=1,account_id=2,account_code='700',center_id=None,planned_cents=20000)]
  a=[dict(period_id=1,account_id=1,account_code='600',center_id=None,actual_cents=12000),
     dict(period_id=1,account_id=2,account_code='700',center_id=None,actual_cents=25000),
     dict(period_id=1,account_id=1,account_code='600',center_id=5,actual_cents=1000)]
  d=compare(p,a)
  self.assertEqual(d['totals']['planned_margin_cents'],10000)
  self.assertEqual(d['totals']['actual_margin_cents'],12000)
  self.assertEqual(d['totals']['margin_variance_cents'],2000)
  self.assertFalse(d['rows'][1]['budgeted'])
  self.assertEqual([x['favorable_cents'] for x in d['rows']],[-2000,-1000,5000])
  with self.assertRaises(HTTPException):compare(p+p,a)
 def test_posted_journal_only(self):
  q=self.req;a=self.a;pa=self.pa;co=int(pa.rsplit('/',1)[1])
  y=q(a,'POST',pa+'/accounting/years',{'label':'2025','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
  period=q(a,'GET',pa+'/accounting/years/'+str(y))['periods'][0]['id']
  ids={}
  for code in ('572','600','700'):
   ids[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  path=pa+'/accounting/journal'
  for n,(dr,cr,amount,post) in enumerate([('600','572',12000,True),('572','700',25000,True),('600','572',99000,False)]):
   j=q(a,'POST',path,{'request_key':'budget-create-%04d'%n,'date':'2025-01-05','description':'Prueba','lines':[{'account_id':ids[dr],'debit':amount,'credit':0},{'account_id':ids[cr],'debit':0,'credit':amount}]})['id']
   if post:q(a,'POST',path+'/'+str(j)+'/post',{'request_key':'budget-post-%04d'%n,'revision':0})
  plan=[dict(period_id=period,account_id=ids['600'],center_id=None,planned_cents=10000),
        dict(period_id=period,account_id=ids['700'],center_id=None,planned_cents=20000)]
  foreign=q(self.b,'POST',self.pb+'/accounting/accounts',{'code':'600','name':'Otra empresa'})['id']
  with base.erp.db() as c:
   c.execute('BEGIN')
   d=compute(c,co,y,plan)
   self.assertEqual(d['totals']['actual_expense_cents'],12000)
   self.assertEqual(d['totals']['actual_income_cents'],25000)
   self.assertEqual(d['totals']['margin_variance_cents'],3000)
   self.assertEqual(compute(c,co,y,plan,0)['totals']['actual_margin_cents'],0)
   for invalid in ([{**plan[0],'account_id':foreign}], [{**plan[0],'planned_cents':True}], [{**plan[0],'account_id':ids['572']}],plan+plan):
    with self.assertRaises(HTTPException):compute(c,co,y,invalid)
   with self.assertRaises(HTTPException):compute(c,co,y,plan,99999)
