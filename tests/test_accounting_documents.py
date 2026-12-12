from concurrent.futures import ThreadPoolExecutor
from datetime import date
import test_v03 as base
from integrity_report import inspect

class ExternalDocuments(base.V03):
 def fixtures(self):
  q=self.req;a=self.a;pa=self.pa;co=int(pa.rsplit('/',1)[1])
  with base.erp.db() as c:c.execute("UPDATE companies SET tax_id='B12345678' WHERE id=?",(co,))
  today=date.today().isoformat()
  y=q(a,'POST',pa+'/accounting/years',{'label':'Ejercicio','start_date':today[:4]+'-01-01','end_date':today[:4]+'-12-31'})['id']
  q(a,'POST',pa+'/accounting/accounts/seed',{})
  chart={x['code']:x['id'] for x in q(a,'GET',pa+'/accounting/accounts')['accounts']}
  customer=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente','tax_id':'B11111111'})['id']
  supplier=q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Proveedor','tax_id':'B22222222'})['id']
  for t in (customer,supplier):q(a,'POST',pa+'/accounting/contact-account/'+str(t)+'/generate',{})
  product=q(a,'POST',pa+'/products',{'sku':'EXT','name':'Mercancía','price':'100','tax':'7'})['id']
  q(a,'PUT',pa+'/accounting/product-accounts/'+str(product),{'sale_account_id':chart['700'],'purchase_account_id':chart['600']})
  return y,chart,customer,supplier,product,today
 def payload(self,chart,contact,product,today,sale=True):
  return {'source':'externa_manual','external_confirmed':True,'direction':'venta' if sale else 'compra','contact_id':contact,
   'series':'EXT','number':'001','issued':today,'date':today,'tax':'IGIC','tax_account_id':chart['477100' if sale else '472100'],
   'withholding':1500,'withholding_account_id':chart['473' if sale else '475100'],'total':9200,
   'lines':[{'product_id':product,'description':'Mercancía','gross':12000,'discount':2000,'base':10000,'tax_amount':700}]}
 def register(self,d,key):
  q=self.req;a=self.a;ep=self.pa+'/accounting/external-documents'
  v=q(a,'POST',ep+'/preview',d)
  return q(a,'POST',ep,{**d,'preview_hash':v['preview_hash'],'request_key':key})['id'],v['preview_hash']
 def test_sale_purchase_posting_and_integrity(self):
  q=self.req;a=self.a;ep=self.pa+'/accounting/external-documents'
  y,chart,c,s,p,today=self.fixtures()
  for sale,contact,key in [(True,c,'sale'),(False,s,'purchase')]:
   d=self.payload(chart,contact,p,today,sale)
   i,h=self.register(d,'external-create-'+key)
   x=q(a,'GET',ep+'/'+str(i));self.assertIsNone(x['posting'])
   self.assertEqual(sum(l['debit'] for l in x['document']['journal']['lines']),10700)
   self.assertEqual(sum(l['credit'] for l in x['document']['journal']['lines']),10700)
   self.assertEqual(q(a,'GET',self.pa+'/accounting/journal?year_id='+str(y))['total'],0 if sale else 1)
   q(a,'POST',ep,{**d,'preview_hash':h,'request_key':'external-duplicate-'+key},409)
   path=ep+'/'+str(i)+'/post';pd={'confirm':True,'data_hash':h,'request_key':'external-post-'+key}
   q(a,'POST',path,{**pd,'confirm':False},422)
   j=q(a,'POST',path,pd)['entry_id'];self.assertTrue(q(a,'POST',path,pd)['replayed'])
   q(a,'POST',path,{**pd,'request_key':'external-duplicate-post-'+key},409)
   jx=q(a,'GET',self.pa+'/accounting/journal/'+str(j));self.assertEqual(jx['external_document_id'],i)
   self.assertEqual(jx['debit_total'],10700)
   q(self.b,'GET',ep+'/'+str(i),status=403)
  self.assertTrue(inspect(base.erp.DB)['ok'])
 def test_source_revision_and_rejections(self):
  q=self.req;a=self.a;pa=self.pa;ep=pa+'/accounting/external-documents'
  y,chart,c,s,p,today=self.fixtures();d=self.payload(chart,c,p,today)
  d.update(withholding=0,total=10700)
  d['lines'][0].update(gross=10000,discount=0)
  sid=q(a,'POST',pa+'/billing/series',{'code':'F','label':'General','year':int(today[:4]),'kind':'ordinaria'})['id']
  src=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':c,'date':today,'lines':[{'product_id':p,'quantity':'1'}]})['id']
  prep=q(a,'POST',pa+'/billing/preparations',{'source_id':src,'series_id':sid})['id']
  d['preparation_id']=prep
  q(a,'POST',ep+'/preview',{**d,'external_confirmed':False},422)
  q(a,'POST',ep+'/preview',{**d,'source':'laboratorio'},422)
  q(a,'POST',ep+'/preview',{**d,'number':'LAB-1'},422)
  q(a,'POST',ep+'/preview',{**d,'total':10701},422)
  i,h=self.register(d,'external-source-0001')
  q(a,'PUT',pa+'/billing/preparations/'+str(prep),{'revision':0,'reason':'Cambio','lines':[{'description':'Mercancía','quantity':'1','price':'100','tax':'7'}]})
  q(a,'POST',ep+'/'+str(i)+'/post',{'confirm':True,'data_hash':h,'request_key':'external-post-source'},409)
  self.assertIsNone(q(a,'GET',ep+'/'+str(i))['posting'])
 def test_concurrent_post_and_permissions(self):
  q=self.req;a,v=self.a,self.v;pa=self.pa;ep=pa+'/accounting/external-documents'
  y,chart,c,s,p,today=self.fixtures();i,h=self.register(self.payload(chart,c,p,today),'external-concurrent-create')
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  q(v,'GET',ep,status=403)
  per={k:'none' for k in base.erp.MODULES};per['contabilidad']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(v,'GET',ep)
  path=ep+'/'+str(i)+'/post';d={'confirm':True,'data_hash':h,'request_key':'external-concurrent-post'}
  q(v,'POST',path,d,403)
  per['contabilidad']='write';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda x:x.post(path,json=d),(a,v)))
  self.assertEqual([x.status_code for x in results],[200,200])
  self.assertEqual(results[0].json()['entry_id'],results[1].json()['entry_id'])
  self.assertEqual(q(a,'GET',pa+'/accounting/journal?year_id='+str(y))['total'],1)
