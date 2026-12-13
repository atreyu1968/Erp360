"""Atomic quotation creation, shared totals, catalogue revalidation and retries."""
import sqlite3
import test_v03 as base

class Quotes(base.V03):
 def test_generate_quotation(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente presupuesto CRM'))['id']
  pr=q(a,'POST',pa+'/products',dict(sku='Q-1',name='Artículo presupuesto',price='12.34',tax='7'))['id']
  foreign=q(b,'POST',pb+'/products',dict(sku='Q-1',name='Ajeno',price='2',tax='21'))['id']
  center=q(a,'POST',pa+'/centers',dict(code='Q',name='Centro presupuestos'))['id']
  i=q(a,'POST',pa+'/crm/opportunities',dict(title='Presupuesto desde CRM',amount_cents=5000,probability_bp=5000,expected_close='2099-12-31',stage='deteccion',reason='Alta',prospect_id=None,contact_id=cid))['id']
  root=pa+'/crm/opportunities/'+str(i)+'/sales'
  url=root+'/quotation'
  self.assertEqual(q(a,'GET',url+'/options')['customer']['id'],cid)
  d=dict(opportunity_revision=1,center_id=center,lines=[dict(product_id=pr,quantity='2.5')])
  q(a,'POST',url+'/preview',{**d,'lines':[dict(product_id=foreign,quantity='1')]},status=404)
  q(a,'POST',url+'/preview',{**d,'lines':[dict(product_id=pr,quantity='0')]},status=422)
  p=q(a,'POST',url+'/preview',d)
  self.assertEqual(p['totals'],dict(base=3085,tax_amount=216,total=3301))
  self.assertEqual(q(a,'GET',root)['count'],0)
  x={**d,'fingerprint':p['fingerprint'],'request_key':'quotation_key_00001','reason':'Generación'}
  q(a,'PUT',pa+'/products/'+str(pr),dict(sku='Q-1',name='Artículo presupuesto',price='15',tax='7'))
  q(a,'POST',url,x,status=409)
  self.assertEqual(q(a,'GET',root)['count'],0)
  self.assertEqual(q(a,'GET',pa+'/documents'),[])
  p=q(a,'POST',url+'/preview',d);x['fingerprint']=p['fingerprint']
  from concurrent.futures import ThreadPoolExecutor
  from threading import Barrier
  from fastapi.testclient import TestClient
  second=TestClient(base.erp.app,headers=base.H)
  q(second,'POST','/api/login',dict(email='a@example.org',password=base.PW))
  gate=Barrier(2)
  def send(client):
   gate.wait(timeout=20)
   return client.post(url,json=x)
  with ThreadPoolExecutor(max_workers=2) as pool:
   responses=[pool.submit(send,client) for client in (a,second)]
   responses=[f.result(timeout=30) for f in responses]
  self.assertTrue(all(r.status_code==200 for r in responses),[r.text for r in responses])
  results=[r.json() for r in responses]
  self.assertEqual(sorted(r['repeated'] for r in results),[False,True])
  self.assertEqual(results[0]['id'],results[1]['id'])
  result=next(r for r in results if not r['repeated']);j=result['id']
  self.assertEqual(result['totals'],dict(base=3750,tax_amount=263,total=4013))
  self.assertEqual(q(a,'POST',url,x),dict(id=j,repeated=True))
  q(a,'POST',url,{**x,'reason':'Otra operación'},status=409)
  docs=q(a,'GET',pa+'/documents')
  self.assertEqual(len(docs),1)
  self.assertEqual(docs[0]['center_id'],center)
  self.assertEqual(docs[0]['total'],4013)
  self.assertEqual(q(a,'GET',root)['items'][0]['quotation_id'],j)
  q(b,'GET',url+'/options',status=403)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_quote_requests WHERE quotation_id=?',(j,))

  from integrity_report import inspect
  report=inspect(base.erp.DB)
  self.assertTrue(report['ok'],report)
