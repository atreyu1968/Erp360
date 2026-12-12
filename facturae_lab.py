"""Facturae 3.2.2 unsigned synthetic export; no commercial or tax issuance."""
import hashlib,json,os
from datetime import datetime
from pathlib import Path
from lxml import etree as E
from fastapi import Request,Response,HTTPException
from fiscal_issuance_lab import access,check,money
from fiscal_lab_pdf import archive_check

NS='http://www.facturae.gob.es/formato/Versiones/Facturaev3_2_2.xml'
DS='http://www.w3.org/2000/09/xmldsig#'
XSD='http://www.w3.org/2001/XMLSchema'
SCHEMAS={'Facturaev3_2_2.xml':NS,'xmldsig-core-schema.xsd':DS}
DIR3=(('01','LAB000001','Oficina contable ficticia'),('02','LAB000002','Órgano gestor ficticio'),('03','LAB000003','Unidad tramitadora ficticia'))

def node(parent,name,text=None):
    e=E.SubElement(parent,name)
    if text is not None:e.text=str(text)
    return e

def fields(parent,items):
    for k,v in items:node(parent,k,v)

def amount(parent,name,cents):
    node(node(parent,name),'TotalAmount',money(cents))

def address(parent):
    fields(node(parent,'AddressInSpain'),[('Address','Domicilio ficticio de ensayo'),('PostCode','38000'),('Town','Municipio ficticio'),('Province','Santa Cruz de Tenerife'),('CountryCode','ESP')])

def party(parent,tag,nif,name,public=False):
    p=node(parent,tag)
    fields(node(p,'TaxIdentification'),[('PersonTypeCode','J'),('ResidenceTypeCode','R'),('TaxIdentificationNumber',nif)])
    if public:
        centres=node(p,'AdministrativeCentres')
        for role,code,label in DIR3:
            c=node(centres,'AdministrativeCentre')
            fields(c,[('CentreCode',code),('RoleTypeCode',role),('Name',label)])
            address(c)
    legal=node(p,'LegalEntity');node(legal,'CorporateName',name);address(legal)

def taxes(parent,p):
    t=node(node(parent,'TaxesOutputs'),'Tax')
    fields(t,[('TaxTypeCode','03' if p['region']=='IGIC' else '01'),('TaxRate',f"{p['rate']}.00")])
    amount(t,'TaxableBase',p['base_cents']);amount(t,'TaxAmount',p['tax_cents'])

def build(p,public=False):
    if p.get('environment')!='SYNTHETIC_ISSUANCE_ONLY' or p.get('kind')!='alta':raise ValueError('Solo altas sintéticas')
    base=p['base_cents'];tax=p['tax_cents'];total=base+tax
    root=E.Element('{'+NS+'}Facturae',nsmap={'fe':NS,'ds':DS})
    root.addprevious(E.Comment(' ERP360 LAB - NO FISCAL - SIN FIRMA - NO PRESENTAR '))
    h=node(root,'FileHeader')
    fields(h,[('SchemaVersion','3.2.2'),('Modality','I'),('InvoiceIssuerType','EM')])
    batch=node(h,'Batch')
    fields(batch,[('BatchIdentifier','LAB-'+p['identity']['number']),('InvoicesCount','1')])
    for name in ('TotalInvoicesAmount','TotalOutstandingAmount','TotalExecutableAmount'):amount(batch,name,total)
    node(batch,'InvoiceCurrencyCode','EUR')
    parties=node(root,'Parties')
    party(parties,'SellerParty','B00000001','EMISOR FICTICIO - NO PRESENTAR')
    party(parties,'BuyerParty','B00000002','ENTIDAD FICTICIA - NO PRESENTAR',public)
    inv=node(node(root,'Invoices'),'Invoice')
    header=node(inv,'InvoiceHeader')
    fields(header,[('InvoiceNumber',p['identity']['number']),('InvoiceDocumentType','FC'),('InvoiceClass','OO')])
    data=node(inv,'InvoiceIssueData')
    fields(data,[('IssueDate',datetime.strptime(p['identity']['issued'],'%d-%m-%Y').date().isoformat()),('InvoiceCurrencyCode','EUR'),('TaxCurrencyCode','EUR'),('LanguageName','es')])
    taxes(inv,p)
    totals=node(inv,'InvoiceTotals')
    fields(totals,[(k,money(v)) for k,v in [('TotalGrossAmount',base),('TotalGeneralDiscounts',0),('TotalGeneralSurcharges',0),('TotalGrossAmountBeforeTaxes',base),('TotalTaxOutputs',tax),('TotalTaxesWithheld',0),('InvoiceTotal',total),('TotalOutstandingAmount',total),('TotalExecutableAmount',total)]])
    line=node(node(inv,'Items'),'InvoiceLine')
    fields(line,[('ItemDescription','Servicio ficticio - NO PRESENTAR'),('Quantity','1'),('UnitOfMeasure','01'),('UnitPriceWithoutTax',money(base)),('TotalCost',money(base)),('GrossAmount',money(base))])
    taxes(line,p)
    return E.tostring(root.getroottree(),encoding='UTF-8',xml_declaration=True,pretty_print=True)

def validate(directory,data):
    directory=Path(directory);missing=[k for k in SCHEMAS if not (directory/k).is_file()];hashes={}
    if missing:return {'status':'missing','valid':None,'missing':missing,'errors':[],'sha256':hashes}
    try:
        blobs={}
        for name,namespace in SCHEMAS.items():
            with (directory/name).open('rb') as f:raw=f.read(2_000_001)
            if len(raw)>2_000_000:raise ValueError('Esquema demasiado grande')
            x=E.fromstring(raw,parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False))
            if x.getroottree().docinfo.doctype or x.tag!='{'+XSD+'}schema' or x.get('targetNamespace')!=namespace:raise ValueError('Esquema inesperado: '+name)
            for imp in x.xpath('//*[local-name()="import" or local-name()="include" or local-name()="redefine"]'):
                loc=imp.get('schemaLocation','')
                if loc not in ('xmldsig-core-schema.xsd','http://www.w3.org/TR/xmldsig-core/xmldsig-core-schema.xsd','https://www.w3.org/TR/xmldsig-core/xmldsig-core-schema.xsd'):raise ValueError('Dependencia no autorizada')
            blobs[name]=raw;hashes[name]=hashlib.sha256(raw).hexdigest()
        class Local(E.Resolver):
            def resolve(self,url,pubid,context):
                n=url.rsplit('/',1)[-1]
                if n not in blobs:raise OSError('Dependencia no autorizada')
                return self.resolve_string(blobs[n],context,base_url=n)
        parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False);parser.resolvers.add(Local())
        schema=E.XMLSchema(E.fromstring(blobs['Facturaev3_2_2.xml'],parser=parser,base_url='Facturaev3_2_2.xml'))
        valid=schema.validate(E.fromstring(data,parser=E.XMLParser(resolve_entities=False,no_network=True,load_dtd=False)))
        return {'status':'validated','valid':valid,'missing':[],'errors':[str(e.message)[:500] for e in schema.error_log][:30],'sha256':hashes}
    except (OSError,ValueError,E.LxmlError) as ex:return {'status':'error','valid':None,'missing':[],'errors':[str(ex)[:500]],'sha256':hashes}

def register_facturae(g):
    globals().update({k:g[k] for k in ('app','db','one')})
    app.add_api_route('/api/c/{co}/billing/issuance-lab/{i}/facturae',report,methods=['GET'])
    app.add_api_route('/api/c/{co}/billing/issuance-lab/{i}/facturae/xml',download,methods=['GET'])

def snapshot(co,i,r):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        row=one(c,"SELECT * FROM fiscal_lab_issues WHERE company_id=? AND id=? AND kind='alta'",(co,i))
        if not check(c,co)['ok'] or archive_check(c,co):raise HTTPException(409,'Expediente de ensayo inconsistente')
        if c.execute('SELECT 1 FROM fiscal_lab_issues WHERE company_id=? AND original_id=?',(co,i)).fetchone():raise HTTPException(409,'Alta anulada: no se genera Facturae')
        return json.loads(row['payload'])

def report(co:int,i:int,r:Request,public:bool=False):
    p=snapshot(co,i,r);data=build(p,public)
    v=validate(os.environ.get('ERP_FACTURAE_XSD_DIR',str(Path(__file__).parent/'facturae_xsd')),data)
    return {**v,'environment':'SYNTHETIC_ONLY','format':'3.2.2','signed':False,'transmission':False,'schema_origin_verified':False,'number':p['identity']['number'],'total_cents':p['base_cents']+p['tax_cents'],'region':p['region'],'dir3':[{'role':a,'code':b,'label':c} for a,b,c in DIR3] if public else [],'xml_sha256':hashlib.sha256(data).hexdigest().upper()}

def download(co:int,i:int,r:Request,public:bool=False):
    data=build(snapshot(co,i,r),public)
    return Response(data,media_type='application/xml',headers={'Content-Disposition':f'attachment; filename="ERP360-Facturae-LAB-{i}-SIN-FIRMA-NO-PRESENTAR.xml"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
