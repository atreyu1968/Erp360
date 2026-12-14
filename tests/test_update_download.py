import datetime as dt
import ssl
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

import update_center as u
import update_download as d
import update_staging as g
import test_update_store as fixtures


class DownloadTest(unittest.TestCase):
    def setUp(self):
        self.f=fixtures.UpdateStoreTest()
        self.addCleanup(self.f.doCleanups)
        self.f.setUp()
        self.f.init()
        self.parent=self.f.root/g.STAGING
        self.name=u.expected_names('1.0.0')['offline']
        self.requests=[]
        self.responses={
            '/releases/manifest.json':(200,self.f.manifest.read_bytes(),{}),
            '/releases/'+self.name:(200,self.f.data,{})}
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):
                pass
            def do_GET(self):
                owner.requests.append(self.path)
                code,data,headers=owner.responses.get(self.path,(404,b'not found',{}))
                self.send_response(code)
                if 'Content-Length' not in headers and 'Transfer-Encoding' not in headers:
                    self.send_header('Content-Length',str(len(data)))
                for k,v in headers.items():
                    self.send_header(k,v)
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (OSError,ssl.SSLError):
                    pass
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'localhost')])
        now=dt.datetime.now(dt.timezone.utc)
        cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name)
              .public_key(key.public_key()).serial_number(x509.random_serial_number())
              .not_valid_before(now-dt.timedelta(days=1)).not_valid_after(now+dt.timedelta(days=1))
              .add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost')]),critical=False)
              .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True)
              .sign(key,hashes.SHA256()))
        certfile=self.f.folder/'tls-cert.pem'
        keyfile=self.f.folder/'tls-key.pem'
        certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(certfile,keyfile)
        self.client=ssl.create_default_context(cafile=str(certfile))
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.socket=ctx.wrap_socket(self.server.socket,server_side=True)
        self.thread=threading.Thread(target=self.server.serve_forever,kwargs={'poll_interval':0.01},daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        self.url=f'https://localhost:{self.server.server_port}/releases/'

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def download(self,**kwargs):
        opts={'confirm':True,'today':self.f.today}
        opts.update(kwargs)
        with patch.object(d.ssl,'create_default_context',return_value=self.client):
            return d.download(self.f.root,self.url,'offline',**opts)

    def unchanged(self,old):
        self.assertEqual(self.f.state.read_bytes(),old)
        self.assertEqual(self.f.db.read_bytes(),self.f.original)
        if self.parent.exists():
            self.assertEqual(list(self.parent.iterdir()),[])

    def test_real_https_success_and_recheck(self):
        result=self.download()
        self.assertEqual(self.requests,['/releases/manifest.json','/releases/'+self.name])
        self.assertTrue(result['downloaded'])
        self.assertFalse(result['installation_authorized'])
        self.assertFalse(result['authenticode_verified'])
        self.assertEqual((self.parent/result['stage_id']/self.name).read_bytes(),self.f.data)
        self.assertTrue(g.recheck(self.f.root,result['stage_id'],today=self.f.today)['rechecked'])
        self.assertEqual(self.f.db.read_bytes(),self.f.original)

    def test_confirmation_and_bad_origin(self):
        with self.assertRaises(u.UpdateError):
            self.download(confirm=False)
        for url in ('http://localhost','https://user@localhost','https://localhost/a/../b',
                    'https://localhost/a%2fb','https://localhost/a?x=1','https://localhost/#a',
                    'https://localhost:0','https://localhost:65536','https://localhost//a'):
            with self.subTest(url=url),self.assertRaises(u.UpdateError):
                d.origin(url)
        self.assertEqual(self.requests,[])

    def test_untrusted_certificate_and_wrong_hostname(self):
        old=self.f.state.read_bytes()
        with self.assertRaises(ssl.SSLError):
            d.download(self.f.root,self.url,'offline',confirm=True,today=self.f.today)
        self.url=self.url.replace('localhost','127.0.0.1')
        with self.assertRaises(ssl.SSLError):
            self.download()
        self.unchanged(old)

    def test_redirect_not_followed(self):
        old=self.f.state.read_bytes()
        self.responses['/releases/manifest.json']=(302,b'x',{'Location':self.url+self.name})
        with self.assertRaises(u.UpdateError):
            self.download()
        self.assertEqual(self.requests,['/releases/manifest.json'])
        self.unchanged(old)

    def test_invalid_manifest_no_package_request(self):
        old=self.f.state.read_bytes()
        self.responses['/releases/manifest.json']=(200,b'{}',{})
        with self.assertRaises(u.UpdateError):
            self.download()
        self.assertEqual(self.requests,['/releases/manifest.json'])
        self.unchanged(old)

    def test_bad_content_headers(self):
        old=self.f.state.read_bytes()
        data=self.f.manifest.read_bytes()
        for headers in ({'Content-Encoding':'gzip'},{'Transfer-Encoding':'chunked'},
                        {'Content-Range':'bytes 0-1/2'},{'Content-Length':str(u.MAX_MANIFEST+1)}):
            with self.subTest(headers=headers):
                self.responses['/releases/manifest.json']=(200,data,headers)
                with self.assertRaises(u.UpdateError):
                    self.download()
                self.unchanged(old)
        self.assertTrue(all(path=='/releases/manifest.json' for path in self.requests))

    def test_wrong_package_length(self):
        old=self.f.state.read_bytes()
        self.responses['/releases/'+self.name]=(200,self.f.data+b'x',{})
        with self.assertRaises(u.UpdateError):
            self.download()
        self.unchanged(old)

    def test_corrupt_package(self):
        old=self.f.state.read_bytes()
        self.responses['/releases/'+self.name]=(200,b'x'*len(self.f.data),{})
        with self.assertRaises(u.UpdateError):
            self.download()
        self.unchanged(old)

    def test_truncated_package(self):
        old=self.f.state.read_bytes()
        self.responses['/releases/'+self.name]=(200,self.f.data[:-1],{'Content-Length':str(len(self.f.data))})
        with self.assertRaises(u.UpdateError):
            self.download()
        self.unchanged(old)

    def test_deadline(self):
        old=self.f.state.read_bytes()
        with patch.object(d,'TRANSFER_TIMEOUT',0):
            with self.assertRaises(u.UpdateError):
                self.download()
        self.assertEqual(self.requests,[])
        self.unchanged(old)

    def test_missing_trust_no_network(self):
        self.f.state.unlink()
        with self.assertRaises(FileNotFoundError):
            self.download()
        self.assertEqual(self.requests,[])
        self.assertFalse(self.parent.exists())


if __name__=='__main__':
    unittest.main()
