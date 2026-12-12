import sqlite3
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
import test_v03 as base
from accounting_chart import TEMPLATE,LOCAL,GROUPS

class AccountingChart(base.V03):
 def test_seed_and_company_isolation(self):
  q=self.req;a,b=self.a,self.b;path=self.pa+'/accounting/accounts';other=self.pb+'/accounting/accounts'
  self.assertEqual(q(a,'GET',path)['accounts'],[])
  x=q(a,'POST',path,{'code':'430','name':'Clientes propios'})
  d=q(a,'POST',path+'/seed',{});self.assertEqual(d['added'],len(TEMPLATE)+len(LOCAL)-1)
  d=q(a,'GET',path);self.assertFalse(d['posting_enabled']);self.assertFalse(d['template_complete'])
  self.assertEqual(set(d['groups']),set('123456789'));self.assertEqual(len(d['accounts']),len(TEMPLATE)+len(LOCAL))
  self.assertEqual(next(v for v in d['accounts'] if v['code']=='430')['name'],'Clientes propios')
  self.assertEqual(q(a,'POST',path+'/seed',{})['added'],0)
  self.assertEqual(q(b,'GET',other)['accounts'],[])
  q(b,'GET',path,status=403)
  q(b,'PUT',other+'/'+str(x['id']),{'name':'Otro','revision':0,'active':True},404)
  q(b,'POST',other,{'code':'4300001','name':'Otro cliente'},404)
  q(b,'POST',other,{'code':'430','name':'Clientes B'})
  q(b,'POST',other,{'code':'4300001','name':'Cliente B'})
  self.assertEqual(len(q(b,'GET',other)['accounts']),2)
  self.assertEqual(len(q(a,'GET',path)['accounts']),len(TEMPLATE)+len(LOCAL))
 def test_subaccount_lifecycle(self):
  q=self.req;a=self.a;path=self.pa+'/accounting/accounts'
  for invalid in ('03','000','4a0','430.01','4300000000000',430):
   q(a,'POST',path,{'code':invalid,'name':'Incorrecta'},422)
  x=q(a,'POST',path,{'code':'430','name':'Clientes'})['id']
  y=q(a,'POST',path,{'code':'43000001','name':'Cliente A'})['id']
  q(a,'POST',path,{'code':'43000001','name':'Duplicada'},409)
  q(a,'PUT',path+'/'+str(x),{'name':'Clientes','active':False,'revision':0},409)
  q(a,'PUT',path+'/'+str(y),{'name':'Cliente A','active':False,'revision':0})
  q(a,'PUT',path+'/'+str(y),{'name':'Cliente antiguo','active':True,'revision':0},409)
  q(a,'PUT',path+'/'+str(x),{'name':'Clientes','active':False,'revision':0})
  q(a,'POST',path,{'code':'43000002','name':'Otro'},404)
  q(a,'PUT',path+'/'+str(y),{'name':'Cliente A','active':True,'revision':1},404)
  q(a,'PUT',path+'/'+str(x),{'name':'Clientes','active':True,'revision':1,'code':'431'},422)
  q(a,'PUT',path+'/'+str(x),{'name':'Clientes','active':True,'revision':1})
  q(a,'PUT',path+'/'+str(y),{'name':'Cliente nuevo','active':True,'revision':1})
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM accounting_accounts WHERE id=?',(y,))
   with self.assertRaises(sqlite3.IntegrityError):c.execute('UPDATE accounting_accounts SET code=? WHERE id=?',('43100001',y))
 def test_permissions_and_concurrency(self):
  q=self.req;a,v=self.a,self.v;path=self.pa+'/accounting/accounts'
  i=q(a,'POST',self.pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW});q(v,'GET',path,status=403)
  perms={k:'none' for k in base.erp.MODULES};perms['contabilidad']='read'
  q(a,'PUT',self.pa+'/users/'+str(i),{'role':'consulta','permissions':perms})
  q(v,'GET',path);q(v,'POST',path+'/seed',{},403)
  perms['contabilidad']='write';q(a,'PUT',self.pa+'/users/'+str(i),{'role':'consulta','permissions':perms})
  clients=[a,v]
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda c:c.post(path,json={'code':'430','name':'Clientes'}).status_code,clients))
  self.assertEqual(sorted(results),[200,409])
  x=q(a,'GET',path)['accounts'][0]
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda c:c.put(path+'/'+str(x['id']),json={'name':'Clientes actualizados','active':True,'revision':0}).status_code,clients))
  self.assertEqual(sorted(results),[200,409])
  self.assertEqual(q(a,'GET',path)['accounts'][0]['revision'],1)
