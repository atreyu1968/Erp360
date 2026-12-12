from concurrent.futures import ThreadPoolExecutor
import test_v03 as base
import test_treasury_statements as bank
from integrity_report import inspect

class Reconciliation(base.V03):
 def fixtures(self):return bank.BankStatements.fixtures(self)
 def test_group_matching_and_cancel(self):
  q=self.req;a=self.a;pa=self.pa;tid,iban,y=self.fixtures()
  d=bank.BankStatements.payload(self,tid,iban);ep=pa+'/treasury/statements'
  v=q(a,'POST',ep+'/preview',d);sid=q(a,'POST',ep,{**d,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'reconciliation-statement-0001'})['id']
  account=next(x['account_id'] for x in q(a,'GET',pa+'/treasury/accounts') if x['id']==tid)
  capital=next(x['id'] for x in q(a,'GET',pa+'/accounting/accounts')['accounts'] if x['code']=='100')
  def journal(n,day,amount):
   path=pa+'/accounting/journal';j=q(a,'POST',path,{'request_key':'reconcile-create-%04d'%n,'date':day,'description':'Prueba','lines':[{'account_id':account,'debit':max(amount,0),'credit':max(-amount,0)},{'account_id':capital,'debit':max(-amount,0),'credit':max(amount,0)}]})['id']
   q(a,'POST',path+'/'+str(j)+'/post',{'request_key':'reconcile-post-%04d'%n,'revision':0})
   return q(a,'GET',path+'/'+str(j))['lines'][0]['id']
  l1=journal(1,'2026-08-01',10000);l2=journal(2,'2026-08-03',-5000)
  path=ep+'/'+str(sid)+'/reconciliation';x=q(a,'GET',path);b=[m['id'] for m in x['bank']]
  self.assertEqual(x['suggestions'],[{'movement_id':b[0],'line_id':l1}]);self.assertEqual(x['summary']['movement_difference'],0)
  d={'movement_ids':[b[0]],'line_ids':[l1],'reason':'Abono identificado'}
  q(a,'POST',path+'/preview',{**d,'line_ids':[l2]},422)
  v=q(a,'POST',path+'/preview',d);req={**d,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'reconciliation-match-0001'}
  q(a,'POST',path,{**req,'preview_hash':'bad'},409)
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.post(path,json=req),range(2)))
  self.assertEqual([r.status_code for r in rs],[200,200]);rid=rs[0].json()['id'];self.assertEqual(rid,rs[1].json()['id'])
  q(a,'POST',path+'/preview',d,409)
  g={'movement_ids':b[1:],'line_ids':[l2],'reason':'Cargo agrupado'}
  v=q(a,'POST',path+'/preview',g);q(a,'POST',path,{**g,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'reconciliation-match-0002'})
  x=q(a,'GET',path);self.assertEqual(x['summary']['bank_unmatched_count'],0);self.assertEqual(x['summary']['ledger_unmatched_count'],0)
  for fmt in ('xlsx','pdf'):
   r=a.get(path+'/export?format='+fmt);self.assertEqual(r.status_code,200);self.assertTrue(r.content.startswith(b'PK' if fmt=='xlsx' else b'%PDF'))
  h=next(z['hash'] for z in x['history'] if z['id']==rid)
  cancel=pa+'/treasury/reconciliations/'+str(rid)+'/cancel';req={'reason':'Revisar evidencia','confirm':True,'data_hash':h,'request_key':'reconciliation-cancel-0001'}
  q(a,'POST',cancel,req);self.assertTrue(q(a,'POST',cancel,req)['replayed'])
  x=q(a,'GET',path);self.assertEqual(x['summary']['bank_unmatched_count'],1);self.assertEqual(len(x['suggestions']),1)
  self.assertEqual(q(a,'GET',pa+'/treasury/balances?year_id='+str(y))['total_mapped'],5000)
  self.assertTrue(inspect(base.erp.DB)['ok'])
  q(self.b,'GET',path,status=403);q(self.b,'GET',path.replace(pa,self.pb),status=404)
