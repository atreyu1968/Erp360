"""UBL 2.5 synthetic invoice subset. No official SPFE profile or submission."""
import hashlib
from datetime import datetime
from lxml import etree as E
from fastapi import Request,Response
from facturae_lab import snapshot
from fiscal_issuance_lab import money
from fiscal_lab_pdf import qr_url

INV='urn:oasis:names:specification:ubl:schema:xsd:Invoice-2'
CBC='urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2'
CAC='urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2'
NS={'i':INV,'cbc':CBC,'cac':CAC}
PROFILE='urn:erp360:lab:ubl:1'
SELLER='ESB00000001'
BUYER='ESB00000002'

def basic(parent,name,value,**attrs):
    x=E.SubElement(parent,'{'+CBC+'}'+name,**attrs);x.text=str(value);return x
def aggregate(parent,name):return E.SubElement(parent,'{'+CAC+'}'+name)
def amount(parent,name,cents):return basic(parent,name,money(cents),currencyID='EUR')
def tax_category(parent,name,p):
    x=aggregate(parent,name);basic(x,'ID','L' if p['region']=='IGIC' else 'S');basic(x,'Percent',p['rate'])
    basic(aggregate(x,'TaxScheme'),'ID','VAT')
def party(root,tag,tax_id,label):
    p=aggregate(aggregate(root,tag),'Party')
    addr=aggregate(p,'PostalAddress')
    basic(addr,'StreetName','Domicilio ficticio de ensayo');basic(addr,'CityName','Municipio ficticio');basic(addr,'PostalZone','38000')
    basic(aggregate(addr,'Country'),'IdentificationCode','ES')
    tax=aggregate(p,'PartyTaxScheme');basic(tax,'CompanyID',tax_id);basic(aggregate(tax,'TaxScheme'),'ID','VAT')
    basic(aggregate(p,'PartyLegalEntity'),'RegistrationName',label)
def build(p):
    if p.get('environment')!='SYNTHETIC_ISSUANCE_ONLY' or p.get('kind')!='alta':raise ValueError('Solo altas de ensayo')
    base=p['base_cents'];tax=p['tax_cents'];rate=p['rate'];region=p['region']
    if region not in ('IVA','IGIC') or rate!=(7 if region=='IGIC' else 21) or type(base) is not int or not 1<=base<=100000000 or tax!=(base*rate+50)//100:raise ValueError('Importes de ensayo inconsistentes')
    total=base+tax
    root=E.Element('{'+INV+'}Invoice',nsmap={None:INV,'cbc':CBC,'cac':CAC})
    root.addprevious(E.Comment(' ERP360 LAB - NO FISCAL - NO REMITIR A SPFE '))
    basic(root,'UBLVersionID','2.5');basic(root,'CustomizationID',PROFILE)
    basic(root,'ID',p['identity']['number']);basic(root,'IssueDate',datetime.strptime(p['identity']['issued'],'%d-%m-%Y').date().isoformat())
    basic(root,'InvoiceTypeCode','380');basic(root,'Note','Documento sintético de laboratorio. NO ES FACTURA. NO REMITIR.')
    basic(root,'DocumentCurrencyCode','EUR')
    qr=aggregate(root,'AdditionalDocumentReference');basic(qr,'ID','QR');basic(qr,'UUID',qr_url(p));basic(qr,'DocumentDescription','QR de ensayo no fiscal')
    party(root,'AccountingSupplierParty',SELLER,'EMISOR FICTICIO - NO REMITIR')
    party(root,'AccountingCustomerParty',BUYER,'DESTINATARIO FICTICIO - NO REMITIR')
    basic(aggregate(root,'PaymentTerms'),'Note','Sin obligación de pago: ensayo local')
    tt=aggregate(root,'TaxTotal');amount(tt,'TaxAmount',tax)
    sub=aggregate(tt,'TaxSubtotal');amount(sub,'TaxableAmount',base);amount(sub,'TaxAmount',tax);tax_category(sub,'TaxCategory',p)
    totals=aggregate(root,'LegalMonetaryTotal')
    for name,value in [('LineExtensionAmount',base),('TaxExclusiveAmount',base),('TaxInclusiveAmount',total),('PayableAmount',total)]:amount(totals,name,value)
    line=aggregate(root,'InvoiceLine');basic(line,'ID','1');basic(line,'InvoicedQuantity','1',unitCode='C62');amount(line,'LineExtensionAmount',base)
    item=aggregate(line,'Item');basic(item,'Name','Servicio ficticio de ensayo');tax_category(item,'ClassifiedTaxCategory',p)
    prop=aggregate(item,'AdditionalItemProperty');basic(prop,'NameCode','REGI',listID='urn:aeat:names:specification:schema:lin:');basic(prop,'Value','01');basic(prop,'ValueQualifier',region)
    price=aggregate(line,'Price');amount(price,'PriceAmount',base)
    return E.tostring(root.getroottree(),encoding='UTF-8',xml_declaration=True,pretty_print=True)

def internal_check(raw,p):
    """Check selected semantic fields, not XSD or official EN16931 rules."""
    root=E.fromstring(raw,parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
    errors=[]
    if root.tag!='{'+INV+'}Invoice' or root.getroottree().docinfo.doctype:return ['XML_NO_ADMITIDO']
    def match(path,value):
        nodes=root.xpath(path,namespaces=NS)
        if len(nodes)!=1 or nodes[0].text!=str(value):errors.append(path)
    base=p['base_cents'];tax=p['tax_cents'];total=base+tax;category='L' if p['region']=='IGIC' else 'S'
    for path,value in [('cbc:UBLVersionID','2.5'),('cbc:CustomizationID',PROFILE),('cbc:ID',p['identity']['number']),('cbc:IssueDate',datetime.strptime(p['identity']['issued'],'%d-%m-%Y').date().isoformat()),('cbc:InvoiceTypeCode','380'),('cbc:DocumentCurrencyCode','EUR'),('cac:AccountingSupplierParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID',SELLER),('cac:AccountingCustomerParty/cac:Party/cac:PartyTaxScheme/cbc:CompanyID',BUYER),('cac:AdditionalDocumentReference/cbc:UUID',qr_url(p)),('cac:TaxTotal/cbc:TaxAmount',money(tax)),('cac:TaxTotal/cac:TaxSubtotal/cbc:TaxableAmount',money(base)),('cac:TaxTotal/cac:TaxSubtotal/cbc:TaxAmount',money(tax)),('cac:InvoiceLine/cbc:InvoicedQuantity','1'),('cac:InvoiceLine/cbc:LineExtensionAmount',money(base)),('cac:InvoiceLine/cac:Price/cbc:PriceAmount',money(base)),('cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:NameCode','REGI'),('cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:Value','01'),('cac:InvoiceLine/cac:Item/cac:AdditionalItemProperty/cbc:ValueQualifier',p['region'])]:match(path,value)
    for path in ('cac:TaxTotal/cac:TaxSubtotal/cac:TaxCategory','cac:InvoiceLine/cac:Item/cac:ClassifiedTaxCategory'):
        match(path+'/cbc:ID',category);match(path+'/cbc:Percent',p['rate']);match(path+'/cac:TaxScheme/cbc:ID','VAT')
    for k,n in [('LineExtensionAmount',base),('TaxExclusiveAmount',base),('TaxInclusiveAmount',total),('PayableAmount',total)]:match('cac:LegalMonetaryTotal/cbc:'+k,money(n))
    if len(root.findall('{'+CAC+'}InvoiceLine'))!=1:errors.append('NUMERO_LINEAS')
    for elem in root.xpath('//*[namespace-uri()=$ns and (local-name()="TaxAmount" or local-name()="TaxableAmount" or local-name()="LineExtensionAmount" or local-name()="TaxExclusiveAmount" or local-name()="TaxInclusiveAmount" or local-name()="PayableAmount" or local-name()="PriceAmount")]',ns=CBC):
        if elem.get('currencyID')!='EUR':errors.append('MONEDA_IMPORTE')
    return errors

def register_ubl(g):
    app=g['app']
    app.add_api_route('/api/c/{co}/billing/issuance-lab/{i}/ubl',report,methods=['GET'])
    app.add_api_route('/api/c/{co}/billing/issuance-lab/{i}/ubl/xml',download,methods=['GET'])

def report(co:int,i:int,r:Request):
    p=snapshot(co,i,r);raw=build(p);issues=internal_check(raw,p)
    return {'environment':'SYNTHETIC_ONLY','version':'2.5','profile':PROFILE,'number':p['identity']['number'],'region':p['region'],'category':'L' if p['region']=='IGIC' else 'S','regime':'01','base_cents':p['base_cents'],'tax_cents':p['tax_cents'],'total_cents':p['base_cents']+p['tax_cents'],'internal_ok':not issues,'issues':issues,'xsd_valid':None,'en16931_valid':None,'spfe_valid':None,'transmission':False,'xml_sha256':hashlib.sha256(raw).hexdigest().upper()}

def download(co:int,i:int,r:Request):
    raw=build(snapshot(co,i,r))
    return Response(raw,media_type='application/xml',headers={'Content-Disposition':f'attachment; filename="ERP360-UBL-LAB-{i}-NO-REMITIR.xml"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
