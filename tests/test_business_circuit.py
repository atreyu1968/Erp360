"""FUN-01: one coherent synthetic purchase-to-cash scenario, through HTTP APIs."""
import test_v03 as base
import test_accounting_documents as external
from integrity_report import inspect

class BusinessCircuit(base.V03):
 def test_purchase_stock_sale_accounting_and_cash(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  year,chart,customer,supplier,product,day=external.ExternalDocuments.fixtures(self)
  warehouse=q(a,'POST',pa+'/warehouses',{'code':'AUD','name':'Almacén de ensayo'})['id']
  order=q(a,'POST',pa+'/purchases',{'supplier_id':supplier,'warehouse_id':warehouse,
      'lines':[{'product_id':product,'quantity':'10','price':'40'}]})['id']
  purchase=pa+'/purchases/'+str(order)
  self.assertEqual(q(a,'GET',purchase)['lines'][0]['base'],40000)
  q(b,'GET',pb+'/purchases/'+str(order),status=404)
  self.assertEqual(q(a,'GET',pa+'/stock'),[])
  ext=pa+'/accounting/external-documents'
  def document(contact,sale,number,amount,tax,**origin):
   return dict(source='externa_manual',external_confirmed=True,direction='venta' if sale else 'compra',
       contact_id=contact,series='AUD',number=number,issued=day,date=day,tax='IGIC',
       tax_account_id=chart['477100' if sale else '472100'],total=amount+tax,
       lines=[dict(product_id=product,description='Mercancía de ensayo',base=amount,tax_amount=tax)],**origin)
  buy=document(supplier,False,'P001',40000,2800,purchase_order_id=order)
  q(a,'POST',ext+'/preview',buy,409)
  lid=q(a,'GET',purchase)['lines'][0]['id']
  rec={'request_key':'audit-purchase-partial-01','reference':'AUD-ALB-1','lines':[{'line_id':lid,'quantity':'4'}]}
  q(a,'POST',purchase+'/receipts',rec)
  self.assertTrue(q(a,'POST',purchase+'/receipts',rec)['replayed'])
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],4000)
  q(a,'POST',ext+'/preview',buy,409)
  q(a,'POST',purchase+'/receive')
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],10000)
  q(a,'POST',purchase+'/receive',status=409)
  def post_document(payload,key):
   i,h=external.ExternalDocuments.register(self,payload,'audit-external-'+key)
   path=ext+'/'+str(i)
   self.assertIsNone(q(a,'GET',path)['posting'])
   req={'confirm':True,'data_hash':h,'request_key':'audit-document-post-'+key}
   entry=q(a,'POST',path+'/post',req)['entry_id']
   self.assertTrue(q(a,'POST',path+'/post',req)['replayed'])
   journal=q(a,'GET',pa+'/accounting/journal/'+str(entry))
   self.assertEqual(journal['debit_total'],payload['total'])
   self.assertEqual(journal['credit_total'],payload['total'])
   q(b,'GET',pb+'/accounting/external-documents/'+str(i),status=404)
   return i
  purchase_doc=post_document(buy,'purchase')
  # Posting an external purchase invoice must not duplicate warehouse receipts.
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],10000)
  quote=q(a,'POST',pa+'/documents',dict(kind='presupuesto',contact_id=customer,date=day,
      lines=[dict(product_id=product,quantity='2')]))['id']
  source=quote;chain=[]
  for kind in ('pedido','albaran','factura_borrador'):
   source=q(a,'POST',pa+'/documents/'+str(source)+'/convert',{})['id']
   chain.append(source)
  q(a,'POST',pa+'/documents/'+str(chain[0])+'/reserve',dict(warehouse_id=warehouse,trace_mode='ordinary'))
  q(a,'POST',pa+'/documents/'+str(chain[1])+'/dispatch',dict(warehouse_id=warehouse,trace_mode='ordinary'))
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],8000)
  value=q(a,'GET',pa+'/valuation')
  self.assertEqual((value['fifo_total'],value['pmp_total']),(32000,32000))
  sid=q(a,'POST',pa+'/billing/series',dict(code='AUD',label='Serie de ensayo',year=int(day[:4]),kind='ordinaria'))['id']
  prep=q(a,'POST',pa+'/billing/preparations',dict(source_id=chain[-1],series_id=sid))['id']
  snap=q(a,'GET',pa+'/billing/preparations/'+str(prep))
  self.assertIsNone(snap['number'])
  self.assertEqual(snap['totals']['total'],21400)
  sell=document(customer,True,'V001',20000,1400,preparation_id=prep)
  sale_doc=post_document(sell,'sale')
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],8000)
  # No fiscal issuance or bank connection: synthetic external records only.
  self.assertFalse(q(a,'GET',pa+'/billing')['fiscal_issuance'])
  cash=q(a,'POST',pa+'/accounting/accounts',dict(code='57000001',name='Caja de ensayo'))['id']
  tid=q(a,'POST',pa+'/treasury/accounts',dict(code='AUD',name='Caja',kind='caja',account_id=cash))['id']
  mid=q(a,'POST',pa+'/treasury/methods',dict(code='AUD',name='Efectivo',kind='efectivo',treasury_id=tid))['id']
  portfolio=pa+'/treasury/portfolio/documents/'
  for i,key in ((purchase_doc,'purchase'),(sale_doc,'sale')):
   x=q(a,'GET',portfolio+str(i))
   q(a,'POST',portfolio+str(i)+'/admit',dict(request_key='audit-admission-'+key,confirm_unpaid=True,
      document_hash=x['data_hash'],journal_hash=x['posted_hash'],evidence='Evidencia ficticia',due_date=day))
  def settle(kind,i,amount,key):
   path=pa+'/treasury/'+kind
   d=dict(date=day,treasury_id=tid,method_id=mid,reference='AUD-'+key,evidence='Justificante ficticio',
      allocations=[dict(document_id=i,maturity_revision=0,ordinal=1,amount=amount)])
   preview=q(a,'POST',path+'/preview',d)
   req={**d,'preview_hash':preview['preview_hash'],'confirm':True,'request_key':'audit-settlement-'+key}
   first=q(a,'POST',path,req)
   self.assertEqual(q(a,'POST',path,req)['id'],first['id'])
  settle('receipts',sale_doc,21400,'receipt')
  settle('payments',purchase_doc,20000,'payment')
  self.assertEqual(q(a,'GET',portfolio+str(sale_doc))['pending'],0)
  self.assertEqual(q(a,'GET',portfolio+str(purchase_doc))['pending'],22800)
  self.assertEqual(q(a,'GET',pa+'/treasury/balances?year_id='+str(year))['total_mapped'],1400)
  self.assertEqual(q(a,'GET',pa+'/accounting/journal?year_id='+str(year))['total'],4)
  self.assertEqual(q(b,'GET',pb+'/stock'),[])
  self.assertEqual(q(b,'GET',pb+'/treasury/portfolio')['items'],[])
  self.assertTrue(inspect(base.erp.DB)['ok'])

if __name__=='__main__':
 import unittest
 unittest.main()
