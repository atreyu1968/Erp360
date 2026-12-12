"""XAdES laboratory: self-signed ephemeral keys and explicit NON-OFFICIAL policy.
No real certificate, no signature of received invoices, no FACe submission.
"""
import base64,hashlib
from datetime import datetime,timedelta,timezone
from lxml import etree as E
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from signxml import DigestAlgorithm,SignatureMethod,methods
from signxml.xades import XAdESSigner,XAdESVerifier,XAdESSignaturePolicy,XAdESSignatureConfiguration
from fastapi import Request,Response,HTTPException
from facturae_lab import build,snapshot,NS,DS
from signxml.exceptions import InvalidInput,InvalidSignature

POLICY_BYTES=b'ERP360 SYNTHETIC LAB ONLY; NOT FACTURAE OFFICIAL SIGNATURE POLICY; NO SUBMISSION'
POLICY=XAdESSignaturePolicy(Identifier='urn:erp360:lab:signature-policy:1',Description='Política ficticia de laboratorio - NO OFICIAL',DigestMethod=DigestAlgorithm.SHA256,DigestValue=base64.b64encode(hashlib.sha256(POLICY_BYTES).digest()).decode('ascii'))
CONFIG=XAdESSignatureConfiguration(location='./',expect_references=3,signature_methods=frozenset({SignatureMethod.RSA_SHA256}),digest_algorithms=frozenset({DigestAlgorithm.SHA256}))

def generate_certificate():
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(NameOID.COUNTRY_NAME,'ES'),x509.NameAttribute(NameOID.ORGANIZATION_NAME,'ERP360 LAB'),x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME,'NO PRESENTAR'),x509.NameAttribute(NameOID.COMMON_NAME,'Certificado sintetico de ensayo')])
    t=datetime.now(timezone.utc)
    cert=x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(t-timedelta(minutes=5)).not_valid_after(t+timedelta(days=1)).add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True).add_extension(x509.KeyUsage(digital_signature=True,content_commitment=True,key_encipherment=False,data_encipherment=False,key_agreement=False,key_cert_sign=False,crl_sign=False,encipher_only=False,decipher_only=False),critical=True).sign(key,hashes.SHA256())
    return key,cert

def parse(raw):
    root=E.fromstring(raw,parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
    if root.getroottree().docinfo.doctype or root.tag!='{'+NS+'}Facturae':raise ValueError('Documento no admitido')
    return root

def business_bytes(root):
    # Compare business XML semantically after removal of only the single enveloped signature.
    copy=E.fromstring(E.tostring(root))
    signatures=copy.findall('{'+DS+'}Signature')
    if len(signatures)>1:raise ValueError('Firma ambigua')
    for s in signatures:copy.remove(s)
    E.cleanup_namespaces(copy)
    return E.tostring(copy,method='c14n',exclusive=True,with_comments=False)

def verify_lab(raw,cert,original):
    root=parse(raw);signatures=root.findall('{'+DS+'}Signature')
    if len(signatures)!=1 or len(root.findall('.//{'+DS+'}Signature'))!=1:raise ValueError('Se requiere una sola firma envolvente')
    refs=signatures[0].findall('{'+DS+'}SignedInfo/{'+DS+'}Reference')
    if len(refs)!=3 or sum(x.get('URI')=='' for x in refs)!=1:raise ValueError('Referencias de firma inesperadas')
    if any(not (x.get('URI','')=='' or x.get('URI','').startswith('#')) for x in refs):raise ValueError('Referencia externa prohibida')
    results=XAdESVerifier().verify(root,x509_cert=cert,expect_config=CONFIG,expect_signature_policy=POLICY)
    docs=[x.signed_xml for x in results if x.signed_xml is not None and x.signed_xml.tag=='{'+NS+'}Facturae']
    if len(docs)!=1 or business_bytes(docs[0])!=business_bytes(parse(original)):raise ValueError('Contenido firmado diferente al original')
    return True

def sign_lab(original):
    root=parse(original)
    if root.findall('.//{'+DS+'}Signature'):raise ValueError('Documento ya firmado')
    key,cert=generate_certificate()
    signer=XAdESSigner(method=methods.enveloped,signature_algorithm='rsa-sha256',digest_algorithm='sha256',signature_policy=POLICY,claimed_roles=['supplier'],c14n_algorithm='http://www.w3.org/TR/2001/REC-xml-c14n-20010315')
    signed=signer.sign(root,key=key,cert=cert.public_bytes(serialization.Encoding.PEM))
    raw=E.tostring(signed,encoding='UTF-8',xml_declaration=True,pretty_print=False)
    verify_lab(raw,cert,original)
    return raw,cert

def register_signing(g):
    globals().update({k:g[k] for k in ('app',)})
    app.add_api_route('/api/c/{co}/billing/issuance-lab/{i}/facturae/sign-lab',download,methods=['POST'])

def download(co:int,i:int,r:Request,public:bool=False):
    original=build(snapshot(co,i,r),public)
    try:raw,cert=sign_lab(original)
    except (ValueError,InvalidInput,InvalidSignature,E.LxmlError):raise HTTPException(422,'No se pudo completar la firma criptográfica de ensayo')
    return Response(raw,media_type='application/octet-stream',headers={'Content-Disposition':f'attachment; filename="ERP360-Facturae-LAB-{i}-FIRMA-FICTICIA-NO-PRESENTAR.xsig"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff','X-ERP-LAB-Signature':'verified-local-ephemeral','X-ERP-LAB-Cert-SHA256':cert.fingerprint(hashes.SHA256()).hex().upper()})
