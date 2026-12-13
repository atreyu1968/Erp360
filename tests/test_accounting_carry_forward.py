"""FUN-02: carry forward open asset and adjustment schedules across year-end."""
import test_v03 as base
import test_accounting_year_end as year_end
from integrity_report import inspect

class AccountingCarryForward(base.V03):
 def test_cross_year_schedules(self):
  q=self.req;a=self.a;pa=self.pa
  years=[]
  for n in (2026,2027):
   years.append(q(a,'POST',pa+'/accounting/years',dict(label=str(n),start_date=f'{n}-01-01',end_date=f'{n}-12-31'))['id'])
  y,n=years
  q(a,'POST',pa+'/accounting/accounts/seed',{})
  chart={x['code']:x['id'] for x in q(a,'GET',pa+'/accounting/accounts')['accounts']}
  journal=pa+'/accounting/journal'
  def entry(key,day,dr,cr,amount):
   i=q(a,'POST',journal,dict(request_key='carry-entry-'+key,date=day,description='Ensayo '+key,
       lines=[dict(account_id=chart[dr],debit=amount,credit=0),dict(account_id=chart[cr],debit=0,credit=amount)]))['id']
   q(a,'POST',journal+'/'+str(i)+'/post',dict(request_key='carry-post-'+key,revision=0))
   x=q(a,'GET',journal+'/'+str(i))
   self.assertEqual((x['debit_total'],x['credit_total']),(amount,amount))
   return x['lines'][0]['id']
  entry('capital','2026-01-01','572','100',1000000)
  acquisition=entry('equipment','2026-12-01','217','572',365000)
  entry('revenue','2026-12-10','572','700',200000)
  entry('expense','2026-12-11','629','572',60000)
  prepaid=entry('insurance','2026-12-15','625','572',12000)
  asset=q(a,'POST',pa+'/accounting/assets',dict(request_key='carry-asset-create',confirm=True,
       acquisition_line_id=acquisition,code='AUD-EQ',name='Equipo de ensayo',in_service='2026-12-01',
       residual=0,life_months=12,accumulated_account_id=chart['281'],
       expense_account_id=chart['681'],loss_account_id=chart['671']))['id']
  ap=pa+'/accounting/assets/'+str(asset)
  adjustment=q(a,'POST',pa+'/accounting/adjustments',dict(request_key='carry-adjustment-create',confirm=True,
       kind='gasto_anticipado',code='AUD-ANT',description='Seguro de enero',evidence='Contrato ficticio',
       source_line_id=prepaid,initial_date='2026-12-31',start='2027-01-01',end='2027-01-31',
       offset_account_id=chart['480']))['id']
  ad=pa+'/accounting/adjustments/'+str(adjustment)
  def post_next(path,key,day,amount):
   m=q(a,'GET',path)['next']
   self.assertEqual(m['date'],day)
   d=dict(kind=m.get('kind','amortizacion'),date=day)
   v=q(a,'POST',path+'/preview',d)
   self.assertEqual(sum(l['debit'] for l in v['proposal']['journal']['lines']),amount)
   self.assertEqual(sum(l['credit'] for l in v['proposal']['journal']['lines']),amount)
   payload={**d,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'carry-event-'+key}
   result=q(a,'POST',path+'/post',payload)
   self.assertEqual(q(a,'POST',path+'/post',payload)['entry_id'],result['entry_id'])
  closing=pa+'/accounting/year-end/'+str(y)
  q(a,'POST',closing+'/preview',{'next_year_id':n},409)
  year_end.YearEnd.lock(self,y)
  q(a,'POST',closing+'/preview',{'next_year_id':n},409)
  post_next(ad,'deferral','2026-12-31',12000)
  q(a,'POST',closing+'/preview',{'next_year_id':n},409)
  post_next(ap,'depreciation-dec','2026-12-31',31000)
  self.assertEqual(q(a,'GET',ap)['net_value'],334000)
  self.assertEqual(q(a,'GET',ad)['pending_balance'],12000)
  statements=pa+'/accounting/statements?year_id='
  old=q(a,'GET',statements+str(y))
  self.assertEqual(old['profit_loss']['result'],109000)
  self.assertEqual(old['balance']['assets'],1109000)
  self.assertEqual(old['balance']['difference'],0)
  p=q(a,'POST',closing+'/preview',{'next_year_id':n})
  self.assertEqual(p['proposal']['financial']['profit_loss']['result'],109000)
  d=dict(next_year_id=n,confirm=True,reviewed_adjustments=True,reason='Ensayo anual',request_key='carry-close-2026',preview_hash=p['preview_hash'])
  q(a,'POST',closing+'/close',{**d,'preview_hash':'bad'},409)
  result=q(a,'POST',closing+'/close',d)
  self.assertEqual(q(a,'POST',closing+'/close',d)['closing']['id'],result['closing']['id'])
  self.assertEqual(q(a,'GET',closing)['year']['status'],'cerrado')
  trial=q(a,'GET',pa+'/accounting/trial-balance?year_id='+str(y))
  self.assertEqual((trial['totals']['closing_debtor'],trial['totals']['closing_creditor']),(0,0))
  archived=q(a,'GET',statements+str(y))
  self.assertTrue(archived['archived_preclose'])
  self.assertEqual(archived['profit_loss']['result'],109000)
  new=q(a,'GET',statements+str(n))
  self.assertEqual((new['balance']['assets'],new['profit_loss']['result']),(1109000,0))
  self.assertEqual(new['balance']['difference'],0)
  post_next(ad,'release-jan','2027-01-31',12000)
  post_next(ap,'depreciation-jan','2027-01-31',31000)
  self.assertTrue(q(a,'GET',ad)['complete'])
  self.assertEqual(q(a,'GET',ad)['pending_balance'],0)
  self.assertEqual(q(a,'GET',ap)['net_value'],303000)
  new=q(a,'GET',statements+str(n))
  self.assertEqual(new['profit_loss']['result'],-43000)
  self.assertEqual(new['balance']['assets'],1066000)
  self.assertEqual(new['balance']['difference'],0)
  q(self.b,'GET',statements+str(y),status=403)
  q(self.b,'GET',statements.replace(pa,self.pb)+str(y),status=404)
  self.assertTrue(inspect(base.erp.DB)['ok'])
