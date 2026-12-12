from concurrent.futures import ThreadPoolExecutor
from accounting_assets import schedule
from integrity_report import inspect
import test_v03 as base

class FixedAssets(base.V03):
 def fixtures(self):
  q=self.req;a=self.a;pa=self.pa
  y=q(a,'POST',pa+'/accounting/years',{'label':'2026','start_date':'2026-01-01','end_date':'2026-12-31'})['id']
  q(a,'POST',pa+'/accounting/accounts/seed',{})
  chart={x['code']:x['id'] for x in q(a,'GET',pa+'/accounting/accounts')['accounts']}
  d={'request_key':'asset-acquisition-0001','date':'2026-01-15','description':'Compra equipo','lines':[{'account_id':chart['217'],'debit':120000,'credit':0},{'account_id':chart['572'],'debit':0,'credit':120000}]}
  path=pa+'/accounting/journal';j=q(a,'POST',path,d)['id']
  q(a,'POST',path+'/'+str(j)+'/post',{'request_key':'asset-acquisition-post','revision':0})
  line=q(a,'GET',path+'/'+str(j))['lines'][0]['id']
  data={'request_key':'asset-register-0001','confirm':True,'acquisition_line_id':line,'code':'EQ-001','name':'Equipo','in_service':'2026-01-15','residual':10000,'life_months':12,'fiscal_months':24,'accumulated_account_id':chart['281'],'expense_account_id':chart['681'],'loss_account_id':chart['671']}
  return y,j,data
 def test_schedule(self):
  for start,months,amount in [('2024-02-29',12,10001),('2026-01-31',1,1),('2026-01-15',60,999999)]:
   plan=schedule(start,months,amount)
   self.assertEqual(sum(p['amount'] for p in plan),amount)
   self.assertEqual(plan[-1]['accumulated'],amount)
   self.assertEqual(sorted(set(p['date'] for p in plan)),[p['date'] for p in plan])
 def test_lifecycle_and_integrity(self):
  q=self.req;a=self.a;pa=self.pa;ep=pa+'/accounting/assets'
  y,j,d=self.fixtures();i=q(a,'POST',ep,d)['id'];path=ep+'/'+str(i)
  self.assertTrue(q(a,'POST',ep,d)['replayed'])
  q(a,'POST',ep,{**d,'request_key':'asset-duplicate-0001','code':'EQ-002'},409)
  self.assertEqual(q(a,'GET',pa+'/accounting/journal?year_id='+str(y))['total'],1)
  x=q(a,'GET',path);self.assertEqual(x['net_value'],120000);self.assertEqual(sum(v['amount'] for v in x['schedule']),110000)
  self.assertEqual(x['acquisition_entry_id'],j);self.assertIsNotNone(x['fiscal_estimate'])
  q(a,'POST',pa+'/accounting/journal/'+str(j)+'/reverse',{'date':'2026-01-31','reason':'No','request_key':'asset-reverse-blocked'},409)
  q(a,'POST',path+'/preview',{'kind':'amortizacion','date':'2026-02-28'},409)
  day=x['next']['date'];data={'kind':'amortizacion','date':day}
  p=q(a,'POST',path+'/preview',data);amount=p['proposal']['amount']
  req={**data,'confirm':True,'preview_hash':p['preview_hash'],'request_key':'asset-depreciation-0001'}
  q(a,'POST',path+'/post',{**req,'preview_hash':'bad'},409)
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda _:a.post(path+'/post',json=req),range(2)))
  self.assertEqual([r.status_code for r in results],[200,200])
  self.assertEqual(results[0].json()['entry_id'],results[1].json()['entry_id'])
  x=q(a,'GET',path);self.assertEqual(x['accumulated'],amount);self.assertEqual(x['net_value'],120000-amount)
  q(a,'POST',path+'/post',{**req,'request_key':'asset-depreciation-0002'},409)
  q(a,'POST',path+'/preview',{'kind':'baja','date':'2026-02-28','reason':'Baja prematura'},409)
  b={'kind':'baja','date':day,'reason':'Siniestro sin indemnización'}
  p=q(a,'POST',path+'/preview',b)
  q(a,'POST',path+'/post',{**b,'confirm':True,'preview_hash':p['preview_hash'],'request_key':'asset-retirement-0001'})
  x=q(a,'GET',path);self.assertTrue(x['retired']);self.assertEqual(x['net_value'],0);self.assertIsNone(x['next'])
  self.assertTrue(inspect(base.erp.DB)['ok'])
 def test_tenant_and_permissions(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa=self.pa;ep=pa+'/accounting/assets'
  y,j,d=self.fixtures()
  q(a,'POST',ep,{**d,'residual':120000},422)
  i=q(a,'POST',ep,d)['id'];path=ep+'/'+str(i)
  q(b,'GET',path,status=403);q(b,'GET',path.replace(pa,self.pb),status=404)
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['contabilidad']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(v,'GET',path)
  q(v,'POST',path+'/preview',{'kind':'amortizacion','date':'2026-01-31'},403)
