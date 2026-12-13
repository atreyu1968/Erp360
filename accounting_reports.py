"""Company-scoped accounting report exports; internal documentary records only."""
import csv,hashlib,io,json,re,zipfile
from xml.sax.saxutils import escape
from datetime import datetime,timezone
from fastapi import Request,HTTPException,Response
from accounting_ledger import scope,AMOUNTS,balances
from accounting_trial_balance import calculate,money
from accounting_statements import at_date
from accounting_tax_books import calculate as tax_calculate
from accounting_year_end import get_saved
from accounting_periods import get_year
from accounting_journal import fingerprint
from fiscal_issuance_lab import canonical

MAX_ROWS=20000
PDF_ROWS=2500
TITLES={'diario':'Libro diario','mayor':'Libro mayor','balance':'Balance de comprobación','estados':'Estados financieros',
        'fiscal':'Libros fiscales internos','cierre':'Expediente de cierre'}
MONEY_COLUMNS={'Debe','Haber','Saldo','Inicial D','Inicial H','Final D','Final H','Importe','Base','Cuota','Deducible','Recargo','Retención','Total','Comparativo','Variación'}

def register_reports(g):
    globals().update({k:g[k] for k in ('app','db','auth','permit','rows','one','role')})
    previous=g['migrate']
    def migrate(c):
        previous(c);c.execute('PRAGMA user_version=47')
    g['migrate']=migrate
    app.add_api_route('/api/c/{co}/accounting/reports',export,methods=['GET'])

def sheet(name,headers,values):
    return {'name':name,'headers':headers,'rows':values}

def verify_entries(c,co,where,args):
    for j in c.execute('SELECT j.* FROM journal_entries j WHERE '+where,args):
        ls=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))
        if fingerprint(j,ls,j['number'])!=j['posted_hash'] or len(ls)<2 or sum(l['debit']-l['credit'] for l in ls):raise HTTPException(409,'Asiento no íntegro: '+str(j['id']))

def journal_data(c,co,year,start,end,center,cutoff,account_id=None,children=False):
    meta,where,args=scope(c,co,year,start,end,center,cutoff)
    verify_entries(c,co,where,args)
    if account_id is not None:
        a=one(c,'SELECT * FROM accounting_accounts WHERE company_id=? AND id=?',(co,account_id))
        if children and a['parent_id'] is not None:raise HTTPException(422,'Selecciona cuenta principal para incluir subcuentas')
        where+=' AND (a.id=? OR a.parent_id=?)' if children else ' AND a.id=?'
        args.extend([account_id,account_id] if children else [account_id])
    source=""" FROM journal_entries j JOIN journal_lines l ON l.entry_id=j.id JOIN accounting_accounts a ON a.id=l.account_id AND a.company_id=j.company_id
      LEFT JOIN centers z ON z.id=j.center_id AND z.company_id=j.company_id
      LEFT JOIN accounting_year_closing_entries e ON e.entry_id=j.id WHERE """+where
    totals=balances(c.execute('SELECT '+AMOUNTS+source,[meta['start']]*5+args).fetchone())
    if totals['movement_count']>MAX_ROWS:raise HTTPException(422,'Demasiadas partidas; acota fechas o centro')
    data=rows(c,"""SELECT j.id entry_id,j.number,j.entry_date,j.reference,j.description,z.code center_code,l.ordinal,l.account_code,l.account_name,l.concept,l.debit,l.credit,j.posted_hash,e.kind
      """+source+' AND j.entry_date>=? ORDER BY j.entry_date,j.number,l.ordinal',args+[meta['start']])
    if len(data)!=totals['movement_count']:raise HTTPException(409,'Número de partidas incoherente')
    return meta,totals,data

def journal_sheets(meta,totals,data,ledger=False):
    h=['Fecha','Asiento','Partida','Centro','Cuenta','Concepto','Debe','Haber']
    if ledger:h+=['Saldo']
    h+=['Referencia','Clase']
    values=[];running=totals['opening_balance']
    for l in data:
        running+=l['debit']-l['credit']
        values.append([l['entry_date'],l['number'],l['ordinal'],l['center_code'] or '',l['account_code'],l['concept'] or l['description'],l['debit'],l['credit']]+([running] if ledger else [])+[l['reference'],l['kind'] or 'ordinario'])
    return [sheet('Resumen',['Concepto','Importe'],[['Saldo inicial neto',totals['opening_balance']],['Debe del intervalo',totals['debit']],['Haber del intervalo',totals['credit']],['Saldo final neto',totals['closing_balance']]]),
      sheet('Mayor' if ledger else 'Diario',h,values)]

def trial_sheet(d):
    keys=['opening_debtor','opening_creditor','debit','credit','closing_debtor','closing_creditor']
    return sheet('Sumas y saldos',['Cuenta','Denominación','Inicial D','Inicial H','Debe','Haber','Final D','Final H'],
        [[a['code'],a['name'],*[a[k] for k in keys]] for a in d['rows']]+[['TOTAL','',*[d['totals'][k] for k in keys]]])

LABELS={'intangible':'Inmovilizado intangible','material':'Inmovilizado material','investment_property':'Inversiones inmobiliarias',
 'long_investments':'Inversiones financieras a largo plazo','deferred_tax_asset':'Activo por impuesto diferido','stock':'Existencias',
 'receivables':'Deudores y cuentas a cobrar','short_investments':'Inversiones financieras a corto plazo','prepaid':'Periodificaciones activas',
 'cash':'Efectivo y equivalentes','equity':'Patrimonio neto','long_provisions':'Provisiones a largo plazo','long_debt':'Deudas a largo plazo',
 'deferred_tax_liability':'Pasivo por impuesto diferido','short_debt':'Deudas a corto plazo','payables':'Acreedores y cuentas a pagar',
 'deferred_income':'Periodificaciones pasivas','turnover':'Cifra de negocios','inventory_change':'Variación de existencias',
 'capitalized_work':'Trabajos para el activo','supplies':'Aprovisionamientos','other_operating_income':'Otros ingresos de explotación',
 'personnel':'Gastos de personal','other_operating_expenses':'Otros gastos de explotación','depreciation':'Amortización',
 'capital_grants':'Imputación de subvenciones','asset_results':'Resultados del inmovilizado','other_results':'Otros resultados',
 'financial_income':'Ingresos financieros','financial_expense':'Gastos financieros','income_tax':'Impuesto sobre beneficios',
 'noncurrent_assets':'Activo no corriente','current_assets':'Activo corriente','assets':'Total activo','equity_excluding_unclosed_result':'Patrimonio registrado',
 'unclosed_result':'Resultado pendiente de regularizar','noncurrent_liabilities':'Pasivo no corriente','current_liabilities':'Pasivo corriente',
 'liabilities':'Total pasivo','equity_and_liabilities':'Patrimonio neto y pasivo','difference':'Diferencia',
 'operating_result':'Resultado de explotación','financial_result':'Resultado financiero','before_tax':'Resultado antes de impuestos','result':'Resultado del ejercicio'}
def financial_sheets(d,other=None):
    out=[]
    for section,name in [('balance','Situación patrimonial'),('profit_loss','Pérdidas y ganancias')]:
        v=d[section];items=list(v['categories'].items())+[(k,n) for k,n in v.items() if k!='categories']
        previous={**other[section]['categories'],**{k:n for k,n in other[section].items() if k!='categories'}} if other else {}
        out.append(sheet(name,['Partida','Importe']+(['Comparativo','Variación'] if other else []),
            [[LABELS.get(k,k),n]+([previous.get(k,0),n-previous.get(k,0)] if other else []) for k,n in items]))
    out.append(sheet('Incidencias',['Cuenta','Denominación o motivo','Importe'],
        [[a['code'],a['name'],a['net_debit']] for a in d['unclassified']]+[[a['code'],a['reason'],None] for a in d['review_warnings']]))
    if other:out.append(sheet('Incidencias comparativo',['Cuenta','Denominación o motivo','Importe'],
        [[a['code'],a['name'],a['net_debit']] for a in other['unclassified']]+[[a['code'],a['reason'],None] for a in other['review_warnings']]))
    return out

def tax_sheets(d):
    h=['Fecha fiscal','Documento','NIF emisor','NIF receptor','Tercero','Impuesto','Tratamiento','Tipo %','Base','Cuota','Deducible','Recargo']
    def records(kind):return [[a['fiscal_date'],a['series']+' '+a['number'],a['issuer_nif'],a['recipient_nif'],a['contact_name'],a['tax'],l['treatment'],l['rate_bp']/100,l['base'],l['tax_amount'],l['deductible'],l['surcharge_amount']] for a in d['registers'] if a['direction']==kind for l in a['lines']]
    return [sheet('Expedidas',h,records('venta')),sheet('Recibidas',h,records('compra')),
        sheet('Resumen fiscal',['Impuesto','Concepto','Importe'],[[k,n,v] for k,t in d['by_tax'].items() for n,v in t.items()]),
        sheet('Pendientes',['Documento','Estado','Fecha contable'],[[x['document'],x['status'],x.get('accounting_date','')] for x in d['pending']]),
        sheet('Incidencias fiscales',['Tipo','Asiento','Documento'],[[x['type'],x.get('entry_id'),x.get('document_id')] for x in d['issues']])]

def payload(c,co,kind,year,start,end,center,cutoff,account,children,level,compare_year,compare_end):
    y=get_year(c,co,year)
    if kind in ('diario','mayor'):
        if kind=='mayor' and account is None:raise HTTPException(422,'Selecciona cuenta')
        meta,t,ls=journal_data(c,co,year,start,end,center,cutoff,account if kind=='mayor' else None,children)
        return meta,journal_sheets(meta,t,ls,kind=='mayor'),{'meta':meta,'totals':t,'lines':ls}
    if kind=='balance':
        meta,where,args=scope(c,co,year,start,end,center,cutoff)
        verify_entries(c,co,where,args)
        d=calculate(c,co,year,start,end,center,meta['as_of'],level,False)
        return d,[trial_sheet(d),sheet('Control',['Concepto','Importe'],[[k,v] for k,v in d['differences'].items()])],d
    if kind=='estados':
        if start is not None or center is not None:raise HTTPException(422,'Estados acumulados de toda la empresa')
        d=at_date(c,co,year,end,cutoff);other=at_date(c,co,compare_year,compare_end,None) if compare_year is not None else None
        for v in (d,other):
            if v is not None:
                _,where,args=scope(c,co,v['year_id'],v['start'],v['end'],None,v['as_of'])
                verify_entries(c,co,where,args)
        return d,financial_sheets(d,other),{'current':d,'comparison':other}
    if kind=='fiscal':
        if center is not None or cutoff is not None:raise HTTPException(422,'Libro fiscal sin filtro contable de centro o corte')
        d=tax_calculate(c,co,start or y['start_date'],end or y['end_date'])
        return d,tax_sheets(d),d
    if kind=='cierre':
        if any(v is not None for v in (start,end,center,cutoff,account,compare_year,compare_end)):raise HTTPException(422,'Expediente completo sin filtros')
        d=get_saved(c,co,year)
        if not d:raise HTTPException(409,'No existe cierre registrado')
        p=d['proposal'];meta,t,ls=journal_data(c,co,year,None,None,None,None)
        opening=[]
        for e in d['entries']:
            j=one(c,'SELECT * FROM journal_entries WHERE company_id=? AND id=?',(co,e['id']))
            lines=rows(c,'SELECT * FROM journal_lines WHERE entry_id=? ORDER BY ordinal',(j['id'],))
            if fingerprint(j,lines,j['number'])!=j['posted_hash']:raise HTTPException(409,'Asiento de cierre alterado')
            if e['kind']=='apertura':opening.extend([{**l,'number':j['number'],'entry_date':j['entry_date'],'center_id':j['center_id']} for l in lines])
        s=financial_sheets(p['financial'])+[trial_sheet(p['trial'])]+journal_sheets(meta,t,ls)
        s.append(sheet('Apertura',['Fecha','Asiento','Centro','Cuenta','Concepto','Debe','Haber'],[[l['entry_date'],l['number'],l['center_id'],l['account_code'],l['concept'],l['debit'],l['credit']] for l in opening]))
        return {**meta,'as_of':p['preclose_number']},s,{'closing':d,'journal':ls,'opening':opening,'journal_scope':meta}
    raise HTTPException(422,'Tipo de informe inválido')

def clean(v):
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]',' ',str(v))
def money_column(h):return h in MONEY_COLUMNS or h.endswith(' (EUR)')

def display(v,h):
    if v is None:return ''
    return money(v) if money_column(h) and type(v) is int else clean(v)
def digest_bytes(b):return hashlib.sha256(b).hexdigest()

def xlsx(meta,sheets):
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill,Alignment
    from openpyxl.utils import get_column_letter
    wb=Workbook();wb.remove(wb.active)
    all_sheets=[sheet('Identificación',['Campo','Valor'],[[k,v] for k,v in meta.items()])]+sheets
    for s in all_sheets:
        ws=wb.create_sheet(s['name'][:31]);ws.append(s['headers'])
        for cell in ws[1]:
            cell.font=Font(color='FFFFFF',bold=True);cell.fill=PatternFill('solid',fgColor='183C60')
        for n,vals in enumerate(s['rows'],2):
            for i,(h,v) in enumerate(zip(s['headers'],vals),1):
                cell=ws.cell(n,i)
                if v is None:continue
                if money_column(h) and type(v) is int and abs(v)<=999999999999999:
                    cell.value=v/100;cell.number_format='#,##0.00;[Red]-#,##0.00'
                elif isinstance(v,(int,float)) and not money_column(h):cell.value=v
                else:cell.value=display(v,h);cell.data_type='s'
                cell.alignment=Alignment(vertical='top',wrap_text=True)
        ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
        for i,h in enumerate(s['headers'],1):ws.column_dimensions[get_column_letter(i)].width=min(45,max(14,len(h)+3,24 if h in ('Concepto','Denominación','Tercero') else 0))
    b=io.BytesIO();wb.save(b);return b.getvalue()

def pdf(meta,sheets,footer='Documento interno · EUR · No constituye legalización ni declaración fiscal'):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4,landscape
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,LongTable,TableStyle,PageBreak
    if sum(len(s['rows']) for s in sheets)>PDF_ROWS:raise HTTPException(422,'PDF limitado a 2500 filas; usa XLSX o acota el intervalo')
    b=io.BytesIO();page=landscape(A4);doc=SimpleDocTemplate(b,pagesize=page,leftMargin=25,rightMargin=25,topMargin=54,bottomMargin=35)
    styles=getSampleStyleSheet();normal=ParagraphStyle('Cell',fontName='Helvetica',fontSize=7,leading=9,wordWrap='CJK')
    white=ParagraphStyle('Header',parent=normal,textColor=colors.white,fontName='Helvetica-Bold')
    title=ParagraphStyle('TitleERP',parent=styles['Heading1'],textColor=colors.HexColor('#183c60'))
    def para(v,style=normal):return Paragraph(escape(clean(v)),style)
    story=[para(meta['informe'],title),para(meta['empresa']+' · '+meta['ejercicio'],styles['Normal']),Spacer(1,8)]
    story.extend(para(k+': '+str(v)) for k,v in meta.items() if k not in ('informe','empresa','ejercicio'))
    for s in sheets:
        story.extend([Spacer(1,12),para(s['name'],styles['Heading2'])])
        if not s['rows']:story.append(para('Sin registros'));continue
        weights=[2.5 if h in ('Concepto','Denominación','Denominación o motivo','Tercero','Referencia') else 1.25 if money_column(h) else 1 for h in s['headers']]
        widths=[(page[0]-62)*w/sum(weights) for w in weights]
        values=[[para(h,white) for h in s['headers']]]+[[para(display(v,h)) for h,v in zip(s['headers'],r)] for r in s['rows']]
        t=LongTable(values,colWidths=widths,repeatRows=1,splitByRow=1)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#183c60')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#eef3f8')]),('VALIGN',(0,0),(-1,-1),'TOP'),('LINEBELOW',(0,0),(-1,0),.5,colors.HexColor('#183c60'))]))
        story.append(t)
    def frame(c,d):
        c.setFillColor(colors.HexColor('#183c60'));c.rect(0,page[1]-36,page[0],36,fill=1,stroke=0)
        c.setFillColor(colors.white);c.setFont('Helvetica-Bold',11);c.drawString(25,page[1]-22,'ERP360 BUSINESS SUITE')
        c.setFont('Helvetica',8);c.drawRightString(page[0]-25,page[1]-22,'INFORME INTERNO · NO OFICIAL')
        c.setFillColor(colors.HexColor('#475569'));c.drawString(25,18,footer)
        c.drawRightString(page[0]-25,18,'Página '+str(d.page))
    doc.build(story,onFirstPage=frame,onLaterPages=frame);return b.getvalue()

def export(co:int,r:Request,kind:str,format:str,year_id:int,start:str|None=None,end:str|None=None,center_id:int|None=None,as_of:int|None=None,account_id:int|None=None,
           include_children:bool=False,level:str='exact',compare_year_id:int|None=None,compare_end:str|None=None):
    if kind not in TITLES or format not in ('pdf','xlsx','zip'):raise HTTPException(422,'Informe o formato inválido')
    if format=='zip' and kind!='cierre':raise HTTPException(422,'ZIP reservado al expediente de cierre')
    if kind!='mayor' and (account_id is not None or include_children):raise HTTPException(422,'Filtro de cuenta reservado al mayor')
    if kind!='estados' and (compare_year_id is not None or compare_end is not None):raise HTTPException(422,'Comparativo reservado a estados financieros')
    if compare_end is not None and compare_year_id is None:raise HTTPException(422,'Selecciona ejercicio comparativo')
    with db() as c:
        c.execute('BEGIN');u=auth(c,r);permit(c,u,co,'contabilidad')
        y=get_year(c,co,year_id);company=one(c,'SELECT name,tax_id FROM companies WHERE id=?',(co,))
        d,sheets,data=payload(c,co,kind,year_id,start,end,center_id,as_of,account_id,include_children,level,compare_year_id,compare_end)
        count=sum(len(s['rows']) for s in sheets)
        if count>MAX_ROWS:raise HTTPException(422,'Demasiadas filas; acota el informe')
        meta={'informe':TITLES[kind],'empresa':company['name'],'NIF':company['tax_id'],'ejercicio':y['label'],'empresa_id':co,'ejercicio_id':year_id,
            'desde':d.get('start',y['start_date']),'hasta':d.get('end',y['end_date']),'corte':d.get('as_of','No aplicable'),
            'centro':center_id if center_id is not None else 'Todos','generado_utc':datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'estado':'INTERNO NO OFICIAL','moneda':'EUR','filas':count,'huella_datos_sha256':digest_bytes(canonical(data).encode('utf-8'))}
        if kind=='mayor':
            a=one(c,'SELECT code,name FROM accounting_accounts WHERE company_id=? AND id=?',(co,account_id))
            meta['cuenta']=a['code']+' · '+a['name'];meta['incluye_subcuentas']=str(include_children)
        if kind=='balance':meta['agrupacion']=level;meta['cuadrado']=str(d['balanced']);meta['anomalias']=len(d['anomalies'])
        if kind=='estados':
            meta['clasificacion_completa']=str(d['complete_mapping']);meta['archivo_previo_al_cierre']=str(d.get('archived_preclose',False))
            if data['comparison']:
                v=data['comparison'];meta['comparativo']=str(v['year_id'])+' · '+v['start']+' a '+v['end']+' · corte '+str(v['as_of']);meta['comparativo_clasificacion_completa']=str(v['complete_mapping'])
        if kind=='fiscal':meta['pendientes']=len(d['pending']);meta['incidencias']=len(d['issues'])
        if kind=='cierre':meta['corte']='Pre-cierre '+str(d['as_of'])+' / diario '+str(data['journal_scope']['as_of'])
    if format=='xlsx':body=xlsx(meta,sheets);media='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    elif format=='pdf':body=pdf(meta,sheets);media='application/pdf'
    else:
        files={'datos.json':canonical(data).encode('utf-8'),'informes.xlsx':xlsx(meta,sheets)}
        if count<=PDF_ROWS:files['informe.pdf']=pdf(meta,sheets)
        manifest={'metadata':meta,'files':{k:{'sha256':digest_bytes(v),'bytes':len(v)} for k,v in files.items()},'note':'Expediente documental, no copia restaurable de base de datos. Huellas no firmadas.'}
        files['manifest.json']=canonical(manifest).encode('utf-8')
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in files.items():z.writestr(k,v)
        body=b.getvalue();media='application/zip'
    return Response(body,media_type=media,headers={'Content-Disposition':f'attachment; filename="ERP360-{kind}-{year_id}.{format}"','Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
