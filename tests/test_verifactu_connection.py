import tempfile,unittest,ssl
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch,MagicMock
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
import test_v03 as base
import verifactu_connection as transport

class TLSProbe(unittest.TestCase):
 def test_context_and_cleanup(self):
  key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
  name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Local test')])
  now=datetime.now(timezone.utc)
  cert=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1).not_valid_before(now-timedelta(days=1)).not_valid_after(now+timedelta(days=1)).sign(key,hashes.SHA256())
  with tempfile.TemporaryDirectory() as tmp:
   ctx=transport.make_context((key,cert,[]),tmp)
   self.assertEqual(list(Path(tmp).iterdir()),[])
   self.assertTrue(ctx.check_hostname)
   self.assertEqual(ctx.verify_mode,ssl.CERT_REQUIRED)
   self.assertEqual(ctx.minimum_version,ssl.TLSVersion.TLSv1_2)
 def test_only_preprod_no_payload(self):
  with patch.object(transport,'make_context') as ctx,patch.object(transport.socket,'create_connection') as connect:
   with self.assertRaises(ValueError):transport.probe(None,'production',None)
   connect.assert_not_called();ctx.assert_not_called()
   channel=ctx.return_value.wrap_socket.return_value.__enter__.return_value
   channel.version.return_value='TLSv1.3';channel.cipher.return_value=('TLS_AES_256_GCM_SHA384',None,None)
   result=transport.probe(None,'sello',None)
   connect.assert_called_once_with(('prewww10.aeat.es',443),timeout=10)
   self.assertEqual(ctx.return_value.wrap_socket.call_args.kwargs['server_hostname'],'prewww10.aeat.es')
   channel.send.assert_not_called();channel.sendall.assert_not_called();channel.write.assert_not_called()
   self.assertFalse(result['soap_transmission']);self.assertIsNone(result['client_identity_accepted'])

class ConnectionAPI(base.V03):
 def test_diagnostics_offline(self):
  with patch.object(transport.socket,'create_connection') as connect:
   d=self.req(self.a,'GET',self.pa+'/billing/verifactu-connection')
   self.assertEqual(d['local_certificate'],'not_ready');self.assertFalse(d['production_enabled']);self.assertFalse(d['network_test'])
   self.req(self.b,'GET',self.pa+'/billing/verifactu-connection',status=403)
   connect.assert_not_called()
