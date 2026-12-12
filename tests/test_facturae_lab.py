import tempfile
from pathlib import Path
from lxml import etree as E
import test_v03 as base
from facturae_lab import NS,DS,SCHEMAS,validate

class FacturaeLab(base.V03):
 def test_export(self):
  q=self.req;a,b=self.a,self.b;path=self.pa+'/billing/issuance-lab'
  i=q(a,'POST',path,{'request_key':'lab-facturae-000001','region':'IGIC','base_cents':125000})['id']
  ep=path+'/'+str(i)+'/facturae'
  d=q(a,'GET',ep+'?public=true')
  self.assertFalse(d['signed']);self.assertFalse(d['transmission']);self.assertEqual(d['total_cents'],133750)
  self.assertEqual([x['role'] for x in d['dir3']],['01','02','03'])
  r=a.get(ep+'/xml?public=true');self.assertEqual(r.status_code,200)
  x=E.fromstring(r.content);self.assertEqual(x.tag,'{'+NS+'}Facturae')
  self.assertEqual(x.findtext('Invoices/Invoice/InvoiceTotals/InvoiceTotal'),'1337.50')
  self.assertEqual(x.findtext('Invoices/Invoice/TaxesOutputs/Tax/TaxTypeCode'),'03')
  self.assertEqual(x.findtext('Invoices/Invoice/Items/InvoiceLine/TaxesOutputs/Tax/TaxAmount/TotalAmount'),'87.50')
  self.assertEqual(x.xpath('//AdministrativeCentre/RoleTypeCode/text()'),['01','02','03'])
  self.assertEqual(E.fromstring(a.get(ep+'/xml').content).xpath('//AdministrativeCentre'),[])
  with tempfile.TemporaryDirectory() as tmp:
   self.assertEqual(validate(tmp,r.content)['status'],'missing')
   for name,ns in SCHEMAS.items():
    element='<xs:element name="Facturae" type="xs:anyType"/>' if ns==NS else ''
    (Path(tmp)/name).write_text('<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="'+ns+'">'+element+'</xs:schema>',encoding='utf-8')
   self.assertTrue(validate(tmp,r.content)['valid'])
   self.assertFalse(validate(tmp,b'<bad/>')['valid'])
  self.assertEqual(b.get(ep+'/xml').status_code,403)
  q(a,'POST',path+'/'+str(i)+'/cancel',{'request_key':'lab-facturae-cancel-0001','reason':'error_simulado'})
  self.assertEqual(a.get(ep+'/xml').status_code,409)
