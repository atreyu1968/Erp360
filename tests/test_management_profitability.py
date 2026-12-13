from datetime import date
import io
from openpyxl import load_workbook
import test_v03 as base

class Profitability(base.V03):
 def test_product_margin(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  z=q(b,'POST',pb+'/warehouses',{'code':'Z','name':'Otra empresa'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'30','tax':'7','cost':'5'})['id']
  unknown=q(a,'POST',pa+'/products',{'sku':'U','name':'Sin coste histórico','price':'40','tax':'7','cost':'0'})['id']
  for price in ['10','20']:
   q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'10','unit_cost':price,'reason':'Inicial'})
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':unknown,'kind':'entrada','quantity':'2','reason':'Coste desconocido'})
  i=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':cl,'lines':[{'product_id':p,'quantity':'2'},{'product_id':p,'quantity':'3'}]})['id']
  q(a,'POST',pa+f'/documents/{i}/dispatch',{'warehouse_id':w})
  path=pa+'/management/profitability/products';today=date.today().isoformat()
  args='?start='+today+'&end='+today
  d=q(a,'GET',path+args)
  self.assertEqual(d['row_count'],1)
  row=d['rows'][0]
  self.assertEqual((row['dispatch_quantity'],row['dispatch_base_cents'],row['dispatch_tax_cents']),(5000,15000,1050))
  self.assertEqual((row['fifo_cost_cents'],row['pmp_cost_cents'],row['fifo_margin_cents'],row['pmp_margin_cents']),(5000,7500,10000,7500))
  cut=d['batch_cut']
  mid=next(x['id'] for x in q(a,'GET',pa+'/returns')['origins'] if x['kind']=='expedicion' and x['quantity']==-2000)
  q(a,'POST',pa+'/returns',{'movement_id':mid,'quantity':'1','reason':'Devolución','request_key':'return-profitability-0001'})
  j=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':cl,'lines':[{'product_id':unknown,'quantity':'1'}]})['id']
  q(a,'POST',pa+f'/documents/{j}/dispatch',{'warehouse_id':w})
  d=q(a,'GET',path+args);rows={v['product_id']:v for v in d['rows']}
  self.assertEqual(rows[p]['return_quantity'],1000)
  self.assertEqual(rows[p]['fifo_returned_cost_cents'],1000)
  self.assertEqual(rows[p]['pmp_returned_cost_cents'],1500)
  self.assertEqual(rows[p]['fifo_margin_cents'],10000)
  self.assertIsNone(rows[unknown]['fifo_margin_cents'])
  self.assertIsNone(d['totals']['pmp_margin_cents'])
  self.assertEqual(d['totals']['fifo_unknown_quantity'],1000)
  self.assertEqual(q(a,'GET',path+args+'&batch_cut='+str(cut))['row_count'],1)
  self.assertEqual(q(a,'GET',path+args+'&batch_cut=0')['row_count'],0)
  q(a,'GET',path+args+'&warehouse_id='+str(z),status=404)
  q(b,'GET',path+args,status=403)
  q(b,'GET',path+'/export'+args+'&format=xlsx',status=403)
  x=a.get(path+'/export'+args+'&format=xlsx')
  self.assertEqual(x.status_code,200)
  wb=load_workbook(io.BytesIO(x.content))
  self.assertEqual(wb.sheetnames,['Identificación','Resumen','Productos','Familias'])
  self.assertEqual(wb['Productos']['G2'].value,100)
  self.assertIsNone(wb['Productos']['G3'].value)
  pdf=a.get(path+'/export'+args+'&format=pdf');self.assertEqual(pdf.status_code,200);self.assertTrue(pdf.content.startswith(b'%PDF'))
