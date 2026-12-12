"""Reproducible, non-fiscal PDF proofs of immutable synthetic issuance records."""
import io,json
from datetime import datetime
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor,white,black
from fastapi import Request,Response,HTTPException
from fiscal_issuance_lab import access,check
from verifactu_qr import test_url,matrix,SIZE_MM,QUIET_MM,NIF

def register_lab_pdf(g):
    globals().update({k:g[k] for k in ('app','db','one')})
    app.add_api_route('/api/c/{co}/billing/issuance-lab/{i}/pdf',download,methods=['GET'])

def euro(n):
    whole,cents=divmod(n,100)
    return f'{whole:,}'.replace(',','.')+f',{cents:02d} EUR'

def qr_url(p):
    if p['kind']!='alta':return None
    return test_url(p['identity']['number'],datetime.strptime(p['identity']['issued'],'%d-%m-%Y').date(),p['base_cents']+p['tax_cents'])

def draw_qr(c,url,x,y):
    side=SIZE_MM*mm;quiet=QUIET_MM*mm
    c.setFillColor(white);c.rect(x-quiet,y-quiet,side+2*quiet,side+2*quiet,fill=1,stroke=0)
    c.setFillColor(black);m=matrix(url);step=side/len(m)
    path=c.beginPath()
    for r,row in enumerate(m):
        for k,v in enumerate(row):
            if v:path.rect(x+k*step,y+(len(m)-r-1)*step,step,step)
    c.drawPath(path,stroke=0,fill=1)

def render(p,h,seq,xml_hash):
    if p.get('environment')!='SYNTHETIC_ISSUANCE_ONLY' or p.get('kind') not in ('alta','anulacion'):raise ValueError('Registro ajeno al laboratorio')
    out=io.BytesIO()
    c=canvas.Canvas(out,pagesize=A4,invariant=1,pageCompression=1)
    w,height=A4
    navy=HexColor('#17233C');accent=HexColor('#6259E8');muted=HexColor('#53627B');pale=HexColor('#F2F5FA')
    L=18*mm;R=w-L
    def text(x,y,value,size=10,bold=False,color=navy):
        c.setFillColor(color);c.setFont('Helvetica-Bold' if bold else 'Helvetica',size);c.drawString(x,y,value)
    def right(x,y,value,size=10,bold=False,color=navy):
        c.setFillColor(color);c.setFont('Helvetica-Bold' if bold else 'Helvetica',size);c.drawRightString(x,y,value)
    def hashes(y,label,value):
        text(L,y,label,9,True,muted)
        for k in range(0,len(value),32):text(L,y-(12+12*(k//32)),value[k:k+32],9,False)
    c.setTitle('ERP360 - registro de ensayo NO FISCAL');c.setAuthor('ERP360 LAB')
    c.setFillColor(navy);c.rect(0,height-32*mm,w,32*mm,fill=1,stroke=0)
    c.setFillColor(accent);c.rect(0,height-33*mm,w,mm,fill=1,stroke=0)
    text(L,height-13*mm,'ERP360 | Emisión de ensayo',19,True,white)
    text(L,height-23*mm,'NO ES UNA FACTURA - SIN EFECTOS FISCALES',11,True,white)
    top=height-45*mm
    alta=p['kind']=='alta'
    text(L,top,'ALTA SINTÉTICA' if alta else 'JUSTIFICANTE DE ANULACIÓN SINTÉTICA',14,True)
    text(L,top-8*mm,p['identity']['number'],14,True,accent)
    text(L,top-16*mm,'Fecha de expedición LAB: '+p['identity']['issued'])
    text(L,top-22*mm,'Registro UTC: '+p['created'],9)
    text(L,top-28*mm,'Secuencia de registro: '+str(seq),9)
    c.setFillColor(pale);c.rect(L,top-62*mm,R-L,26*mm,fill=1,stroke=0)
    text(L+4*mm,top-43*mm,'EMISOR FICTICIO',9,True,muted)
    text(L+4*mm,top-50*mm,'NIF de ensayo: '+NIF,11,True)
    text(L+4*mm,top-56*mm,'Identidad inválida; no representa a una empresa.',9)
    if alta:
        text(L+90*mm,top-43*mm,'DESTINATARIO FICTICIO',9,True,muted)
        text(L+90*mm,top-50*mm,'NIF de ensayo: 00000000Y',11,True)
    y=top-76*mm
    if alta:
        c.setFillColor(navy);c.rect(L,y-8*mm,R-L,9*mm,fill=1,stroke=0)
        text(L+3*mm,y-5*mm,'Concepto',10,True,white)
        right(R-3*mm,y-5*mm,'Base imponible',10,True,white)
        text(L+3*mm,y-16*mm,'Servicio ficticio de ensayo')
        right(R-3*mm,y-16*mm,euro(p['base_cents']))
        right(R-3*mm,y-25*mm,euro(p['tax_cents']),11,True)
        text(L+3*mm,y-25*mm,p['region']+' '+str(p['rate'])+' % (ilustrativo)')
        c.setFillColor(pale);c.rect(L,y-40*mm,R-L,11*mm,fill=1,stroke=0)
        text(L+3*mm,y-36*mm,'TOTAL DE ENSAYO',12,True)
        right(R-3*mm,y-36*mm,euro(p['base_cents']+p['tax_cents']),14,True)
        qr_y=y-91*mm
        draw_qr(c,qr_url(p),R-QUIET_MM*mm-SIZE_MM*mm,qr_y)
        right(R,qr_y-10*mm,'QR de ensayo - NO REMITIR',9,True)
        text(L,y-53*mm,'QR: 35 mm | Corrección M',9,True)
        text(L,y-60*mm,'Apunta al portal de pruebas de la AEAT.',9)
        text(L,y-67*mm,'No se ha efectuado ningún cotejo.',9)
    else:
        text(L,y,'Alta original (ID de laboratorio): '+str(p['original_id']),11,True)
        reasons={'error_simulado':'Error simulado','duplicidad_simulada':'Duplicidad simulada','prueba_anulacion':'Prueba de anulación'}
        text(L,y-8*mm,'Motivo: '+reasons.get(p['reason'],'Motivo de ensayo'))
        text(L,y-17*mm,'El alta original se conserva. No hay devolución ni asiento contable.',10)
        text(L,y-25*mm,'Este justificante no incorpora QR de factura.',10)
    bottom=45*mm
    hashes(bottom+20*mm,'Huella del registro (SHA-256)',h)
    hashes(bottom+3*mm,'Huella del XML conservado (SHA-256)',xml_hash)
    c.setStrokeColor(HexColor('#D6DDE8'));c.line(L,23*mm,R,23*mm)
    text(L,17*mm,'SOLO LABORATORIO - NO REMITIR A HACIENDA',9,True)
    right(R,17*mm,'ERP360 | 1 / 1',9)
    c.showPage();c.save()
    return out.getvalue()

def download(co:int,i:int,r:Request):
    with db() as c:
        c.execute('BEGIN');access(c,r,co)
        row=one(c,'SELECT * FROM fiscal_lab_issues WHERE company_id=? AND id=?',(co,i))
        if not check(c,co)['ok']:raise HTTPException(409,'Cadena de ensayo inconsistente')
        data=dict(row)
    result=render(json.loads(data['payload']),data['hash'],data['seq'],data['xml_hash'])
    return Response(result,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="ERP360-LAB-{i}-NO-FISCAL.pdf"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
