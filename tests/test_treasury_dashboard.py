import io
from openpyxl import load_workbook
import test_v03 as base
import test_treasury_receipts as receipts
import test_treasury_portfolio as portfolio

class Dashboard(base.V03):
 def fixtures(self):return portfolio.Portfolio.fixtures(self)
 def register(self,d,key):return portfolio.Portfolio.register(self,d,key)
 def make_document(self,*args,**kw):return portfolio.Portfolio.make_document(self,*args,**kw)
 def test_dashboard_metrics(self):
  q=self.req;a=self.a;pa=self.pa;y,cash,tid,mid,day,docs=receipts.Receipts.setup_receipts(self)
  url=pa+'/treasury/dashboard?year_id='+str(y)+'&cutoff='+day+'&minimum=20000'
  d=q(a,'GET',url)
  self.assertEqual(d['portfolio']['totals']['venta']['pending'],18400)
  self.assertEqual(d['portfolio']['totals']['venta']['due_soon'],18400)
  self.assertEqual(d['portfolio']['concentration']['venta']['top_one_pct'],100)
  self.assertIn('liquidity_gap',[x['code'] for x in d['alerts']])
  self.assertIn('venta_concentration',[x['code'] for x in d['alerts']])
  self.assertIsNone(d['settlement_metrics']['venta']['weighted_days'])
  self.assertIsNotNone(d['financial'])
  ep=pa+'/treasury/receipts'
  p={'date':day,'treasury_id':tid,'method_id':mid,'reference':'DASH-001','evidence':'Prueba','allocations':[{'document_id':docs[0][0],'maturity_revision':0,'ordinal':1,'amount':2000}]}
  v=q(a,'POST',ep+'/preview',p)
  i=q(a,'POST',ep,{**p,'confirm':True,'preview_hash':v['preview_hash'],'request_key':'dashboard-receipt-001'})['id']
  d=q(a,'GET',url)
  self.assertEqual(d['portfolio']['totals']['venta']['pending'],16400)
  self.assertEqual(d['liquidity']['opening'],2000)
  self.assertEqual(d['settlement_metrics']['venta']['weighted_days'],0)
  self.assertEqual(d['settlement_metrics']['venta']['settled_amount'],2000)
  for fmt in ('xlsx','pdf'):
   r=a.get(url.replace('/dashboard?','/dashboard/export?')+'&format='+fmt)
   self.assertEqual(r.status_code,200)
   self.assertTrue(r.content.startswith(b'PK' if fmt=='xlsx' else b'%PDF'))
   if fmt=='xlsx':
    w=load_workbook(io.BytesIO(r.content),data_only=True)
    self.assertEqual(w['Cartera']['B2'].value,164)
    w.close()
  rev=ep+'/'+str(i)+'/reverse';p={'date':day,'reference':'RECT-DASH','reason':'Prueba'}
  v=q(a,'POST',rev+'/preview',p)
  q(a,'POST',rev,{**p,'confirm':True,'preview_hash':v['preview_hash'],'request_key':'dashboard-reverse-001'})
  self.assertIsNone(q(a,'GET',url)['settlement_metrics']['venta']['weighted_days'])
  q(self.b,'GET',url,status=403)
  q(self.v,'GET',url,status=401)
  uid=q(a,'POST',pa+'/users',{'email':'dashboard@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'dashboard@example.org','password':base.PW})
  q(self.v,'GET',url,status=403)
  per={k:'none' for k in base.erp.MODULES};per['tesoreria']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  self.assertIsNone(q(self.v,'GET',url)['financial'])
  r=self.v.get(url.replace('/dashboard?','/dashboard/export?'))
  self.assertEqual(r.status_code,200)
  w=load_workbook(io.BytesIO(r.content));self.assertNotIn('Ratios',w.sheetnames);w.close()
