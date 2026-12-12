import io,unittest
from datetime import date
from urllib.parse import urlsplit,parse_qs
from PIL import Image
from pypdf import PdfReader
import zxingcpp
import test_v03 as base
from verifactu_qr import fixture,test_url,png_bytes,pdf_bytes,report_data,PRE

class QRUnit(unittest.TestCase):
 def test_url(self):
  d=report_data();u=urlsplit(fixture())
  self.assertEqual(u.netloc,'prewww2.aeat.es')
  self.assertEqual(set(d['parameters']),{'nif','numserie','fecha','importe'})
  self.assertEqual(d['parameters']['numserie'],'LAB-2026/001 & A')
  self.assertIn('%26',fixture())
  self.assertEqual(parse_qs(urlsplit(test_url('A+B #/%',date(2026,1,1),-12345)).query)['importe'],['-123.45'])
  for series in ('','Ñ','A'*61,'A\nB'):
   with self.assertRaises(ValueError):test_url(series,date(2026,1,1),100)
  with self.assertRaises(ValueError):test_url('A',date(2026,1,1),100_000_000_000_000)
  self.assertFalse(d['transmission']);self.assertEqual(d['size_mm'],35)
 def test_decode(self):
  im=Image.open(io.BytesIO(png_bytes()))
  result=zxingcpp.read_barcode(im)
  self.assertIsNotNone(result);self.assertEqual(result.text,fixture())
 def test_pdf(self):
  doc=PdfReader(io.BytesIO(pdf_bytes()));self.assertEqual(len(doc.pages),1)
  t=doc.pages[0].extract_text()
  self.assertIn('NO ES UNA FACTURA',t);self.assertIn('35 x 35 mm',t);self.assertIn('121,00 EUR',t)

class QRAPI(base.V03):
 def test_api(self):
  d=self.req(self.a,'GET',self.pa+'/billing/verifactu-qr')
  self.assertFalse(d['invoice'])
  for ext,media in [('png','image/png'),('pdf','application/pdf')]:
   r=self.a.get(self.pa+'/billing/verifactu-qr/'+ext)
   self.assertEqual(r.status_code,200);self.assertEqual(r.headers['content-type'],media)
   self.assertIn('no-store',r.headers['cache-control'])
   self.assertEqual(self.b.get(self.pa+'/billing/verifactu-qr/'+ext).status_code,403)
