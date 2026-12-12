import sqlite3
import test_v03 as base
from integrity_report import inspect
from treasury import iban_of

class Treasury(base.V03):
 def fixtures(self):
  q=self.req;a=self.a;pa=self.pa
  chart={}
  for code in ('100','570','572','57000001','57200001','57200002'):
   chart[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  z=q(a,'POST',pa+'/centers',{'code':'01','name':'Central'})['id']
  y=q(a,'POST',pa+'/accounting/years',{'label':'2026','start_date':'2026-01-01','end_date':'2026-12-31'})['id']
  return chart,z,y
 def test_master_data_and_balances(self):
  q=self.req;a=self.a;pa=self.pa;chart,z,y=self.fixtures();ep=pa+'/treasury'
  # Synthetic test identifier only; no real bank connection.
  bban='00000000000000000001';iban='ES'+str(98-int(bban+'142800')%97).zfill(2)+bban
  data={'code':'BANCO-01','kind':'banco','name':'Banco de pruebas','account_id':chart['57200001'],'center_id':z,'iban':iban,'bic':'TESTESMM','bank_name':'Entidad ficticia'}
  q(a,'POST',ep+'/accounts',{**data,'iban':'ES0000000000000000000001'},422)
  q(a,'POST',ep+'/accounts',{**data,'account_id':chart['572']},422)
  i=q(a,'POST',ep+'/accounts',data)['id']
  q(a,'POST',ep+'/accounts',{**data,'code':'DUP'},409)
  q(a,'POST',ep+'/accounts',{**data,'code':'DUP','account_id':chart['57200002']},409)
  c=q(a,'POST',ep+'/accounts',{'code':'CAJA-01','kind':'caja','name':'Caja','account_id':chart['57000001']})['id']
  self.assertEqual(len(q(a,'GET',ep+'/options')['accounts']),1)
  m={'code':'TRANS','name':'Transferencia','kind':'transferencia','treasury_id':i}
  q(a,'POST',ep+'/methods',{**m,'treasury_id':c},422)
  mid=q(a,'POST',ep+'/methods',m)['id']
  q(a,'POST',ep+'/methods',{'code':'EF','name':'Efectivo','kind':'efectivo','treasury_id':c})
  q(a,'POST',ep+'/methods',{'code':'TJ','name':'Tarjeta','kind':'tarjeta'})
  upd={'name':'Banco actualizado','center_id':z,'bank_name':'Entidad','bic':'TESTESMM','active':False,'revision':0}
  q(a,'PUT',ep+'/accounts/'+str(i),upd,409)
  q(a,'PUT',ep+'/methods/'+str(mid),{'name':'Transferencia','treasury_id':i,'active':False,'revision':0})
  q(a,'PUT',ep+'/accounts/'+str(i),upd)
  q(a,'PUT',ep+'/accounts/'+str(i),upd,409)
  q(a,'PUT',ep+'/accounts/'+str(i),{**upd,'revision':1,'active':True,'iban':'ES00'},422)
  def entry(n,dr,cr,amount,posted=True,day='2026-01-01'):
   path=pa+'/accounting/journal'
   j=q(a,'POST',path,{'request_key':'treasury-create-%04d'%n,'date':day,'description':'Prueba','lines':[{'account_id':chart[dr],'debit':amount,'credit':0},{'account_id':chart[cr],'debit':0,'credit':amount}]})['id']
   if posted:q(a,'POST',path+'/'+str(j)+'/post',{'request_key':'treasury-post-key-%04d'%n,'revision':0})
  entry(1,'57200001','100',100000)
  entry(2,'57000001','57200001',20000)
  entry(3,'57200002','100',5000)
  entry(4,'57000001','100',1000,False)
  d=q(a,'GET',ep+'/balances?year_id='+str(y));self.assertEqual(d['total_mapped'],100000);self.assertEqual(d['total_unmapped'],5000);self.assertFalse(d['bank_connected'])
  self.assertEqual(next(x for x in d['accounts'] if x['id']==i)['balance'],80000)
  self.assertEqual(q(a,'GET',ep+'/balances?year_id='+str(y)+'&as_of=1')['total_mapped'],100000)
  self.assertTrue(inspect(base.erp.DB)['ok'])
 def test_tenant_permissions_and_guards(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa=self.pa;chart,z,y=self.fixtures();ep=pa+'/treasury'
  data={'code':'CAJA','kind':'caja','name':'Caja','account_id':chart['57000001'],'center_id':z}
  i=q(a,'POST',ep+'/accounts',data)['id']
  q(b,'GET',ep+'/accounts',status=403);q(b,'PUT',self.pb+'/treasury/accounts/'+str(i),{'revision':0},404)
  q(b,'POST',self.pb+'/treasury/accounts',data,404)
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW});q(v,'GET',ep+'/accounts',status=403)
  per={k:'none' for k in base.erp.MODULES};per['tesoreria']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(v,'GET',ep+'/accounts');q(v,'GET',ep+'/balances?year_id='+str(y))
  q(v,'POST',ep+'/accounts',data,403);q(v,'GET',pa+'/accounting/accounts',status=403)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM treasury_accounts WHERE id=?',(i,))
