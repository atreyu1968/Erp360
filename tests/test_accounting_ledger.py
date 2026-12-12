from urllib.parse import urlencode
import test_v03 as base

class Ledger(base.V03):
 def fixtures(self):
  q=self.req;a=self.a
  y=q(a,'POST',self.pa+'/accounting/years',{'label':'2026','start_date':'2026-01-01','end_date':'2026-12-31'})['id']
  def account(code):return q(a,'POST',self.pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  bank=account('572');sub=account('57200001');cap=account('100')
  center=q(a,'POST',self.pa+'/centers',{'code':'01','name':'Central'})['id']
  return y,bank,sub,cap,center
 def entry(self,n,day,account,other,amount,center=None,posted=True):
  q=self.req;ep=self.pa+'/accounting/journal'
  i=q(self.a,'POST',ep,{'request_key':'ledger-create-%04d'%n,'date':day,'description':'Operación '+str(n),'center_id':center,
   'lines':[{'account_id':account,'debit':amount,'credit':0},{'account_id':other,'debit':0,'credit':amount}]})['id']
  if posted:q(self.a,'POST',ep+'/'+str(i)+'/post',{'request_key':'ledger-post-%04d'%n,'revision':0})
  return i
 def test_extract_and_snapshot(self):
  q=self.req;a=self.a;y,bank,sub,cap,center=self.fixtures()
  self.entry(1,'2026-01-10',sub,cap,100000,center)
  i=self.entry(2,'2026-03-10',sub,cap,25000,center)
  self.entry(3,'2026-03-01',bank,cap,5000)
  self.entry(4,'2026-03-11',cap,sub,10000,center)
  self.entry(5,'2026-03-12',sub,cap,999999,center,False)
  ep=self.pa+'/accounting/ledger'
  params={'year_id':y,'start':'2026-03-01','end':'2026-03-31','include_children':'true','limit':1}
  def get(**kw):return q(a,'GET',ep+'/'+str(bank)+'?'+urlencode({**params,**kw}))
  d=get();t=d['totals'];self.assertEqual(d['as_of'],4)
  self.assertEqual((t['opening_balance'],t['debit'],t['credit'],t['closing_balance'],t['movement_count']),(100000,30000,10000,120000,3))
  self.assertEqual((d['movements'][0]['number'],d['movements'][0]['balance']),(3,105000))
  self.assertEqual(get(offset=1)['movements'][0]['entry_id'],i)
  self.assertEqual(get(offset=2)['movements'][0]['balance'],120000)
  self.assertEqual(sum(x['closing_balance'] for x in d['centers']),120000)
  self.assertEqual(get(center_id=0)['totals']['closing_balance'],5000)
  self.assertEqual(get(center_id=center)['totals']['closing_balance'],115000)
  self.assertEqual(get(include_children='false')['totals']['closing_balance'],5000)
  self.entry(6,'2026-03-01',sub,cap,3000,center)
  self.assertEqual(get(as_of=4,offset=1)['movements'][0]['entry_id'],i)
  self.assertEqual(get(as_of=4)['latest_number'],5)
  self.assertEqual(get()['totals']['closing_balance'],123000)
  s=q(a,'GET',ep+'?year_id='+str(y)+'&start=2026-03-01&end=2026-03-31')
  self.assertEqual(s['totals']['debit'],s['totals']['credit'])
  self.assertEqual(s['totals']['closing_balance'],0)
  q(a,'POST',self.pa+'/accounting/journal/'+str(i)+'/reverse',{'request_key':'ledger-reverse-0001','date':'2026-03-20','reason':'Corrección'})
  self.assertEqual(get()['totals']['closing_balance'],98000)
  q(a,'PUT',self.pa+'/accounting/accounts/'+str(sub),{'name':'Histórica','active':False,'revision':0})
  self.assertTrue(any(x['id']==sub and not x['active'] for x in q(a,'GET',ep+'/options')['accounts']))
  self.assertEqual(get()['totals']['closing_balance'],98000)
 def test_scope_and_permissions(self):
  q=self.req;a,b,v=self.a,self.b,self.v;y,bank,sub,cap,center=self.fixtures()
  ep=self.pa+'/accounting/ledger';path=ep+'/'+str(bank)+'?year_id='+str(y)
  self.assertEqual(q(a,'GET',path)['totals']['closing_balance'],0)
  q(a,'GET',path+'&start=2025-12-31',status=422)
  q(a,'GET',path+'&end=2027-01-01',status=422)
  q(a,'GET',path+'&as_of=1',status=422)
  q(a,'GET',path+'&limit=201',status=422)
  q(a,'GET',ep+'/'+str(sub)+'?year_id='+str(y)+'&include_children=true',status=422)
  q(b,'GET',path,status=403)
  q(b,'GET',path.replace(self.pa,self.pb),status=404)
  z=q(b,'POST',self.pb+'/centers',{'code':'01','name':'Otro'})['id']
  q(a,'GET',path+'&center_id='+str(z),status=404)
  uid=q(a,'POST',self.pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW});q(v,'GET',path,status=403)
  per={k:'none' for k in base.erp.MODULES};per['contabilidad']='read'
  q(a,'PUT',self.pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(v,'GET',path)
