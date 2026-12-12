from lxml import etree as E
import hashlib
import test_v03 as base
from ubl_lab import build,internal_check,NS

class UblLab(base.V03):
 def test_b2b(self):
  q=self.req;a,b=self.a,self.b;path=self.pa+'/billing/issuance-lab'
  for region,category,total in [('IGIC','L',133750),('IVA','S',151250)]:
   i=q(a,'POST',path,{'request_key':'lab-ubl-request-'+region,'region':region,'base_cents':125000})['id']
   p=q(a,'GET',path+'/'+str(i))['payload'];ep=path+'/'+str(i)+'/ubl'
   d=q(a,'GET',ep);self.assertEqual(d['version'],'2.5');self.assertEqual(d['category'],category);self.assertEqual(d['total_cents'],total);self.assertTrue(d['internal_ok']);self.assertIsNone(d['spfe_valid']);self.assertFalse(d['transmission'])
   r=a.get(ep+'/xml');self.assertEqual(r.status_code,200);self.assertEqual(hashlib.sha256(r.content).hexdigest().upper(),d['xml_sha256'])
   x=E.fromstring(r.content);self.assertEqual(x.xpath('string(cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory/cbc:ID)',namespaces=NS),category)
   self.assertEqual(x.xpath('string(cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:ValueQualifier)',namespaces=NS),region)
   self.assertEqual(internal_check(r.content,p),[])
   x.xpath('cac:LegalMonetaryTotal/cbc:PayableAmount',namespaces=NS)[0].text='1.00'
   self.assertTrue(internal_check(E.tostring(x),p))
   self.assertEqual(b.get(ep+'/xml').status_code,403)
   q(a,'POST',path+'/'+str(i)+'/cancel',{'request_key':'lab-ubl-cancel-'+region+'-0001','reason':'error_simulado'})
   self.assertEqual(a.get(ep+'/xml').status_code,409)
