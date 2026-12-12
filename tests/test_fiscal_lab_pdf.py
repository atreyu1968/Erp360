import io
from urllib.parse import urlsplit,parse_qs
from pypdf import PdfReader
from PIL import Image,ImageDraw
import zxingcpp
import test_v03 as base
from fiscal_lab_pdf import qr_url
from verifactu_qr import matrix

class LabPDF(base.V03):
 def test_document(self):
  q=self.req;a,b=self.a,self.b;path=self.pa+'/billing/issuance-lab'
  i=q(a,'POST',path,{'request_key':'lab-pdf-request-0001','region':'IGIC','base_cents':125000})['id']
  x=q(a,'GET',path+'/'+str(i));p=x['payload'];url=qr_url(p);args=parse_qs(urlsplit(url).query)
  self.assertEqual(args['importe'],['1337.50']);self.assertEqual(args['numserie'],[p['identity']['number']]);self.assertEqual(args['fecha'],[p['identity']['issued']])
  m=matrix(url);n=len(m);scale=10;im=Image.new('RGB',((n+8)*scale,)*2,'white');draw=ImageDraw.Draw(im)
  for y,row in enumerate(m):
   for k,v in enumerate(row):
    if v:draw.rectangle(((k+4)*scale,(y+4)*scale,(k+5)*scale-1,(y+5)*scale-1),fill='black')
  self.assertEqual(zxingcpp.read_barcode(im).text,url)
  endpoint=path+'/'+str(i)+'/pdf'
  r=a.get(endpoint);self.assertEqual(r.status_code,200);self.assertEqual(r.headers['content-type'],'application/pdf');self.assertIn('no-store',r.headers['cache-control'])
  original=r.content;pdf=PdfReader(io.BytesIO(original));self.assertEqual(len(pdf.pages),1)
  t=pdf.pages[0].extract_text();self.assertIn('NO ES UNA FACTURA',t);self.assertIn('1.337,50 EUR',t);self.assertIn(p['identity']['number'],t);self.assertIn(x['hash'][:32],t);self.assertIn(x['xml_hash'][:32],t);self.assertIn('QR de ensayo',t)
  self.assertEqual(a.get(endpoint).content,original)
  j=q(a,'POST',path+'/'+str(i)+'/cancel',{'request_key':'lab-pdf-cancel-0001','reason':'error_simulado'})['id']
  self.assertEqual(a.get(endpoint).content,original)
  r=a.get(path+'/'+str(j)+'/pdf');self.assertEqual(r.status_code,200);text=PdfReader(io.BytesIO(r.content)).pages[0].extract_text();self.assertIn('JUSTIFICANTE DE ANULACIÓN',text);self.assertIn('no incorpora QR',text)
  self.assertEqual(b.get(endpoint).status_code,403)
  self.assertEqual(b.get(self.pb+'/billing/issuance-lab/'+str(i)+'/pdf').status_code,404)
  with base.erp.db() as c:
   c.execute('DROP TRIGGER fiscal_lab_no_update');c.execute('UPDATE fiscal_lab_issues SET xml_hash=? WHERE id=?',('X',i))
  self.assertEqual(a.get(endpoint).status_code,409)
