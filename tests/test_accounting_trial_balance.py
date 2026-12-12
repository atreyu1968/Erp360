import test_v03 as base
from urllib.parse import urlencode

class TrialBalance(base.V03):
 def test_balance_comparison_and_scope(self):
  q=self.req;a=self.a;pa=self.pa
  years=[]
  for n in (2026,2027):
   years.append(q(a,'POST',pa+'/accounting/years',{'label':str(n),'start_date':str(n)+'-01-01','end_date':str(n)+'-12-31'})['id'])
  chart={}
  for code in ('572','57200001','57200002','100'):
   chart[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  z=q(a,'POST',pa+'/centers',{'code':'01','name':'Central'})['id']
  def entry(n,day,dr,cr,amount,center=None,posted=True):
   ep=pa+'/accounting/journal'
   i=q(a,'POST',ep,{'request_key':'trial-create-%04d'%n,'date':day,'description':'Prueba','center_id':center,'lines':[{'account_id':chart[dr],'debit':amount,'credit':0},{'account_id':chart[cr],'debit':0,'credit':amount}]})['id']
   if posted:q(a,'POST',ep+'/'+str(i)+'/post',{'request_key':'trial-post-key-%04d'%n,'revision':0})
  entry(1,'2026-01-01','57200001','100',10000,z)
  entry(2,'2026-02-01','57200001','57200002',3000,z)
  entry(3,'2026-02-02','100','57200001',2000)
  entry(4,'2026-02-03','572','100',5000,None,False)
  entry(5,'2027-01-01','572','100',20000)
  ep=pa+'/accounting/trial-balance';params={'year_id':years[0],'start':'2026-02-01','end':'2026-02-28'}
  def get(**kw):return q(a,'GET',ep+'?'+urlencode({**params,**kw}))
  x=get();self.assertTrue(x['balanced']);self.assertEqual(x['totals']['debit'],5000);self.assertEqual(x['totals']['opening_debtor'],10000)
  self.assertEqual(x['totals']['closing_debtor'],11000);self.assertEqual(x['totals']['closing_creditor'],11000)
  for level in ('main','group'):
   y=get(level=level);self.assertEqual(y['totals'],x['totals']);self.assertTrue(y['balanced'])
  self.assertEqual(get(center_id=z)['totals']['debit'],3000)
  self.assertEqual(get(center_id=0)['totals']['debit'],2000)
  self.assertEqual(len(get(include_zero=True)['rows']),4)
  c=get(compare_year_id=years[1]);self.assertEqual(c['comparison']['totals']['debit'],20000)
  self.assertEqual(get(as_of=2)['totals']['debit'],3000)
  path=ep+'?'+urlencode(params)
  q(self.b,'GET',path,status=403);q(self.b,'GET',path.replace(pa,self.pb),status=404)
  q(a,'GET',path+'&level=bad',status=422);q(a,'GET',path+'&compare_start=2027-01-01',status=422)
  r=a.get(path.replace('/trial-balance?','/trial-balance/export?'));self.assertEqual(r.status_code,200);self.assertIn('TOTAL',r.text)
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'v@example.org','password':base.PW});q(self.v,'GET',path,status=403)
  per={k:'none' for k in base.erp.MODULES};per['contabilidad']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(self.v,'GET',path)
