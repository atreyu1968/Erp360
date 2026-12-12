import base64,io
import test_v03 as base
from PIL import Image
from pypdf import PdfReader

class BillingPDF(base.V03):
 def test_pdf_branding_and_history(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  sid=q(a,'POST',pa+'/billing/series',{'code':'F','label':'General','year':2026,'kind':'ordinaria'})['id']
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente Atlántico'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto <especial> & servicio','price':'100','tax':'7'})['id']
  source=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':c,'lines':[{'product_id':p,'quantity':'1'}]})['id']
  i=q(a,'POST',pa+'/billing/preparations',{'source_id':source,'series_id':sid})['id']
  path=pa+f'/billing/preparations/{i}'
  logo=io.BytesIO();Image.new('RGB',(140,70),'blue').save(logo,format='PNG')
  brand={'color':'#334455','footer':'Condiciones de prueba','logo':base64.b64encode(logo.getvalue()).decode()}
  q(a,'PUT',pa+'/billing/branding',{**brand,'color':'bad'},422)
  q(a,'PUT',pa+'/billing/branding',{**brand,'logo':'%%%invalid'},422)
  q(a,'PUT',pa+'/billing/branding',brand)
  self.assertTrue(q(a,'GET',pa+'/billing/branding')['logo_present'])
  self.assertFalse(q(b,'GET',pb+'/billing/branding')['logo_present'])
  def pdf(url):
   r=a.get(url);self.assertEqual(r.status_code,200,r.text[:300] if r.status_code!=200 else '')
   self.assertEqual(r.headers['content-type'],'application/pdf');self.assertIn('no-store',r.headers['cache-control'])
   return PdfReader(io.BytesIO(r.content))
  old=pdf(path+'/pdf')
  text=' '.join(p.extract_text() for p in old.pages)
  self.assertIn('BORRADOR NO FISCAL',text)
  self.assertIn('Cliente Atlántico',text)
  self.assertIn('107,00 EUR',text)
  self.assertIn('Condiciones de prueba',text)
  self.assertEqual(b.get(pb+f'/billing/preparations/{i}/pdf').status_code,404)
  self.assertEqual(b.get(path+'/pdf').status_code,403)
  d={'revision':0,'reason':'Documento largo','lines':[{'description':f'Concepto {n:03} '+('descripción extensa ' * 14),'quantity':'1','price':'10','tax':'7'} for n in range(100)]}
  q(a,'PUT',path,d)
  current=pdf(path+'/pdf')
  self.assertGreater(len(current.pages),1)
  for page in current.pages:self.assertIn('BORRADOR NO FISCAL',page.extract_text())
  text=' '.join(p.extract_text() for p in current.pages)
  self.assertIn('Concepto 099',text);self.assertIn('1.070,00 EUR',text)
  self.assertIn('107,00 EUR',' '.join(p.extract_text() for p in pdf(path+'/pdf?revision=0').pages))
  q(a,'PUT',pa+'/billing/branding',{'color':'#334455','footer':'','remove_logo':True})
  self.assertFalse(q(a,'GET',pa+'/billing/branding')['logo_present'])
