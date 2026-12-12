import tempfile,unittest
from pathlib import Path
from lxml import etree as E
import test_v03 as base
from verifactu_xml import LR,SI,DS,SOAP,SCHEMAS,payload_bytes,soap_bytes,schema_report
from verifactu_test import fingerprint

class XMLFixtures(unittest.TestCase):
 def test_chain(self):
  ns={'lr':LR,'s':SI};root=E.fromstring(payload_bytes())
  records=root.xpath('lr:RegistroFactura/*',namespaces=ns)
  self.assertEqual(len(records),3)
  prev=''
  for r in records:
   kind='alta' if r.tag.endswith('RegistroAlta') else 'anulacion'
   fields={E.QName(x).localname:x.text for x in r.find('{'+SI+'}IDFactura')}
   if kind=='alta':
    for k in ('TipoFactura','CuotaTotal','ImporteTotal'):fields[k]=r.findtext('{'+SI+'}'+k)
   fields['Huella']=prev;fields['FechaHoraHusoGenRegistro']=r.findtext('{'+SI+'}FechaHoraHusoGenRegistro')
   self.assertEqual(fingerprint(kind,fields),r.findtext('{'+SI+'}Huella'))
   if prev:self.assertEqual(r.findtext('.//{'+SI+'}RegistroAnterior/{'+SI+'}Huella'),prev)
   prev=r.findtext('{'+SI+'}Huella')
  self.assertEqual(E.fromstring(soap_bytes()).find('{'+SOAP+'}Body')[0].tag,root.tag)
 def test_local_validator(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp);self.assertEqual(schema_report(path)['status'],'missing')
   for name,ns in SCHEMAS.items():
    imp='<xs:import namespace="'+SI+'" schemaLocation="SuministroInformacion.xsd"/>' if ns==LR else ''
    element='<xs:element name="RegFactuSistemaFacturacion" type="xs:anyType"/>' if ns==LR else ''
    (path/name).write_text('<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="'+ns+'">'+imp+element+'</xs:schema>',encoding='utf-8')
   self.assertTrue(schema_report(path)['valid'])
   self.assertFalse(schema_report(path,b'<bad/>')['valid'])
   (path/'SuministroLR.xsd').write_text('<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="'+LR+'"><xs:include schemaLocation="https://example.com/evil.xsd"/></xs:schema>',encoding='utf-8')
   self.assertEqual(schema_report(path)['status'],'error')

class XMLAPI(base.V03):
 def test_api(self):
  d=self.req(self.a,'GET',self.pa+'/billing/verifactu-xml')
  self.assertFalse(d['transmission']);self.assertEqual(d['records'],3)
  r=self.a.get(self.pa+'/billing/verifactu-xml/download?soap=true')
  self.assertEqual(r.status_code,200);self.assertEqual(E.fromstring(r.content).tag,'{'+SOAP+'}Envelope')
  self.req(self.b,'GET',self.pa+'/billing/verifactu-xml',status=403)
