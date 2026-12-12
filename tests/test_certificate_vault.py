import os,tempfile,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.exceptions import InvalidTag
import test_v03 as base
import certificate_vault as vault

class CertificateVault(base.V03):
 def test_vault(self):
  co=int(self.pa.split('/')[-1]);other=int(self.pb.split('/')[-1])
  key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
  name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Synthetic test only')])
  now=datetime.now(timezone.utc)
  cert=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1).not_valid_before(now-timedelta(days=1)).not_valid_after(now+timedelta(days=20)).sign(key,hashes.SHA256())
  data=pkcs12.serialize_key_and_certificates(b'test',key,cert,None,serialization.BestAvailableEncryption(b'test-password'))
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'master.secret';vault.init_key(str(path))
   with patch.dict(os.environ,{'ERP_CERT_KEY_FILE':str(path)}):
    master=vault.master()
    with base.erp.db() as c:fp=vault.provision(c,co,data,b'test-password',master)
    with base.erp.db() as c:
     row=c.execute('SELECT * FROM company_certificates WHERE company_id=?',(co,)).fetchone()
     self.assertNotEqual(row['ciphertext'],data)
     self.assertEqual(vault.open_bundle(co,row,master)[1].fingerprint(hashes.SHA256()).hex().upper(),fp)
     with self.assertRaises(InvalidTag):vault.open_bundle(other,row,master)
     with self.assertRaises(InvalidTag):vault.open_bundle(co,row,b'X'*32)
    with self.assertRaises(ValueError):
     with base.erp.db() as c:vault.provision(c,co,data,b'test-password',master)
    d=self.req(self.a,'GET',self.pa+'/billing/certificate')
    self.assertTrue(d['present']);self.assertTrue(d['renewal_warning']);self.assertNotIn('ciphertext',d)
    self.assertFalse(self.req(self.b,'GET',self.pb+'/billing/certificate')['present'])
    self.req(self.b,'GET',self.pa+'/billing/certificate',status=403)
    self.req(self.b,'DELETE',self.pa+'/billing/certificate',status=403)
    self.req(self.a,'DELETE',self.pa+'/billing/certificate')
    self.assertFalse(self.req(self.a,'GET',self.pa+'/billing/certificate')['present'])
    with base.erp.db() as c:self.assertEqual(c.execute('SELECT COUNT(*) FROM certificate_events WHERE company_id=?',(co,)).fetchone()[0],2)
