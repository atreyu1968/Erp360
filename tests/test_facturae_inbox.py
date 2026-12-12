import sqlite3,hashlib
from lxml import etree as E
import test_v03 as base
from facturae_lab import build

class InboxTests(base.V03):
 def test_receive(self):
  a,b=self.a,self.b;q=self.req;path=self.pa+'/billing/facturae-inbox'
  i=q(a,'POST',self.pa+'/billing/issuance-lab',{'request_key':'lab-inbox-request-0001','region':'IGIC','base_cents':125000})['id']
  p=q(a,'GET',self.pa+'/billing/issuance-lab/'+str(i))['payload']
  raw=build(p)
  def post(client,url,data,sha=None):
   headers={'Content-Type':'application/xml'}
   if sha:headers['X-ERP-XML-SHA256']=sha
   return client.post(url,content=data,headers=headers)
  self.assertEqual(post(a,path+'/preview',raw).status_code,422)
  # Use a synthetic document addressed to the test company.
  x=E.fromstring(raw);x.find('Parties/BuyerParty/TaxIdentification/TaxIdentificationNumber').text='B00000002'
  co=int(self.pa.rsplit('/',1)[1])
  with base.erp.db() as c:c.execute('UPDATE companies SET tax_id=? WHERE id=?',('B00000002',co))
  raw=E.tostring(x,encoding='UTF-8',xml_declaration=True)
  preview=post(a,path+'/preview',raw);self.assertEqual(preview.status_code,200,preview.text)
  d=preview.json();self.assertEqual(d['totals']['InvoiceTotal'],'1337.50');self.assertFalse(d['signature_verified']);self.assertEqual(d['warnings'],['SIN_FIRMA'])
  sha=hashlib.sha256(raw).hexdigest().upper()
  self.assertEqual(post(a,path,raw).status_code,409)
  self.assertEqual(post(a,path,raw,'bad').status_code,409)
  r=post(a,path,raw,sha);self.assertEqual(r.status_code,200,r.text);j=r.json()['id']
  self.assertTrue(post(a,path,raw,sha).json()['replayed'])
  self.assertEqual(post(a,path+'/preview',raw).json()['duplicate'],'exact')
  altered=raw.replace(b'1337.50',b'1337.51')
  d=post(a,path+'/preview',altered).json();self.assertEqual(d['duplicate'],'conflict');self.assertIn('TOTAL_FACTURA_INCONSISTENTE',d['warnings'])
  self.assertEqual(post(a,path,altered,d['sha256']).status_code,409)
  self.assertEqual(a.get(path+'/'+str(j)+'/xml').content,raw)
  self.assertEqual(b.get(path+'/'+str(j)+'/xml').status_code,403)
  self.assertEqual(b.get(self.pb+'/billing/facturae-inbox/'+str(j)).status_code,404)
  self.assertEqual(post(a,path+'/preview',b'<!DOCTYPE x [<!ENTITY ext SYSTEM "file:///etc/passwd">]><x>&ext;</x>').status_code,422)
  self.assertEqual(post(a,path+'/preview',b'x'*2000001).status_code,413)
  with base.erp.db() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM facturae_inbox').fetchone()[0],1)
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM facturae_inbox WHERE id=?',(j,))
   c.execute('DROP TRIGGER facturae_inbox_no_update');c.execute('UPDATE facturae_inbox SET xml=? WHERE id=?',(b'tampered',j))
  self.assertEqual(a.get(path+'/'+str(j)+'/xml').status_code,409)
