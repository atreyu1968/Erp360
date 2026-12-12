"""Offline AEAT-shaped XML fixtures; no network, real taxpayer data or issuance."""
import argparse,hashlib,os,json
from pathlib import Path
from lxml import etree as E
from fastapi import Request,Response
from verifactu_test import fingerprint

BASE='https://www2.agenciatributaria.gob.es/static_files/common/internet/dep/aplicaciones/es/aeat/tike/cont/ws/'
LR=BASE+'SuministroLR.xsd'
SI=BASE+'SuministroInformacion.xsd'
DS='http://www.w3.org/2000/09/xmldsig#'
SOAP='http://schemas.xmlsoap.org/soap/envelope/'
XSD='http://www.w3.org/2001/XMLSchema'
SCHEMAS={'SuministroLR.xsd':LR,'SuministroInformacion.xsd':SI,'xmldsig-core-schema.xsd':DS}
# Deliberately invalid tax IDs: fixtures cannot be used as actual taxpayer records.
ISSUER='00000000X'
CUSTOMER='00000000Y'
MAKER='00000000Z'

def node(parent,name,text=None,ns=SI):
    x=E.SubElement(parent,'{'+ns+'}'+name)
    if text is not None:x.text=str(text)
    return x

def fields(parent,items):
    for k,v in items:node(parent,k,v)

def system(parent):
    s=node(parent,'SistemaInformatico')
    fields(s,[('NombreRazon','FABRICANTE FICTICIO - NO REMITIR'),('NIF',MAKER),('NombreSistemaInformatico','ERP360 LAB'),('IdSistemaInformatico','ZZ'),('Version','0.5.0-alpha.9.1'),('NumeroInstalacion','LAB-001'),('TipoUsoPosibleSoloVerifactu','S'),('TipoUsoPosibleMultiOT','S'),('IndicadorMultiplesOT','N')])

def build_payload():
    root=E.Element('{'+LR+'}RegFactuSistemaFacturacion',nsmap={'sum':LR,'sum1':SI})
    root.addprevious(E.Comment(' ERP360 ENSAYO LOCAL - DATOS FICTICIOS - NO REMITIR '))
    h=node(root,'Cabecera',ns=LR);o=node(h,'ObligadoEmision')
    fields(o,[('NombreRazon','EMISOR FICTICIO - NO REMITIR'),('NIF',ISSUER)])
    previous=None
    for i,kind in enumerate(('alta','alta','anulacion'),1):
        parent=node(root,'RegistroFactura',ns=LR)
        r=node(parent,'RegistroAlta' if kind=='alta' else 'RegistroAnulacion')
        node(r,'IDVersion','1.0')
        ident=node(r,'IDFactura')
        number='LAB-0001' if i==1 else 'LAB-0002'
        day='01-01-2024';stamp=f'2024-01-01T19:20:{30+i:02d}+00:00'
        common={'IDEmisorFactura':ISSUER,'NumSerieFactura':number,'FechaExpedicionFactura':day}
        if kind=='alta':
            fields(ident,common.items())
            node(r,'NombreRazonEmisor','EMISOR FICTICIO - NO REMITIR')
            node(r,'TipoFactura','F1');node(r,'DescripcionOperacion','Ensayo local con datos ficticios')
            dest=node(node(r,'Destinatarios'),'IDDestinatario')
            fields(dest,[('NombreRazon','CLIENTE FICTICIO'),('NIF',CUSTOMER)])
            d=node(node(r,'Desglose'),'DetalleDesglose')
            fields(d,[('Impuesto','01'),('ClaveRegimen','01'),('CalificacionOperacion','S1'),('TipoImpositivo','21'),('BaseImponibleOimporteNoSujeto','100.00'),('CuotaRepercutida','21.00')])
            fields(r,[('CuotaTotal','21.00'),('ImporteTotal','121.00')])
            data={**common,'TipoFactura':'F1','CuotaTotal':'21.00','ImporteTotal':'121.00'}
        else:
            data={k+'Anulada':v for k,v in common.items()}
            fields(ident,data.items())
        chain=node(r,'Encadenamiento')
        if previous is None:node(chain,'PrimerRegistro','S')
        else:fields(node(chain,'RegistroAnterior'),previous.items())
        system(r)
        node(r,'FechaHoraHusoGenRegistro',stamp);node(r,'TipoHuella','01')
        data.update(Huella=previous['Huella'] if previous else '',FechaHoraHusoGenRegistro=stamp)
        digest=fingerprint(kind,data);node(r,'Huella',digest)
        previous={**common,'Huella':digest}
    return root

def payload_bytes():
    return E.tostring(build_payload().getroottree(),encoding='UTF-8',xml_declaration=True,pretty_print=True)

def soap_bytes():
    root=E.Element('{'+SOAP+'}Envelope',nsmap={'soapenv':SOAP})
    root.addprevious(E.Comment(' ENSAYO LOCAL - NO REMITIR '))
    node(root,'Header',ns=SOAP)
    node(root,'Body',ns=SOAP).append(build_payload())
    return E.tostring(root.getroottree(),encoding='UTF-8',xml_declaration=True,pretty_print=True)

def schema_report(directory,payload=None):
    """Use only the three locally provisioned schema files; deny all other imports."""
    folder=Path(directory)
    absent=[n for n in SCHEMAS if not (folder/n).is_file()]
    if absent:return {'status':'missing','valid':None,'missing':absent,'errors':[],'sha256':{}}
    hashes={}
    try:
        blobs={}
        for name,namespace in SCHEMAS.items():
            path=folder/name
            with path.open('rb') as stream:data=stream.read(2_000_001)
            if len(data)>2_000_000:raise ValueError('XSD demasiado grande')
            root=E.fromstring(data,parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
            if root.getroottree().docinfo.doctype or root.tag!='{'+XSD+'}schema' or root.get('targetNamespace')!=namespace:raise ValueError('XSD o espacio de nombres inesperado: '+name)
            for imp in root.xpath('//*[local-name()="import" or local-name()="include" or local-name()="redefine"]'):
                loc=imp.get('schemaLocation','')
                if loc not in SCHEMAS and loc not in ('http://www.w3.org/TR/xmldsig-core/xmldsig-core-schema.xsd','https://www.w3.org/TR/xmldsig-core/xmldsig-core-schema.xsd'):raise ValueError('Dependencia XSD no autorizada')
            blobs[name]=data;hashes[name]=hashlib.sha256(data).hexdigest()
        class Local(E.Resolver):
            def resolve(self,url,pubid,context):
                name=url.rsplit('/',1)[-1]
                if name not in blobs:raise OSError('Dependencia no autorizada')
                return self.resolve_string(blobs[name],context,base_url=name)
        parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False)
        parser.resolvers.add(Local())
        schema=E.XMLSchema(E.fromstring(blobs['SuministroLR.xsd'],parser=parser,base_url='SuministroLR.xsd'))
        root=E.fromstring(payload if payload is not None else payload_bytes(),parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
        valid=schema.validate(root)
        return {'status':'validated','valid':valid,'missing':[],'errors':[str(e.message)[:500] for e in schema.error_log][:30],'sha256':hashes}
    except (OSError,ValueError,E.LxmlError) as ex:return {'status':'error','valid':None,'missing':[],'errors':[str(ex)[:500]],'sha256':hashes}

def report_data(directory):
    d=schema_report(directory)
    return {**d,'environment':'LOCAL_SYNTHETIC_ONLY','transmission':False,'records':3,'schema_origin_verified':False}

def register_vf_xml(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit')})
    app.add_api_route('/api/c/{co}/billing/verifactu-xml',report,methods=['GET'])
    app.add_api_route('/api/c/{co}/billing/verifactu-xml/download',download,methods=['GET'])

def report(co:int,r:Request):
    with db() as c:permit(c,auth(c,r),co,'facturacion')
    return report_data(os.environ.get('ERP_VF_XSD_DIR',str(Path(__file__).parent/'aeat_xsd')))

def download(co:int,r:Request,soap:bool=False):
    with db() as c:permit(c,auth(c,r),co,'facturacion')
    return Response(soap_bytes() if soap else payload_bytes(),media_type='application/xml',headers={'Content-Disposition':'attachment; filename="ERP360-LAB-NO-REMITIR.xml"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--schemas',required=True);a=p.parse_args()
    result=report_data(a.schemas);print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(0 if result['valid'] is True else 1)
