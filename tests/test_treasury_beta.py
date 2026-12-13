import base64,io,zipfile
from openpyxl import Workbook
import test_v03 as base
import test_treasury_portfolio as portfolio
from integrity_report import inspect

class TreasuryBeta(base.V03):
 def fixtures(self):return portfolio.Portfolio.fixtures(self)
 def register(self,d,key):return portfolio.Portfolio.register(self,d,key)
 def make_document(self,*args,**kw):return portfolio.Portfolio.make_document(self,*args,**kw)
 def test_complete_financial_cycle(self):
  q=self.req;a=self.a;pa=self.pa;y,chart,c,s,p,day=self.fixtures();ep=pa+'/treasury'
  def iban(n):
   bban=str(n).zfill(20);return 'ES'+str(98-int(bban+'142800')%97).zfill(2)+bban
  aid=q(a,'POST',pa+'/accounting/accounts',{'code':'57200001','name':'Banco'})['id']
  tid=q(a,'POST',ep+'/accounts',{'code':'BANK','kind':'banco','name':'Banco','account_id':aid,'iban':iban(1)})['id']
  mid=q(a,'POST',ep+'/methods',{'code':'TR','name':'Transferencia','kind':'transferencia','treasury_id':tid})['id']
  docs={}
  for sale,contact,key in [(True,c,'BETA1'),(False,s,'BETA2')]:
   i=self.make_document(chart,contact,p,day,sale,key);path=ep+'/portfolio/documents/'+str(i)
   x=q(a,'GET',path);q(a,'POST',path+'/admit',{'request_key':'beta-admission-'+key,'confirm_unpaid':True,'document_hash':x['data_hash'],'journal_hash':x['posted_hash'],'evidence':'Revisado','due_date':day})
   docs[sale]=i
  profile={'revision':0,'holder':'Proveedor ficticio','iban':iban(2),'active':True,'evidence':'Prueba'}
  q(a,'POST',ep+'/sepa/profiles/'+str(s),profile)
  req={'kind':'SCT','treasury_id':tid,'code':'BETA-SCT','execution_date':day,'items':[{'document_id':docs[False],'revision':0,'ordinal':1}]}
  pv=q(a,'POST',ep+'/sepa/batches/preview',req)
  batch=q(a,'POST',ep+'/sepa/batches',{**req,'preview_hash':pv['preview_hash'],'confirm':True,'request_key':'beta-remittance-001'})['id']
  q(a,'POST',ep+'/sepa/profiles/'+str(s),{**profile,'revision':1,'iban':iban(3)},409)
  self.assertTrue(q(a,'GET',ep+'/portfolio/documents/'+str(docs[False])+'/maturities')['reserved'])
  pay={'date':day,'treasury_id':tid,'method_id':mid,'reference':'PAY-BETA','evidence':'Prueba','allocations':[{'document_id':docs[False],'maturity_revision':0,'ordinal':1,'amount':4000}]}
  q(a,'POST',ep+'/payments/preview',pay,409)
  b=q(a,'GET',ep+'/sepa/batches/'+str(batch))
  q(a,'POST',ep+'/sepa/batches/'+str(batch)+'/cancel',{'reason':'Liberación','confirm':True,'data_hash':b['hash']})
  q(a,'POST',ep+'/sepa/profiles/'+str(s),{**profile,'revision':1,'iban':iban(3)})
  v=q(a,'POST',ep+'/payments/preview',pay);pj=q(a,'POST',ep+'/payments',{**pay,'confirm':True,'preview_hash':v['preview_hash'],'request_key':'beta-payment-001'})['entry_id']
  rec={**pay,'reference':'REC-BETA','allocations':[{'document_id':docs[True],'maturity_revision':0,'ordinal':1,'amount':9200}]}
  v=q(a,'POST',ep+'/receipts/preview',rec);rj=q(a,'POST',ep+'/receipts',{**rec,'confirm':True,'preview_hash':v['preview_hash'],'request_key':'beta-receipt-001'})['entry_id']
  self.assertEqual(q(a,'GET',ep+'/balances?year_id='+str(y))['total_mapped'],5200)
  raw='Fecha;Concepto;Importe\n'+day+';Cobro;92.00\n'+day+';Pago;-40.00\n'
  d={'treasury_id':tid,'iban':iban(1),'format':'csv','separator':';','filename':'beta.csv','file':base64.b64encode(raw.encode()).decode(),'mapping':{'booking_date':'Fecha','description':'Concepto','amount':'Importe'},'start_date':day,'end_date':day,'opening':0,'closing':5200}
  st=ep+'/statements';v=q(a,'POST',st+'/preview',d);sid=q(a,'POST',st,{**d,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'beta-statement-001'})['id']
  path=st+'/'+str(sid)+'/reconciliation';r=q(a,'GET',path)
  self.assertEqual(len(r['suggestions']),2)
  for n,m in enumerate(r['suggestions']):
   d={'movement_ids':[m['movement_id']],'line_ids':[m['line_id']],'reason':'Revisión documental'}
   v=q(a,'POST',path+'/preview',d);q(a,'POST',path,{**d,'confirm':True,'preview_hash':v['preview_hash'],'request_key':'beta-reconciliation-'+str(n)})
  r=q(a,'GET',path);self.assertEqual(r['summary']['bank_unmatched_count'],0);self.assertEqual(r['summary']['movement_difference'],0)
  d=q(a,'GET',ep+'/dashboard?year_id='+str(y)+'&cutoff='+day)
  self.assertEqual(d['portfolio']['totals']['venta']['pending'],0)
  self.assertEqual(d['portfolio']['totals']['compra']['pending'],5200)
  self.assertEqual(d['liquidity']['opening'],5200);self.assertEqual(d['liquidity']['closing'],0)
  self.assertEqual(d['banks'][0]['pending_count'],0)
  self.assertTrue(inspect(base.erp.DB)['ok'])
  v=q(a,'GET',ep+'/readiness');self.assertEqual(v['counts']['reconciliations'],2);self.assertFalse(v['production_ready']);self.assertFalse(v['bank_execution_enabled'])
  q(self.b,'GET',ep+'/readiness',status=403)
  self.assertEqual(q(self.b,'GET',self.pb+'/treasury/readiness')['counts']['portfolio'],0)
 def test_xlsx_understated_dimensions(self):
  w=Workbook();s=w.active;s.append(['Fecha','Concepto','Importe']);s.append(['2026-01-01','Prueba',12]);s.cell(row=5002,column=1,value='Oculto')
  f=io.BytesIO();w.save(f)
  b=io.BytesIO()
  with zipfile.ZipFile(io.BytesIO(f.getvalue())) as src,zipfile.ZipFile(b,'w') as dst:
   for name in src.namelist():
    v=src.read(name)
    if name=='xl/worksheets/sheet1.xml':v=v.replace(b'A1:C5002',b'A1:C2')
    dst.writestr(name,v)
  q=self.req;q(self.a,'POST',self.pa+'/treasury/statements/inspect',{'format':'xlsx','file':base64.b64encode(b.getvalue()).decode()},422)
