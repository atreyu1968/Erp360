"""Historical laboratory payroll PDFs, without approval, payment or personal identifiers."""
import hashlib,io,json
from xml.sax.saxutils import escape
from fastapi import Request,HTTPException,Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.utils import ImageReader
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,LongTable,TableStyle
from payroll import access
from payroll_concepts import draft,read_snapshot
from payroll_calculation import verified as calculation_verified,aggregate
from payroll_contributions import verified as contribution_verified
from payroll_withholding import verified as withholding_verified
from payroll_settlements import verified as settlement_verified,build as settlement_build
from hr_periods import verified as period_verified
from billing_pdf import get_brand,money

def register_payroll_pdf(g):
    globals().update({k:g[k] for k in ('app','db','one','audit')})
    app.add_api_route('/api/c/{co}/payroll/{i}/documents/{kind}',download,methods=['GET'])

def collect(c,co,i,kind,revision):
    h=draft(c,co,i)
    if hashlib.sha256(h['input_snapshot'].encode()).hexdigest()!=h['input_digest']:
        raise HTTPException(503,'Borrador no verificable')
    origin=json.loads(h['input_snapshot'])
    p=one(c,"SELECT * FROM hr_period_events WHERE company_id=? AND month=? AND revision=? AND state='closed'",(co,h['month'],h['period_revision']))
    period=period_verified(p)
    if origin['period_digest']!=p['digest']:raise HTTPException(503,'Cierre no verificable')
    groups=[]
    if kind=='salary':
        x=one(c,'SELECT * FROM payroll_calculations WHERE company_id=? AND draft_id=? AND revision=?',(co,i,revision))
        d=calculation_verified(x)
        inp=one(c,'SELECT * FROM payroll_input_events WHERE company_id=? AND draft_id=? AND revision=?',(co,i,x['input_revision']))
        ct=one(c,'SELECT * FROM payroll_contribution_simulations WHERE company_id=? AND draft_id=? AND revision=?',(co,i,x['contribution_revision']))
        wh=one(c,'SELECT * FROM payroll_withholding_simulations WHERE company_id=? AND draft_id=? AND revision=?',(co,i,x['withholding_revision']))
        lines=read_snapshot(inp);cd=contribution_verified(ct);wd=withholding_verified(wh)
        if (d['draft_digest']!=h['input_digest'] or d['month']!=h['month'] or d['input_digest']!=inp['digest']
            or d['contribution_digest']!=ct['digest'] or d['withholding_digest']!=wh['digest']
            or ct['input_revision']!=inp['revision'] or wh['input_revision']!=inp['revision']
            or d['sources']!={'input_revision':inp['revision'],'contribution_revision':ct['revision'],'withholding_revision':wh['revision']}
            or d['totals']!=aggregate(lines,cd,wd)):raise HTTPException(503,'Orígenes no verificables')
        t=d['totals']
        groups.append(('Devengos', ['Código y concepto','Importe'],[[v['code']+' · '+v['label'],money(v['amount_cents'])] for v in lines if v['kind']!='deduction']+[['Total devengado',money(t['gross_cents'])]]))
        groups.append(('Deducciones', ['Concepto','Importe'],[[v['code']+' · '+v['label'],money(v['amount_cents'])] for v in lines if v['kind']=='deduction']+
            [['Cotizaciones trabajador',money(t['worker_contributions_cents'])],['IRPF simulado',money(t['withholding_cents'])],['Total deducciones',money(t['deductions_cents'])],['Líquido simulado',money(t['net_cents'])]]))
        groups.append(('Detalle de cotizaciones ficticias',['Aportación','Base','Trabajador','Empresa'],[[v['code']+' · '+v['label'],money(v['base_cents']),money(v['worker_cents']),money(v['employer_cents'])] for v in cd['lines']]))
        groups.append(('Retención y coste empresarial',['Dato','Valor'],[['Base manual IRPF',money(wd['base_cents'])],['Tipo manual',f"{wd['rate_bp']/100:.2f} %"],['Fecha prevista',wd['payment_date']],['Cuotas empresa',money(t['employer_contributions_cents'])],['Coste empresarial parcial',money(t['employer_cost_cents'])]]))
        refs=f"Entradas R{inp['revision']} · Cotizaciones R{ct['revision']} · IRPF R{wh['revision']}"
        warning='Líquido negativo: no es importe pagadero.' if t['negative_net'] else ''
    else:
        x=one(c,'SELECT * FROM payroll_settlement_estimates WHERE company_id=? AND draft_id=? AND revision=?',(co,i,revision))
        d=settlement_verified(x);v=d['inputs']
        z=one(c,"SELECT ordinal,effective FROM hr_contract_changes WHERE company_id=? AND contract_id=? AND ordinal=? AND kind='termination' AND terminated=1",(co,h['contract_id'],x['termination_ordinal']))
        if x['contract_id']!=h['contract_id'] or z['effective'][:7]!=h['month'] or d!=settlement_build(v,h['month'],h['input_digest'],h['contract_id'],dict(z)):raise HTTPException(503,'Liquidación no verificable')
        groups.append(('Finiquito estimado',['Concepto','Importe'],[['Salario pendiente',money(v['salary_cents'])],['Pagas pendientes',money(v['extra_cents'])],['Otros conceptos',money(v['other_cents'])],['Vacaciones pendientes',money(d['vacation_cents'])],['Total antes de deducciones',money(d['settlement_gross_cents'])],['Deducciones manuales',money(v['deductions_cents'])],['Saldo estimado',money(d['settlement_balance_cents'])]]))
        groups.append(('Indemnización independiente',['Concepto','Importe'],[['Indemnización manual',money(d['indemnity_cents'])],['Estimación conjunta',money(d['combined_estimate_cents'])]]))
        refs=f"Extinción registrada {z['effective']} · Evento {z['ordinal']} · Vacaciones {v['vacation_days_x100']/100:.2f} días"
        warning='Saldo negativo: no autoriza descuentos.' if d['negative_settlement'] else ''
    return {'company':period['company'],'worker':origin['worker'],'contract':origin['contract']['code'],'month':h['month'],'revision':revision,
      'draft_id':i,'period_revision':h['period_revision'],'digest':x['digest'],'created':x['created'],'groups':groups,'refs':refs,'warning':warning,
      'kind':kind,'cancelled':h['state']=='cancelled'}

def render(data,brand):
    out=io.BytesIO();navy=colors.HexColor('#17233C');accent=colors.HexColor(brand['color'])
    title='RECIBO SALARIAL DE ENSAYO' if data['kind']=='salary' else 'LIQUIDACIÓN DE ENSAYO'
    doc=SimpleDocTemplate(out,pagesize=A4,leftMargin=40,rightMargin=40,topMargin=108,bottomMargin=64,title=title,author='ERP360')
    normal=ParagraphStyle('normal',fontName='Helvetica',fontSize=9,leading=12,textColor=navy,splitLongWords=True)
    small=ParagraphStyle('small',parent=normal,fontSize=8,leading=11)
    right=ParagraphStyle('right',parent=normal,alignment=TA_RIGHT)
    heading=ParagraphStyle('heading',parent=normal,fontName='Helvetica-Bold',fontSize=12,leading=16,spaceBefore=10,spaceAfter=6,keepWithNext=True)
    white=ParagraphStyle('white',parent=small,fontName='Helvetica-Bold',textColor=colors.white)
    def p(v,style=normal):return Paragraph(escape(str(v)),style)
    def page(c,d):
        w,h=A4;c.saveState()
        c.setFillColor(navy);c.rect(0,h-82,w,82,fill=1,stroke=0)
        c.setFillColor(accent);c.rect(0,h-86,w,4,fill=1,stroke=0)
        c.setFillColor(colors.white);c.setFont('Helvetica-Bold',15);c.drawString(40,h-30,title)
        c.setFont('Helvetica',10);c.drawString(40,h-48,f"ERP360 | B-{data['draft_id']} | R{data['revision']}")
        c.setFont('Helvetica-Bold',9);c.drawString(40,h-65,'DATOS FICTICIOS - NO VÁLIDO PARA PAGO')
        if brand['logo']:
            im=ImageReader(io.BytesIO(brand['logo']));iw,ih=im.getSize();scale=min(100/iw,45/ih)
            c.drawImage(im,w-40-iw*scale,h-17-ih*scale,iw*scale,ih*scale)
        c.setStrokeColor(colors.HexColor('#D6DDE8'));c.line(40,52,w-40,52)
        c.setFillColor(navy);c.setFont('Helvetica',8);c.drawString(40,37,'Simulación interna. No acredita deuda, pago, firma ni cumplimiento legal.')
        c.drawRightString(w-40,24,'Página '+str(d.page));c.restoreState()
    w=data['worker']
    story=[p('Identificación y período',heading),p('Empresa: '+data['company']),p('Trabajador: '+w['code']+' · '+w['given_name']+' '+w['surnames']),
      p('Contrato: '+data['contract']+' | Mes: '+data['month']),p('Cierre de jornada R'+str(data['period_revision'])+' | '+data['refs'],small),
      p('Revisión guardada: '+data['created'],small),p('Copia histórica; la imagen corporativa corresponde a la configuración actual.',small)]
    if data['cancelled']:story.append(p('Borrador cancelado; únicamente consulta histórica.'))
    if data['warning']:story.append(p(data['warning']))
    width=A4[0]-92
    for name,headers,rows in data['groups']:
        story.append(p(name,heading))
        widths=[width*.67,width*.33] if len(headers)==2 else [width*.40,width*.20,width*.20,width*.20]
        cells=[[p(v,white) for v in headers]]+[[p(v,right if j and len(headers)>2 else normal) for j,v in enumerate(row)] for row in rows]
        t=LongTable(cells,colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),navy),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#F2F5FA')]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('LINEBELOW',(0,0),(-1,0),2,accent)]))
        story.append(t)
    story.extend([Spacer(1,12),p('Huella SHA-256 de la revisión: '+data['digest'],small),p('No constituye firma electrónica ni verificación fiscal o laboral.',small)])
    doc.build(story,onFirstPage=page,onLaterPages=page)
    return out.getvalue()

def download(co:int,i:int,kind:str,r:Request,revision:int):
    if kind not in ('salary','settlement') or revision<1:raise HTTPException(422,'Tipo o revisión inválidos')
    with db() as c:
        c.execute('BEGIN IMMEDIATE');u=access(c,r,co);data=collect(c,co,i,kind,revision);brand=get_brand(c,co)
        raw=render(data,brand)
        audit(c,u,co,'payroll.pdf.'+kind,f'{i}/{revision}')
    return Response(raw,media_type='application/pdf',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
      'Content-Disposition':f'attachment; filename="ERP360-{kind}-B{i}-R{revision}.pdf"'})
