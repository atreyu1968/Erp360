from concurrent.futures import ThreadPoolExecutor
from accounting_adjustments import monthly
from integrity_report import inspect
import test_v03 as base

class Adjustments(base.V03):
 def fixtures(self):
  q=self.req;a=self.a;pa=self.pa
  for year in (2026,2027):
   q(a,'POST',pa+'/accounting/years',{'label':str(year),'start_date':str(year)+'-01-01','end_date':str(year)+'-12-31'})
  q(a,'POST',pa+'/accounting/accounts/seed',{})
  chart={x['code']:x['id'] for x in q(a,'GET',pa+'/accounting/accounts')['accounts']}
  for code in ('4109','4309'):
   if code not in chart:chart[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Pendiente de factura'})['id']
  return chart
 def source(self,chart,sale=False):
  q=self.req;a=self.a;ep=self.pa+'/accounting/journal'
  ls=[{'account_id':chart['700' if sale else '625'],'debit':0 if sale else 12000,'credit':12000 if sale else 0},{'account_id':chart['572'],'debit':12000 if sale else 0,'credit':0 if sale else 12000}]
  i=q(a,'POST',ep,{'request_key':'adjustment-source-'+str(sale),'date':'2026-12-15','description':'Servicio','lines':ls})['id']
  q(a,'POST',ep+'/'+str(i)+'/post',{'request_key':'adjustment-source-post-'+str(sale),'revision':0})
  return i,q(a,'GET',ep+'/'+str(i))['lines'][0]['id']
 def post_next(self,path,key):
  q=self.req;a=self.a;n=q(a,'GET',path)['next'];d={'kind':n['kind'],'date':n['date']}
  v=q(a,'POST',path+'/preview',d);req={**d,'preview_hash':v['preview_hash'],'confirm':True,'request_key':key}
  j=q(a,'POST',path+'/post',req)['entry_id'];self.assertTrue(q(a,'POST',path+'/post',req)['replayed'])
  return v['proposal'],j
 def test_rounding(self):
  for start,end,amount in [('2024-02-29','2025-02-28',12345),('2026-01-01','2026-12-31',1),('2026-12-31','2027-01-01',500)]:
   self.assertEqual(sum(v['amount'] for v in monthly(start,end,amount)),amount)
 def test_anticipations_cross_year(self):
  q=self.req;a=self.a;pa=self.pa;ep=pa+'/accounting/adjustments';chart=self.fixtures()
  for sale in (False,True):
   j,line=self.source(chart,sale)
   d={'request_key':'adjustment-plan-'+str(sale),'confirm':True,'kind':'ingreso_anticipado' if sale else 'gasto_anticipado','code':'ANT-'+str(sale),'description':'Servicio anual','evidence':'Contrato '+str(sale),'source_line_id':line,'initial_date':'2026-12-15','start':'2027-01-01','end':'2027-02-28','offset_account_id':chart['485' if sale else '480']}
   i=q(a,'POST',ep,d)['id'];path=ep+'/'+str(i)
   q(a,'POST',ep,{**d,'request_key':'adjustment-duplicate-'+str(sale),'code':'OTHER'},409)
   q(a,'POST',pa+'/accounting/journal/'+str(j)+'/reverse',{'date':'2026-12-31','reason':'No','request_key':'adjustment-reverse-source'},409)
   p,e=self.post_next(path,'adjustment-initial-'+str(sale));self.assertEqual(p['journal']['lines'][0]['debit'],12000 if sale else 0)
   self.assertEqual(q(a,'GET',path)['pending_balance'],12000)
   for n in (1,2):self.post_next(path,'adjustment-release-'+str(sale)+'-'+str(n))
   x=q(a,'GET',path);self.assertTrue(x['complete']);self.assertEqual(x['pending_balance'],0)
   self.assertEqual(q(a,'GET',pa+'/accounting/journal/'+str(e))['adjustments'][0]['id'],i)
  self.assertTrue(inspect(base.erp.DB)['ok'])
 def test_accruals_permissions_concurrency(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa=self.pa;ep=pa+'/accounting/adjustments';chart=self.fixtures()
  for sale in (False,True):
   d={'request_key':'accrual-create-'+str(sale),'confirm':True,'kind':'ingreso_devengado' if sale else 'gasto_devengado','code':'DEV-'+str(sale),'description':'Servicio pendiente','evidence':'Contrato '+str(sale),'initial_date':'2026-12-31','end':'2027-01-01','amount':10000,'account_id':chart['700' if sale else '629'],'offset_account_id':chart['4309' if sale else '4109']}
   i=q(a,'POST',ep,d)['id'];path=ep+'/'+str(i)
   q(a,'POST',ep,{**d,'code':'DUP','request_key':'accrual-duplicate-'+str(sale)},409)
   years=q(a,'GET',pa+'/accounting/years')['years'];year=next(z for z in years if z['label']=='2026');yp=pa+'/accounting/years/'+str(year['id']);period=q(a,'GET',yp)['periods'][-1]
   q(a,'PUT',yp+'/periods/'+str(period['id']),{'status':'bloqueado','revision':period['revision'],'year_revision':year['revision'],'reason':'Cierre'},409)
   p=q(a,'POST',path+'/preview',{'kind':'devengo','date':'2026-12-31'})
   req={'kind':'devengo','date':'2026-12-31','preview_hash':p['preview_hash'],'confirm':True,'request_key':'accrual-post-'+str(sale)}
   with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.post(path+'/post',json=req),range(2)))
   self.assertEqual([r.status_code for r in rs],[200,200]);self.assertEqual(rs[0].json()['entry_id'],rs[1].json()['entry_id'])
   self.post_next(path,'accrual-reversal-'+str(sale));self.assertTrue(q(a,'GET',path)['complete'])
   q(b,'GET',path,status=403);q(b,'GET',path.replace(pa,self.pb),status=404)
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['contabilidad']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(v,'GET',ep)
  q(v,'POST',ep,d,403)
  self.assertTrue(inspect(base.erp.DB)['ok'])
