"""Local QR laboratory, AEAT QR specification v0.5.0 (10 Dec 2025).
Never issues invoices, never transmits data; only fixed fictional fixtures.
"""
import io,re
from datetime import date
from urllib.parse import urlencode,quote_plus,parse_qs,urlsplit
import qrcode
from qrcode.constants import ERROR_CORRECT_M
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from fastapi import Request,Response

PRE='https://prewww2.aeat.es/wlpl/TIKE-CONT/ValidarQR'
# Deliberately invalid control letter, never accept live company identifiers.
NIF='00000000X'
SIZE_MM=35
QUIET_MM=6

def test_url(series,issued,total_cents):
    if not isinstance(series,str) or not re.fullmatch(r'[ -~]{1,60}',series) or not series.strip():
        raise ValueError('Serie ASCII de 1 a 60 caracteres')
    if type(issued) is not date or type(total_cents) is not int or abs(total_cents)>99_999_999_999_999:
        raise ValueError('Fecha o importe no válido')
    units,cents=divmod(abs(total_cents),100)
    total=('-' if total_cents<0 else '')+f'{units}.{cents:02d}'
    return PRE+'?'+urlencode([('nif',NIF),('numserie',series),('fecha',issued.strftime('%d-%m-%Y')),('importe',total)],quote_via=quote_plus,encoding='utf-8')

def fixture():
    # EUR 121.00, before withholding. Test reserved characters and negative values separately.
    return test_url('LAB-2026/001 & A',date(2026,1,1),12100)

def matrix(url):
    q=qrcode.QRCode(error_correction=ERROR_CORRECT_M,box_size=10,border=0)
    q.add_data(url);q.make(fit=True)
    return q.get_matrix()

def png_bytes():
    from PIL import Image,ImageDraw
    m=matrix(fixture());n=len(m);box=12
    border=max(4, (QUIET_MM*n+SIZE_MM-1)//SIZE_MM)
    im=Image.new('RGB',((n+2*border)*box,)*2,'white');draw=ImageDraw.Draw(im)
    for y,row in enumerate(m):
        for x,v in enumerate(row):
            if v:draw.rectangle(((x+border)*box,(y+border)*box,(x+border+1)*box-1,(y+border+1)*box-1),fill='black')
    out=io.BytesIO();im.save(out,format='PNG');return out.getvalue()

def pdf_bytes():
    out=io.BytesIO();c=canvas.Canvas(out,pagesize=A4)
    c.setTitle('ERP360 - QR de ensayo no fiscal');w,h=A4
    c.setFillColorRGB(.09,.14,.25);c.rect(0,h-34*mm,w,34*mm,fill=1,stroke=0)
    c.setFillColorRGB(1,1,1);c.setFont('Helvetica-Bold',19);c.drawString(18*mm,h-15*mm,'ERP360 | Laboratorio QR')
    c.setFont('Helvetica',10);c.drawString(18*mm,h-23*mm,'ENSAYO LOCAL - NO ES UNA FACTURA')
    x=(w-SIZE_MM*mm)/2;y=h-90*mm
    c.setFillColorRGB(0,0,0);c.setFont('Helvetica-Bold',11);c.drawCentredString(w/2,y+(SIZE_MM+QUIET_MM+4)*mm,'QR de ensayo (no tributario)')
    c.setFillColorRGB(1,1,1);c.rect(x-QUIET_MM*mm,y-QUIET_MM*mm,(SIZE_MM+2*QUIET_MM)*mm,(SIZE_MM+2*QUIET_MM)*mm,fill=1,stroke=0)
    c.setFillColorRGB(0,0,0);m=matrix(fixture());step=SIZE_MM*mm/len(m)
    for r,row in enumerate(m):
        for k,v in enumerate(row):
            if v:c.rect(x+k*step,y+(len(m)-r-1)*step,step,step,fill=1,stroke=0)
    c.setFont('Helvetica-Bold',10);c.drawCentredString(w/2,y-(QUIET_MM+5)*mm,'NO REMITIR - IDENTIDAD FICTICIA')
    c.setFont('Helvetica',11)
    lines=['NIF ficticio: '+NIF,'Serie: LAB-2026/001 & A','Fecha: 01-01-2026','Importe total: 121,00 EUR','QR: 35 x 35 mm | Correccion M | Margen blanco: 6 mm','El QR apunta exclusivamente al entorno de pruebas de AEAT.','ERP360 no ha realizado ninguna consulta ni remision.','Este documento no acredita una factura emitida ni verificable.']
    for i,line in enumerate(lines):c.drawString(18*mm,y-(26+i*7)*mm,line)
    c.setStrokeColorRGB(.8,.83,.88);c.line(18*mm,22*mm,w-18*mm,22*mm)
    c.setFont('Helvetica',9);c.drawString(18*mm,15*mm,'ERP360 - Hoja de comprobacion tecnica')
    c.showPage();c.save();return out.getvalue()

def report_data():
    url=fixture();return dict(environment='LOCAL_QR_LAB',url=url,parameters={k:v[0] for k,v in parse_qs(urlsplit(url).query).items()},size_mm=SIZE_MM,quiet_mm=QUIET_MM,error_correction='M',modules=len(matrix(url)),transmission=False,invoice=False,specification='AEAT 0.5.0 / 10-12-2025')

def register_qr(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit')})
    for path,fn in [('verifactu-qr',report),('verifactu-qr/png',png),('verifactu-qr/pdf',pdf)]:
        app.add_api_route('/api/c/{co}/billing/'+path,fn,methods=['GET'])

def check(co,r):
    with db() as c:permit(c,auth(c,r),co,'facturacion')

def report(co:int,r:Request):
    check(co,r);return report_data()

def attachment(data,kind,ext):
    return Response(data,media_type=kind,headers={'Content-Disposition':f'attachment; filename="ERP360-QR-ENSAYO-NO-FISCAL.{ext}"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})

def png(co:int,r:Request):
    check(co,r);return attachment(png_bytes(),'image/png','png')

def pdf(co:int,r:Request):
    check(co,r);return attachment(pdf_bytes(),'application/pdf','pdf')
