"""Company-branded PDFs of non-fiscal invoice drafts."""
import base64,binascii,io,json,re
from xml.sax.saxutils import escape
from fastapi import Request,HTTPException,Response
from PIL import Image,UnidentifiedImageError
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_RIGHT
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,LongTable,TableStyle,KeepTogether
from reportlab.lib.utils import ImageReader

DEFAULT={'color':'#253B68','footer':'','logo':None}
METHODS={'transferencia':'Transferencia','efectivo':'Efectivo','tarjeta':'Tarjeta','domiciliacion':'Domiciliación prevista','cheque':'Cheque','otro':'Otro'}
TREATMENTS={'sujeta':'Sujeta','exenta':'Exenta','no_sujeta':'No sujeta','inversion':'Inversión del sujeto pasivo','pendiente':'Pendiente'}

def register_billing_pdf(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','one','audit','value')})
    previous=g['migrate']
    def migrate(c):
        previous(c)
        c.execute("""CREATE TABLE IF NOT EXISTS invoice_branding(
          company_id INTEGER PRIMARY KEY REFERENCES companies(id),
          color TEXT NOT NULL, footer TEXT NOT NULL, logo BLOB)""")
        c.execute('PRAGMA user_version=23')
    g['migrate']=migrate
    for method,path,fn in [('GET','billing/branding',branding),('PUT','billing/branding',save_branding),('GET','billing/preparations/{i}/pdf',pdf)]:
        app.add_api_route('/api/c/{co}/'+path,fn,methods=[method])

def get_brand(c,co):
    x=c.execute('SELECT color,footer,logo FROM invoice_branding WHERE company_id=?',(co,)).fetchone()
    return dict(x) if x else DEFAULT.copy()

def branding(co:int,r:Request):
    with db() as c:
        permit(c,auth(c,r),co,'facturacion')
        b=get_brand(c,co);return {'color':b['color'],'footer':b['footer'],'logo_present':bool(b['logo'])}

def normalize_logo(raw):
    if not isinstance(raw,str) or len(raw)>700000:raise HTTPException(422,'Logotipo demasiado grande (máximo 500 KB)')
    try:
        data=base64.b64decode(raw,validate=True)
        if len(data)>512000:raise ValueError()
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in ('PNG','JPEG') or im.width*im.height>4000000 or getattr(im,'is_animated',False):raise ValueError()
            im.load()
            im.thumbnail((1000,400))
            out=io.BytesIO()
            rgba=im.convert('RGBA');bg=Image.new('RGB',rgba.size,'white');bg.paste(rgba,mask=rgba.getchannel('A'));bg.save(out,format='PNG')
            if len(out.getvalue())>1500000:raise ValueError()
            return out.getvalue()
    except (ValueError,OSError,binascii.Error,UnidentifiedImageError,Image.DecompressionBombError):raise HTTPException(422,'Logotipo inválido; utiliza PNG o JPEG de hasta 4 megapíxeles')

def save_branding(co:int,r:Request,d:dict):
    color=d.get('color')
    if not isinstance(color,str) or not re.fullmatch(r'#[0-9A-Fa-f]{6}',color):raise HTTPException(422,'Color inválido')
    footer=value(d,'footer',300,False)
    remove=d.get('remove_logo',False)
    if type(remove) is not bool or (remove and d.get('logo') is not None):raise HTTPException(422,'Selección de logotipo inválida')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=auth(c,r);permit(c,u,co,'facturacion',True);permit(c,u,co,'empresa',True)
        old=get_brand(c,co)
        logo=None if remove else normalize_logo(d['logo']) if d.get('logo') is not None else old['logo']
        c.execute("""INSERT INTO invoice_branding(company_id,color,footer,logo) VALUES(?,?,?,?)
          ON CONFLICT(company_id) DO UPDATE SET color=excluded.color,footer=excluded.footer,logo=excluded.logo""",(co,color.upper(),footer,logo))
        audit(c,u,co,'billing.branding',co)
        return {'ok':True}

def money(n):
    sign='-' if n<0 else '';whole,frac=divmod(abs(n),100)
    return sign+f'{whole:,}'.replace(',','.')+f',{frac:02d} EUR'

def render_pdf(s,b,i,revision):
    out=io.BytesIO();accent=colors.HexColor(b['color']);navy=colors.HexColor('#17233C');muted=colors.HexColor('#53627B')
    doc=SimpleDocTemplate(out,pagesize=A4,leftMargin=40,rightMargin=40,topMargin=108,bottomMargin=65,title=f'Borrador no fiscal B-{i}',author='ERP360')
    width=A4[0]-92
    normal=ParagraphStyle('normal',fontName='Helvetica',fontSize=9,leading=12,textColor=navy,splitLongWords=True)
    small=ParagraphStyle('small',parent=normal,fontSize=8,leading=10)
    right=ParagraphStyle('right',parent=small,alignment=TA_RIGHT)
    heading=ParagraphStyle('heading',parent=normal,fontName='Helvetica-Bold',fontSize=12,leading=16,spaceAfter=7,spaceBefore=10)
    white=ParagraphStyle('white',parent=small,fontName='Helvetica-Bold',textColor=colors.white)
    bold=ParagraphStyle('bold',parent=normal,fontName='Helvetica-Bold')
    def p(v,style=normal):return Paragraph(escape(str(v or '')).replace('\n','<br/>'),style)
    def title(v):return p(v,heading)
    def grid(headers,rows,widths):
        data=[[p(x,white) for x in headers]]+rows
        t=LongTable(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),navy),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F2F5FA')]),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),6),('RIGHTPADDING',(0,0),(-1,-1),6),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),('LINEBELOW',(0,0),(-1,0),2,accent)]))
        return t
    def party(x,label):
        return [p(label,small),p(x['name'],bold),p('NIF: '+(x['tax_id'] or 'Pendiente')),p(x['address']),p(' '.join(y for y in (x['postcode'],x['city'],x['province'],x['country']) if y))]
    def page(c,d):
        w,h=A4;c.saveState()
        c.setFillColor(navy);c.rect(0,h-82,w,82,fill=1,stroke=0)
        c.setFillColor(accent);c.rect(0,h-86,w,4,fill=1,stroke=0)
        c.setFillColor(colors.white);c.setFont('Helvetica-Bold',17);c.drawString(40,h-34,'BORRADOR NO FISCAL')
        c.setFont('Helvetica',10);c.drawString(40,h-51,f'B-{i}  |  Revisión {revision}  |  Sin número fiscal')
        if b['logo']:
            im=ImageReader(io.BytesIO(b['logo']));iw,ih=im.getSize();scale=min(115/iw,48/ih);c.drawImage(im,w-40-iw*scale,h-17-ih*scale,iw*scale,ih*scale)
        c.setFillColor(muted);c.setStrokeColor(colors.HexColor('#D6DDE8'));c.line(40,54,w-40,54)
        c.setFont('Helvetica-Bold',8);c.drawString(40,39,'NO VÁLIDO COMO FACTURA')
        c.setFont('Helvetica',8);c.drawRightString(w-40,39,f'ERP360  |  Página {d.page}')
        c.restoreState()
    parties=Table([[party(s['issuer'],'EMISOR'),party(s['customer'],'DESTINATARIO')]],colWidths=[width/2,width/2],hAlign='LEFT')
    parties.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),colors.HexColor('#F2F5FA')),('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),12),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]))
    story=[parties,Spacer(1,12),p('Fecha del documento: '+s['document_date']+'   |   Serie prevista: '+s['series']['code']+' / '+str(s['series']['year'])+' | Tipo: '+s['series']['kind']),title('Conceptos')]
    lines=[]
    for l in s['lines']:
        mode=TREATMENTS.get(l.get('treatment','sujeta' if l['tax'] else 'pendiente'),'Pendiente')
        desc=l['description']+'\n'+mode
        if l.get('fiscal_reference'):desc+='\n'+l['fiscal_reference']
        lines.append([p(desc,small),p(str(l['quantity']/1000),right),p(money(l['price']),right),p(f"{l.get('discount',0)/100:g} %",right),p(money(l['base']),right),p(f"{l['tax']/100:g} %",right),p(money(l['tax_amount']),right)])
    if s.get('correction'):
        x=s['correction'];story.insert(2,p(f"Reversión simulada de B-{x['original_id']} | Revisión {x['original_revision']} | Motivo: {x['reason']}",bold))
    story.append(grid(['Concepto','Cant.','Precio','Dto.','Base',s['issuer']['region'],'Cuota'],lines,[width-310,38,64,39,65,41,63]))
    story.append(title('Desglose tributario'))
    taxes=[[p(TREATMENTS.get(t.get('treatment','sujeta' if t['rate'] else 'pendiente'),'Pendiente'),small),p(f"{t['rate']/100:g} %",right),p(money(t['base']),right),p(money(t['tax']),right),p(f"{t.get('surcharge_rate',0)/100:g} %",right),p(money(t.get('surcharge',0)),right)] for t in s['taxes']]
    story.append(grid(['Tratamiento','Tipo','Base','Cuota','Recargo %','Recargo'],taxes,[width-340,48,78,78,58,78]))
    t=s['totals'];pairs=[('Descuentos',t.get('discount',0)),('Base imponible',t['base']),(s['issuer']['region'],t['tax']),('Recargo',t.get('surcharge',0)),('Total antes de retención',t['total']),('Retención',t.get('withholding',0)),('LÍQUIDO PREVISTO',t.get('payable',t['total']))]
    totals=Table([[p(k,bold if j==6 else normal),p(money(v),right)] for j,(k,v) in enumerate(pairs)],colWidths=[180,112],hAlign='RIGHT')
    totals.setStyle(TableStyle([('BACKGROUND',(0,6),(-1,6),colors.HexColor('#E7EDF6')),('LINEABOVE',(0,6),(-1,6),2,accent),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5)]))
    story.extend([Spacer(1,10),KeepTogether([totals])])
    plan=s.get('payment_plan',{})
    if plan.get('installments'):
        story.extend([title('Vencimientos previstos (no acreditan cobros)'),grid(['Fecha','Forma de pago','Importe'],[[p(x['date']),p(METHODS.get(x['method'],x['method'])),p(money(x['amount']),right)] for x in plan['installments']],[100,width-220,120])])
    if plan.get('note'):story.append(p(plan['note']))
    if s.get('warnings'):story.extend([title('Avisos de revisión')]+[p(x,small) for x in s['warnings']])
    if b['footer']:story.extend([Spacer(1,12),p(b['footer'],small)])
    story.extend([Spacer(1,12),p('Documento de trabajo sin validez fiscal. No acredita una factura emitida ni un derecho de cobro.',bold)])
    doc.build(story,onFirstPage=page,onLaterPages=page)
    return out.getvalue()

def pdf(co:int,i:int,r:Request,revision:int|None=None):
    with db() as c:
        c.execute('BEGIN');permit(c,auth(c,r),co,'facturacion')
        x=one(c,'SELECT * FROM invoice_preparations WHERE company_id=? AND id=?',(co,i))
        v=x['revision'] if revision is None else revision
        if v==x['revision']:s=json.loads(x['snapshot'])
        else:s=json.loads(one(c,'SELECT snapshot FROM invoice_draft_revisions WHERE preparation_id=? AND revision=?',(i,v))['snapshot'])
        b=get_brand(c,co)
    if s.get('status')!='borrador_no_fiscal' or s.get('number') is not None:raise HTTPException(409,'Solo disponible para borradores no fiscales')
    return Response(render_pdf(s,b,i,v),media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="ERP360-B-{i}-R{v}.pdf"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
