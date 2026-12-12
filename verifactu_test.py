"""VERI*FACTU hash reference implementation and isolated synthetic fixtures.
AEAT specification v0.1.2 (27 August 2024), sections 3, 5 and 6.
No production records, credentials, official XML transport or network calls.
"""
from hashlib import sha256
from xml.etree import ElementTree as ET
from fastapi import Request,Response

ALTA=('IDEmisorFactura','NumSerieFactura','FechaExpedicionFactura','TipoFactura','CuotaTotal','ImporteTotal','Huella','FechaHoraHusoGenRegistro')
ANULACION=('IDEmisorFacturaAnulada','NumSerieFacturaAnulada','FechaExpedicionFacturaAnulada','Huella','FechaHoraHusoGenRegistro')
EVENTO=('NIF','ID','IdSistemaInformatico','Version','NumeroInstalacion','NIF','TipoEvento','HuellaEvento','FechaHoraHusoGenEvento')
# Evento has two different NIF fields; deliberately not implemented by the dictionary API.
KEYS={'alta':ALTA,'anulacion':ANULACION}
EXPECTED=('3C464DAF61ACB827C65FDA19F352A4E3BDC2C640E9E9FC4CC058073F38F12F60','F7B94CFD8924EDFF273501B01EE5153E4CE8F259766F88CF6ACB8935802A2B97','177547C0D57AC74748561D054A9CEC14B4C4EA23D1BEFD6F2E69E3A388F90C68')

def input_string(kind,fields):
    keys=KEYS[kind]
    if set(fields)!=set(keys) or any(not isinstance(fields[k],str) for k in keys):
        raise ValueError('Se requieren exactamente los campos de texto XML de la huella')
    # Preserve the numeric lexical representation used in XML; do not convert to floats.
    return '&'.join(k+'='+fields[k].strip() for k in keys)

def fingerprint(kind,fields):
    return sha256(input_string(kind,fields).encode('utf-8')).hexdigest().upper()

def fixtures():
    a=dict(IDEmisorFactura='89890001K',NumSerieFactura='12345678/G33',FechaExpedicionFactura='01-01-2024',TipoFactura='F1',CuotaTotal='12.35',ImporteTotal='123.45',Huella='',FechaHoraHusoGenRegistro='2024-01-01T19:20:30+01:00')
    b={**a,'NumSerieFactura':'12345679/G34','Huella':fingerprint('alta',a),'FechaHoraHusoGenRegistro':'2024-01-01T19:20:35+01:00'}
    c=dict(IDEmisorFacturaAnulada=b['IDEmisorFactura'],NumSerieFacturaAnulada=b['NumSerieFactura'],FechaExpedicionFacturaAnulada=b['FechaExpedicionFactura'],Huella=fingerprint('alta',b),FechaHoraHusoGenRegistro='2024-01-01T19:20:40+01:00')
    return [('alta',a),('alta',b),('anulacion',c)]

def selftest():
    items=[]
    for i,((kind,fields),expected) in enumerate(zip(fixtures(),EXPECTED),1):
        actual=fingerprint(kind,fields)
        items.append(dict(case=i,kind=kind,fields=fields,hash_input=input_string(kind,fields),expected=expected,actual=actual,ok=actual==expected))
    return dict(environment='LOCAL_PUBLIC_FIXTURES_ONLY',specification='AEAT 0.1.2 / 27-08-2024',ok=all(x['ok'] for x in items),cases=items,transmission=False)

def xml_report():
    report=selftest()
    root=ET.Element('ERP360InformeEnsayo',{'entorno':'LOCAL','remitible':'NO','esquemaAEAT':'NO','resultado':'OK' if report['ok'] else 'ERROR'})
    ET.SubElement(root,'Aviso').text='Informe de vectores públicos. NO es un RegistroFactura ni una solicitud SOAP.'
    for x in report['cases']:
        node=ET.SubElement(root,'Caso',{'numero':str(x['case']),'tipo':x['kind'],'correcto':str(x['ok']).lower()})
        fields=ET.SubElement(node,'CamposDeEntrada')
        for k in KEYS[x['kind']]:ET.SubElement(fields,k).text=x['fields'][k]
        ET.SubElement(node,'CadenaEntrada').text=x['hash_input']
        ET.SubElement(node,'HuellaEsperada').text=x['expected']
        ET.SubElement(node,'HuellaCalculada').text=x['actual']
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)

def register_verifactu_test(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit')})
    app.add_api_route('/api/c/{co}/billing/verifactu-test',report,methods=['GET'])
    app.add_api_route('/api/c/{co}/billing/verifactu-test/xml',download,methods=['GET'])

def report(co:int,r:Request):
    with db() as c:permit(c,auth(c,r),co,'facturacion')
    return selftest()

def download(co:int,r:Request):
    with db() as c:permit(c,auth(c,r),co,'facturacion')
    return Response(xml_report(),media_type='application/xml',headers={'Content-Disposition':'attachment; filename="ERP360-ensayo-huella-NO-REMITIR.xml"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
