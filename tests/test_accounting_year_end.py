import test_v03 as base
from concurrent.futures import ThreadPoolExecutor
from integrity_report import inspect

class YearEnd(base.V03):
 def fixtures(self):
  q=self.req;a=self.a;pa=self.pa
  years=[]
  for n in (2026,2027):
   years.append(q(a,'POST',pa+'/accounting/years',{'label':str(n),'start_date':str(n)+'-01-01','end_date':str(n)+'-12-31'})['id'])
  chart={}
  for code in ('100','572','129','430','700','600','400'):
   chart[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  z=q(a,'POST',pa+'/centers',{'code':'01','name':'Central'})['id']
  def entry(n,dr,cr,amount,center):
   ep=pa+'/accounting/journal'
   i=q(a,'POST',ep,{'request_key':'yearend-create-%04d'%n,'date':'2026-12-01','description':'Prueba','center_id':center,'lines':[{'account_id':chart[dr],'debit':amount,'credit':0},{'account_id':chart[cr],'debit':0,'credit':amount}]})['id']
   q(a,'POST',ep+'/'+str(i)+'/post',{'request_key':'yearend-post-key-%04d'%n,'revision':0})
  entry(1,'572','100',100000,z);entry(2,'430','700',50000,z);entry(3,'600','400',20000,z)
  entry(4,'572','100',10000,None)
  return years,chart,z
 def lock(self,y):
  q=self.req;a=self.a;path=self.pa+'/accounting/years/'+str(y)
  for p in q(a,'GET',path)['periods'][:-1]:
   rev=q(a,'GET',path)['year']['revision']
   q(a,'PUT',path+'/periods/'+str(p['id']),{'status':'bloqueado','revision':p['revision'],'year_revision':rev,'reason':'Revisión'})
 def test_atomic_close_and_open(self):
  q=self.req;a=self.a;pa=self.pa;ys,chart,z=self.fixtures();y,n=ys;path=pa+'/accounting/year-end/'+str(y)
  q(a,'POST',path+'/preview',{'next_year_id':n},409)
  self.lock(y)
  p=q(a,'POST',path+'/preview',{'next_year_id':n});self.assertEqual(p['proposal']['financial']['profit_loss']['result'],30000)
  d={'next_year_id':n,'confirm':True,'reviewed_adjustments':True,'reason':'Cierre anual revisado','request_key':'yearend-close-test-0001','preview_hash':p['preview_hash']}
  q(a,'POST',path+'/close',{**d,'preview_hash':'bad'},409)
  self.assertIsNone(q(a,'GET',path)['closing'])
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.post(path+'/close',json=d),range(2)))
  self.assertEqual([r.status_code for r in rs],[200,200])
  self.assertEqual(rs[0].json()['closing']['id'],rs[1].json()['closing']['id'])
  x=q(a,'GET',path);self.assertEqual(x['year']['status'],'cerrado');self.assertEqual(len(x['closing']['entries']),5)
  self.assertTrue(all(v['status']=='bloqueado' for v in q(a,'GET',pa+'/accounting/years/'+str(y))['periods']))
  trial=q(a,'GET',pa+'/accounting/trial-balance?year_id='+str(y))
  self.assertEqual(trial['totals']['closing_debtor'],0);self.assertEqual(trial['totals']['closing_creditor'],0)
  old=q(a,'GET',pa+'/accounting/statements?year_id='+str(y));self.assertTrue(old['archived_preclose']);self.assertEqual(old['profit_loss']['result'],30000)
  new=q(a,'GET',pa+'/accounting/statements?year_id='+str(n));self.assertEqual(new['balance']['assets'],160000);self.assertEqual(new['balance']['equity'],140000);self.assertEqual(new['profit_loss']['result'],0)
  center=q(a,'GET',pa+'/accounting/trial-balance?year_id='+str(n)+'&center_id='+str(z))
  self.assertEqual(center['totals']['closing_debtor'],150000)
  opening=next(e for e in x['closing']['entries'] if e['kind']=='apertura')
  q(a,'POST',pa+'/accounting/journal/'+str(opening['id'])+'/reverse',{'date':'2027-01-02','reason':'No','request_key':'yearend-reverse-opening'},409)
  q(a,'POST',path+'/close',{**d,'request_key':'yearend-duplicate-close'},409)
  q(self.b,'GET',path,status=403)
  self.assertTrue(inspect(base.erp.DB)['ok'])
 def test_next_year_not_empty(self):
  q=self.req;a=self.a;pa=self.pa;ys,chart,z=self.fixtures();y,n=ys
  self.lock(y);path=pa+'/accounting/year-end/'+str(y)
  p=q(a,'POST',path+'/preview',{'next_year_id':n})
  q(a,'POST',pa+'/accounting/journal',{'request_key':'yearend-next-draft-0001','date':'2027-01-01','description':'Borrador','lines':[{'account_id':chart['572'],'debit':100,'credit':0},{'account_id':chart['100'],'debit':0,'credit':100}]})
  q(a,'POST',path+'/close',{'next_year_id':n,'confirm':True,'reviewed_adjustments':True,'reason':'Cierre','request_key':'yearend-stale-preview','preview_hash':p['preview_hash']},409)
  self.assertEqual(q(a,'GET',path)['year']['status'],'abierto')
  self.assertIsNone(q(a,'GET',path)['closing'])
