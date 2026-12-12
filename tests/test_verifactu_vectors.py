import test_v03 as base
from verifactu_test import selftest,fixtures,fingerprint,input_string,xml_report
from xml.etree import ElementTree as ET
import unittest

class HashVectors(unittest.TestCase):
 def test_public_examples(self):
  d=selftest();self.assertTrue(d['ok']);self.assertEqual(len(d['cases']),3)
  for kind,fields in fixtures():
   self.assertEqual(len(fingerprint(kind,fields)),64)
   self.assertEqual(fingerprint(kind,{k:' '+v+' ' for k,v in fields.items()}),fingerprint(kind,fields))
   self.assertEqual(fingerprint(kind,dict(reversed(list(fields.items())))),fingerprint(kind,fields))
   with self.assertRaises(ValueError):input_string(kind,{**fields,'extra':'x'})
  root=ET.fromstring(xml_report());self.assertEqual(root.attrib['remitible'],'NO')
  self.assertEqual(len(root.findall('Caso')),3)

class HashAPI(base.V03):
 def test_ensayo(self):
  d=self.req(self.a,'GET',self.pa+'/billing/verifactu-test')
  self.assertTrue(d['ok']);self.assertFalse(d['transmission'])
  r=self.a.get(self.pa+'/billing/verifactu-test/xml')
  self.assertEqual(r.status_code,200);self.assertEqual(ET.fromstring(r.content).attrib['esquemaAEAT'],'NO')
  self.req(self.b,'GET',self.pa+'/billing/verifactu-test',status=403)
