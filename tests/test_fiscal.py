import test_v03 as base

class Fiscal(base.V03):
 def test_classification(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  def draft(client,path):
   sid=q(client,'POST',path+'/billing/series',{'code':'F','label':'General','year':2026,'kind':'ordinaria'})['id']
   c=q(client,'POST',path+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
   p=q(client,'POST',path+'/products',{'sku':'P','name':'Producto','price':'100','tax':'0'})['id']
   source=q(client,'POST',path+'/documents',{'kind':'factura_borrador','contact_id':c,'lines':[{'product_id':p,'quantity':'1'}]})['id']
   i=q(client,'POST',path+'/billing/preparations',{'source_id':source,'series_id':sid})['id']
   return path+f'/billing/preparations/{i}'
  with base.erp.db() as conn:
   conn.execute('UPDATE companies SET region=? WHERE id=?',('IVA',int(pb.split('/')[-1])))
  ig=draft(a,pa);iva=draft(b,pb)
  self.assertEqual(q(a,'GET',ig)['lines'][0]['treatment'],'pendiente')
  def line(mode,tax='0',ref='',surcharge='0'):
   return {'description':'Concepto','quantity':'1','price':'100','tax':tax,'treatment':mode,'fiscal_reference':ref,'surcharge_rate':surcharge}
  def data(lines):return {'revision':0,'reason':'Clasificación fiscal','lines':lines}
  q(a,'PUT',ig,data([line('exenta')]),422)
  q(a,'PUT',ig,data([line('inversion','7','Referencia de prueba')]),422)
  q(a,'PUT',ig,data([line('sujeta')]),422)
  q(a,'PUT',ig,data([line('sujeta','7','Referencia de prueba','5.2')]),422)
  q(a,'PUT',ig,data([line('exenta',ref='Referencia E'),line('no_sujeta',ref='Referencia N'),line('inversion',ref='Referencia I'),line('sujeta',ref='Referencia Z'),line('sujeta','7')]))
  snap=q(a,'GET',ig)
  self.assertEqual(len(snap['taxes']),5)
  self.assertEqual(snap['totals']['total'],50700)
  self.assertEqual(snap['totals']['surcharge'],0)
  self.assertIsNone(snap['number'])
  self.assertEqual(q(a,'GET',ig+'/revisions/0')['lines'][0]['treatment'],'pendiente')
  q(b,'PUT',iva,data([line('sujeta','21','Referencia de prueba','5.2')]))
  snap=q(b,'GET',iva)
  self.assertEqual((snap['totals']['tax'],snap['totals']['surcharge'],snap['totals']['payable']),(2100,520,12620))
  self.assertEqual(snap['taxes'][0]['surcharge'],520)
