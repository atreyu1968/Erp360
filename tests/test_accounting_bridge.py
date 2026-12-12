import sqlite3
from datetime import date
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
import test_v03 as base
import app as erp
from accounting_bridge import build

class AccountingBridge(base.V03):
 def draft(self):
  q=self.req;a=self.a;pa=self.pa
  sid=q(a,'POST',pa+'/billing/series',{'code':'F','label':'General','year':date.today().year,'kind':'ordinaria'})['id']
  cid=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  pid=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'100','tax':'7'})['id']
  src=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':cid,'lines':[{'product_id':pid,'quantity':'1'}]})['id']
  i=q(a,'POST',pa+'/billing/preparations',{'source_id':src,'series_id':sid})['id']
  return i,pa+'/billing/preparations/'+str(i)
 def payload(self,rev=0,accounts=None,key='initial'):
  return {'request_key':'accounting-'+key+'-0001','revision':rev,'accounts':['700'] if accounts is None else accounts}
 def test_bridge_history_and_reversal(self):
  q=self.req;a,b=self.a,self.b;i,path=self.draft();ep=path+'/accounting'
  d=q(a,'POST',ep,self.payload());p=d['proposal']
  self.assertEqual(p['debit_total'],10700);self.assertEqual(p['credit_total'],10700);self.assertFalse(p['posted'])
  self.assertEqual([(l['account'],l['debit'],l['credit']) for l in p['lines']],[('430',10700,0),('700',0,10000),('477100',0,700)])
  self.assertTrue(q(a,'POST',ep,self.payload())['replayed'])
  q(a,'POST',ep,self.payload(accounts=['705']),409)
  q(b,'GET',ep,status=403);q(b,'GET',ep.replace(self.pa,self.pb),status=404)
  q(b,'POST',ep,self.payload(),403)
  q(a,'PUT',path,{'revision':0,'reason':'Cambio','withholding_rate':'15','lines':[{'description':'Servicio','quantity':'1','price':'100','tax':'7','withholding':True}]})
  q(a,'POST',ep,self.payload(),409)
  second=q(a,'POST',ep,self.payload(1,['705'],'second'))['proposal']
  self.assertEqual(second['debit_total'],10700)
  self.assertEqual([(l['account'],l['debit'],l['credit']) for l in second['lines']],[('430',9200,0),('473',1500,0),('705',0,10000),('477100',0,700)])
  h=q(a,'GET',ep)['history'];self.assertEqual([x['current'] for x in h],[True,False])
  sid=q(a,'POST',self.pa+'/billing/series',{'code':'R','label':'Reversión','year':date.today().year,'kind':'rectificativa'})['id']
  j=q(a,'POST',path+'/reverse',{'revision':1,'series_id':sid,'reason':'Prueba'})['id']
  rev=q(a,'POST',self.pa+'/billing/preparations/'+str(j)+'/accounting',self.payload(0,[],'reverse'))['proposal']
  self.assertEqual(rev['lines'],[{**l,'debit':l['credit'],'credit':l['debit']} for l in second['lines']])
  self.assertFalse(rev['fiscal_issuance'])
  with erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM accounting_proposals')
 def test_concurrent_proposals_and_permissions(self):
  q=self.req;a=self.a;_,path=self.draft();ep=path+'/accounting'
  q(a,'POST',ep,self.payload(accounts=[]),422)
  q(a,'POST',ep,self.payload(accounts=['999']),422)
  q(a,'POST',self.pa+'/users',{'email':'reader@example.org','password':base.PW,'role':'consulta'})
  q(self.v,'POST','/api/login',{'email':'reader@example.org','password':base.PW})
  q(self.v,'GET',ep,status=403)
  clients=[TestClient(erp.app,headers=base.H) for _ in range(2)]
  for client in clients:q(client,'POST','/api/login',{'email':'a@example.org','password':base.PW})
  def submit(n):return clients[n].post(ep,json=self.payload(accounts=[['700','705'][n]],key='race-'+str(n))).status_code
  with ThreadPoolExecutor(max_workers=2) as pool:codes=list(pool.map(submit,range(2)))
  self.assertEqual(sorted(codes),[200,409]);self.assertEqual(len(q(a,'GET',ep)['history']),1)
 def test_iva_recargo_mixed(self):
  s={'issuer':{'region':'IVA'},'lines':[{'base':10000,'tax_amount':2100,'surcharge_amount':520},{'base':5000,'tax_amount':1050}],
     'totals':{'base':15000,'tax':3150,'surcharge':520,'total':18670,'payable':18670}}
  lines=build(s,['700','705'])
  self.assertEqual([(l['account'],l['debit'],l['credit']) for l in lines],[('430',18670,0),('700',0,10000),('705',0,5000),('477000',0,3150),('477200',0,520)])
  s['totals']['payable']=1
  with self.assertRaises(ValueError):build(s,['700','705'])
