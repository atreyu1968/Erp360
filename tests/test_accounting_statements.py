import test_v03 as base
from urllib.parse import urlencode

class Statements(base.V03):
 def test_financial_statements_and_scope(self):
  q=self.req;a=self.a;pa=self.pa
  years=[]
  for n in (2026,2027):
   years.append(q(a,'POST',pa+'/accounting/years',{'label':str(n),'start_date':str(n)+'-01-01','end_date':str(n)+'-12-31'})['id'])
  chart={}
  for code in ('100','572','217','281','430','400','700','600','681','662','630','555','129'):
   chart[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  def entry(n,day,dr,cr,amount,posted=True):
   ep=pa+'/accounting/journal'
   i=q(a,'POST',ep,{'request_key':'statement-create-%04d'%n,'date':day,'description':'Prueba','lines':[{'account_id':chart[dr],'debit':amount,'credit':0},{'account_id':chart[cr],'debit':0,'credit':amount}]})['id']
   if posted:q(a,'POST',ep+'/'+str(i)+'/post',{'request_key':'statement-post-key-%04d'%n,'revision':0})
  entry(1,'2026-01-01','572','100',100000)
  entry(2,'2026-01-02','217','572',40000)
  entry(3,'2026-02-01','430','700',50000)
  entry(4,'2026-02-02','600','400',20000)
  entry(5,'2026-02-28','681','281',5000)
  entry(6,'2026-03-01','662','572',1000)
  entry(7,'2026-03-02','630','572',4000)
  entry(8,'2026-03-03','430','700',10000,False)
  entry(9,'2027-01-01','572','100',200000)
  ep=pa+'/accounting/statements';params={'year_id':years[0]}
  def get(**kw):return q(a,'GET',ep+'?'+urlencode({**params,**kw}))
  x=get();b=x['balance'];p=x['profit_loss']
  self.assertTrue(x['complete_mapping']);self.assertFalse(x['statutory_ready'])
  self.assertEqual((b['noncurrent_assets'],b['current_assets'],b['assets']),(35000,105000,140000))
  self.assertEqual((b['equity'],b['current_liabilities'],b['difference']),(120000,20000,0))
  self.assertEqual((p['operating_result'],p['financial_result'],p['before_tax'],p['result']),(25000,-1000,24000,20000))
  self.assertEqual(x['ratios']['working_capital'],85000)
  self.assertEqual(x['ratios']['liquidity'],5.25)
  self.assertEqual(get(end='2026-02-28')['profit_loss']['result'],25000)
  self.assertEqual(get(as_of=2)['balance']['assets'],100000)
  self.assertEqual(get(compare_year_id=years[1])['comparison']['balance']['assets'],200000)
  entry(10,'2026-03-04','572','555',1000)
  x=get();self.assertFalse(x['complete_mapping']);self.assertIsNone(x['ratios']);self.assertEqual(x['unclassified'][0]['code'],'555')
  entry(11,'2026-03-05','572','129',2000)
  x=get();self.assertTrue(any(v['code']=='129' for v in x['review_warnings']))
  path=ep+'?'+urlencode(params)
  q(self.b,'GET',path,status=403);q(self.b,'GET',path.replace(pa,self.pb),status=404)
  q(a,'GET',path+'&end=2027-01-01',status=422);q(a,'GET',path+'&compare_end=2027-01-01',status=422)
  r=a.get(path.replace('/statements?','/statements/export?'));self.assertEqual(r.status_code,200);self.assertIn('SIN CLASIFICAR',r.text)
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'v@example.org','password':base.PW});q(self.v,'GET',path,status=403)
  per={k:'none' for k in base.erp.MODULES};per['contabilidad']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(self.v,'GET',path)
 def test_aggregation_mapping(self):
  from accounting_statements import build
  def row(code,net):
   return {'code':code,'name':code,'account_id':1,'closing_debtor':max(net,0),'closing_creditor':max(-net,0)}
  d={'rows':[row('572',-100),row('217',200),row('100',-100)],'balanced':True,'year_id':1,'start':'2026-01-01','end':'2026-12-31','as_of':1,'latest_number':1}
  x=build(d);self.assertEqual(x['balance']['current_liabilities'],100);self.assertEqual(x['balance']['difference'],0);self.assertFalse(x['complete_mapping'])
