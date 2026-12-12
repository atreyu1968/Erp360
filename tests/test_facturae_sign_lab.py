from lxml import etree as E
from cryptography import x509
from cryptography.hazmat.primitives import hashes
import test_v03 as base
from facturae_sign_lab import sign_lab,verify_lab,generate_certificate,parse,DS,POLICY
from facturae_lab import build
from signxml.exceptions import InvalidSignature,InvalidInput

class SignatureLab(base.V03):
 def test_signing(self):
  q=self.req;a,b=self.a,self.b;path=self.pa+'/billing/issuance-lab'
  i=q(a,'POST',path,{'request_key':'lab-signature-000001','region':'IGIC','base_cents':125000})['id']
  payload=q(a,'GET',path+'/'+str(i))['payload'];original=build(payload,True)
  raw,cert=sign_lab(original);self.assertTrue(verify_lab(raw,cert,original))
  _,other=generate_certificate()
  with self.assertRaises((InvalidSignature,InvalidInput,ValueError)):verify_lab(raw,other,original)
  root=parse(raw);root.find('Invoices/Invoice/InvoiceTotals/InvoiceTotal').text='1337.51'
  with self.assertRaises((InvalidSignature,InvalidInput,ValueError)):verify_lab(E.tostring(root),cert,original)
  ep=path+'/'+str(i)+'/facturae/sign-lab?public=true'
  r=a.post(ep);self.assertEqual(r.status_code,200,r.text);self.assertIn('verified-local',r.headers['X-ERP-LAB-Signature'])
  self.assertEqual(len(parse(r.content).findall('{'+DS+'}Signature')),1)
  self.assertEqual(b.post(ep).status_code,403)
  q(a,'POST',path+'/'+str(i)+'/cancel',{'request_key':'lab-signature-cancel-0001','reason':'error_simulado'})
  self.assertEqual(a.post(ep).status_code,409)
