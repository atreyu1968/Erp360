from datetime import date,timedelta
import io
from openpyxl import load_workbook
import test_treasury_receipts as receipts
import test_v03 as base

class CustomerProfitability(receipts.Receipts):
 def test_customer_profitability(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  y,cash,tid,mid,day,docs=self.setup_receipts()
  i,path=docs[0];j,path2=docs[1]
  c=q(a,'GET',path)['contact_id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Otro cliente'})['id']
  other=q(b,'POST',pb+'/contacts',{'kind':'cliente','name':'Otra empresa'})['id']
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'MARGEN','name':'Producto rentable','price':'30','tax':'7','cost':'5'})['id']
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'10','unit_cost':'10','reason':'Inicial'})
  for customer,qty in [(c,'3'),(cl,'2')]:
   doc=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':customer,'lines':[{'product_id':p,'quantity':qty}]})['id']
   q(a,'POST',pa+'/documents/'+str(doc)+'/dispatch',{'warehouse_id':w})
  today=date.today().isoformat()
  future=(date.fromisoformat(day)+timedelta(days=45)).isoformat()
  ep=pa+'/treasury/receipts'
  payload={'date':day,'treasury_id':tid,'method_id':mid,'reference':'REC-MARGEN','evidence':'Recibo','allocations':[{'document_id':i,'maturity_revision':0,'ordinal':1,'amount':2000}]}
  preview=q(a,'POST',ep+'/preview',payload)
  q(a,'POST',ep,{**payload,'preview_hash':preview['preview_hash'],'confirm':True,'request_key':'customer-margin-receipt-0001'})
  url=pa+'/management/profitability/customers'
  args='?start='+today+'&end='+today+'&as_at='+future
  d=q(a,'GET',url+args);rows={v['contact_id']:v for v in d['rows']}
  self.assertEqual(d['totals']['dispatch_base_cents'],15000)
  self.assertEqual(rows[c]['fifo_margin_cents'],6000)
  self.assertEqual(rows[cl]['pmp_margin_cents'],4000)
  self.assertEqual(rows[c]['commercial_share_bp'],6000)
  self.assertEqual(rows[c]['credit']['confirmed_paid_cents'],2000)
  self.assertEqual(rows[c]['credit']['confirmed_pending_cents'],16400)
  self.assertEqual(rows[c]['credit']['aging']['31_60'],16400)
  self.assertEqual(rows[cl]['credit']['confirmed_pending_cents'],0)
  self.assertEqual(q(a,'GET',url+args+'&contact_id='+str(c))['row_count'],1)
  q(a,'GET',url+args+'&contact_id='+str(other),status=404)
  q(b,'GET',url+args,status=403)
  q(b,'GET',url+'/export'+args+'&format=xlsx',status=403)
  x=a.get(url+'/export'+args+'&format=xlsx');self.assertEqual(x.status_code,200)
  wb=load_workbook(io.BytesIO(x.content))
  self.assertEqual(wb.sheetnames,['Identificación','Resumen comercial','Márgenes','Resumen cartera','Cartera','Antigüedad'])
  self.assertEqual(wb['Resumen cartera']['C2'].value,164)
  pfile=a.get(url+'/export'+args+'&format=pdf');self.assertEqual(pfile.status_code,200);self.assertTrue(pfile.content.startswith(b'%PDF'))
  # An unmatched ledger entry makes the confirmed outstanding balance uncertain.
  account=q(a,'GET',path)['account_id'];journal=pa+'/accounting/journal'
  jid=q(a,'POST',journal,{'request_key':'customer-margin-manual-0001','date':day,'description':'Sin asignar','lines':[{'account_id':cash,'debit':100,'credit':0},{'account_id':account,'debit':0,'credit':100}]})['id']
  q(a,'POST',journal+'/'+str(jid)+'/post',{'request_key':'customer-margin-manual-post-0001','revision':0})
  k=q(a,'GET',url+args+'&contact_id='+str(c))['rows'][0]['credit']
  self.assertTrue(k['needs_review']);self.assertEqual(k['unconfirmed_amount_cents'],18400);self.assertEqual(k['confirmed_pending_cents'],0)
  uid=q(a,'POST',pa+'/users',{'email':'customer-report@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'customer-report@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES}
  per.update({k:'read' for k in ('gestion','ventas','compras','almacen','contabilidad','clientes')})
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',url+args,status=403)
  per['tesoreria']='read';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',url+args)
