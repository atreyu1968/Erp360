"""Internal tax-book audit across IGIC and IVA tenants; not a legal validation."""
import test_v03 as base
from fastapi.testclient import TestClient
from integrity_report import inspect

class TaxRegimeIsolation(base.V03):
 def test_tax_regimes_retention_and_reconciliation(self):
  q=self.req
  iva=TestClient(base.erp.app,headers=base.H)
  self.addCleanup(iva.close)
  co=q(self.root,'POST','/api/companies',dict(name='IVA ensayo',tax_id='B87654321',region='IVA',
       admin_email='iva-audit@example.org',admin_password=base.PW))['id']
  q(iva,'POST','/api/login',dict(email='iva-audit@example.org',password=base.PW))
  pi='/api/c/'+str(co)
  igic,pg=self.a,self.pa
  day='2026-03-15'
  def scenario(client,path,regime,rate):
   cid=int(path.rsplit('/',1)[1])
   with base.erp.db() as c:
    c.execute('UPDATE companies SET tax_id=? WHERE id=?',('B12345678' if regime=='IGIC' else 'B87654321',cid))
   q(client,'POST',path+'/accounting/years',dict(label='2026',start_date='2026-01-01',end_date='2026-12-31'))
   q(client,'POST',path+'/accounting/accounts/seed',{})
   chart={x['code']:x['id'] for x in q(client,'GET',path+'/accounting/accounts')['accounts']}
   customer=q(client,'POST',path+'/contacts',dict(kind='cliente',name='Cliente ensayo',tax_id='B11111111'))['id']
   supplier=q(client,'POST',path+'/contacts',dict(kind='proveedor',name='Proveedor ensayo',tax_id='B22222222'))['id']
   for i in (customer,supplier):q(client,'POST',path+'/accounting/contact-account/'+str(i)+'/generate',{})
   product=q(client,'POST',path+'/products',dict(sku='TAX',name='Servicio de ensayo',price='100',tax=str(rate//100)))['id']
   q(client,'PUT',path+'/accounting/product-accounts/'+str(product),dict(sale_account_id=chart['705'],purchase_account_id=chart['629']))
   ext=path+'/accounting/external-documents'
   books=path+'/accounting/tax-books'
   ids=[]
   for sale,contact,amount in ((True,customer,20000),(False,supplier,10000)):
    quota=amount*rate//10000
    retained=3000 if sale else 1500
    code=('477' if sale else '472')+('100' if regime=='IGIC' else '000')
    d=dict(source='externa_manual',external_confirmed=True,direction='venta' if sale else 'compra',
       contact_id=contact,series='AUD',number='V1' if sale else 'P1',issued=day,date=day,tax=regime,
       tax_account_id=chart[code],withholding=retained,withholding_account_id=chart['473' if sale else '475100'],
       total=amount+quota-retained,lines=[dict(product_id=product,description='Servicio',base=amount,tax_amount=quota)])
    q(client,'POST',ext+'/preview',{**d,'tax':'IVA' if regime=='IGIC' else 'IGIC'},422)
    v=q(client,'POST',ext+'/preview',d)
    h=v['preview_hash']
    i=q(client,'POST',ext,{**d,'preview_hash':h,'request_key':'tax-audit-create-'+str(sale)})['id']
    j=q(client,'POST',ext+'/'+str(i)+'/post',dict(confirm=True,data_hash=h,request_key='tax-audit-post-'+str(sale)))['entry_id']
    posted=q(client,'GET',path+'/accounting/journal/'+str(j))
    self.assertEqual((posted['debit_total'],posted['credit_total']),(amount+quota,amount+quota))
    review=dict(request_key='tax-audit-review-'+str(sale),revision=0,confirm=True,document_hash=h,
       contact_name='Tercero ficticio',operation_date=day,fiscal_date=day,received_date=None if sale else day,
       reason='',lines=[dict(treatment='sujeta',rate_bp=rate,reason='')])
    q(client,'POST',books+'/documents/'+str(i),{**review,'lines':[dict(treatment='sujeta',rate_bp=rate+1,reason='')]},422)
    q(client,'POST',books+'/documents/'+str(i),review)
    self.assertTrue(q(client,'POST',books+'/documents/'+str(i),review)['replayed'])
    ids.append((i,j))
   report_path=books+'?start=2026-01-01&end=2026-03-31'
   report=q(client,'GET',report_path)
   self.assertEqual(set(report['by_tax']),{regime})
   self.assertEqual(report['pending'],[])
   self.assertEqual(report['issues'],[])
   self.assertEqual(report['reconciliation'],dict(input=rate,output=2*rate,expected_input=rate,expected_output=2*rate))
   self.assertEqual(report['by_tax'][regime]['indicative_net'],rate)
   self.assertEqual(report['by_tax'][regime]['withholding_sales'],3000)
   self.assertEqual(report['by_tax'][regime]['withholding_purchases'],1500)
   self.assertFalse(report['official_ready'])
   self.assertFalse(report['submission_enabled'])
   return report_path,ids,report
  gp,gi,gr=scenario(igic,pg,'IGIC',700)
  ip,ii,ir=scenario(iva,pi,'IVA',2100)
  q(igic,'GET',ip,status=403)
  q(iva,'GET',gp,status=403)
  q(iva,'GET',pi+'/accounting/tax-books/documents/'+str(gi[0][0]),status=404)
  q(igic,'POST',pg+'/accounting/journal/'+str(gi[0][1])+'/reverse',
     dict(date=day,reason='Reversión contable de ensayo',request_key='tax-audit-reverse'))
  revised=q(igic,'GET',gp)
  self.assertEqual(revised['by_tax']['IGIC']['output'],1400)
  self.assertEqual(revised['reconciliation']['output'],0)
  self.assertTrue(any(x['type']=='contraasiento_sin_rectificacion_fiscal' for x in revised['issues']))
  self.assertEqual(q(iva,'GET',ip),ir)
  self.assertTrue(inspect(base.erp.DB)['ok'])
