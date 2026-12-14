"""CRM financial trace against actual ERP accounting and receipt operations."""
import test_v03 as base
import test_accounting_documents as external

class FinancialTrace(base.V03):
 def test_posted_invoice_and_net_receipts(self):
  q=self.req;a=self.a;pa=self.pa
  y,chart,c,s,p,day=external.ExternalDocuments.fixtures(self)
  j=q(a,'POST',pa+'/documents',dict(kind='presupuesto',contact_id=c,lines=[dict(product_id=p,quantity='1')]))['id']
  i=q(a,'POST',pa+'/crm/opportunities',dict(title='Venta financiera',amount_cents=10000,probability_bp=5000,expected_close='2099-12-31',stage='deteccion',reason='Alta',prospect_id=None,contact_id=c))['id']
  root=pa+'/crm/opportunities/'+str(i)+'/sales'
  q(a,'POST',root,dict(quotation_id=j,revision=0,reason='Origen'))
  mp=root+'/'+str(j)+'/margin'
  self.assertEqual(q(a,'GET',mp)['state'],'sin_expedicion')
  src=j;ids=[]
  for k in ('pedido','albaran','factura_borrador'):
   src=q(a,'POST',pa+'/documents/'+str(src)+'/convert',{})['id'];ids.append(src)
  w=q(a,'POST',pa+'/warehouses',dict(code='MARGIN',name='Almacén margen'))['id']
  for cost in ('40','60'):
   q(a,'POST',pa+'/stock-move',dict(kind='entrada',warehouse_id=w,product_id=p,quantity='1',unit_cost=cost,reason='Entrada valorada'))
  q(a,'POST',pa+'/documents/'+str(ids[1])+'/dispatch',dict(warehouse_id=w,trace_mode='ordinary'))
  m=q(a,'GET',mp)
  self.assertEqual(m['state'],'sin_factura_contabilizada')
  self.assertEqual(m['methods']['fifo']['dispatch_cost_cents'],4000)
  self.assertEqual(m['methods']['pmp']['dispatch_cost_cents'],5000)
  self.assertIsNone(m['methods']['fifo']['margin_cents'])
  sid=q(a,'POST',pa+'/billing/series',dict(code='CRM-F',label='Serie CRM',year=int(day[:4]),kind='ordinaria'))['id']
  prep=q(a,'POST',pa+'/billing/preparations',dict(source_id=src,series_id=sid))['id']
  def fin():return q(a,'GET',root)['items'][0]['finance']
  self.assertEqual(fin()['state'],'preparada_no_fiscal')
  d=external.ExternalDocuments.payload(self,chart,c,p,day)
  d.update(withholding=0,total=10700,preparation_id=prep)
  d['lines'][0].update(gross=10000,discount=0)
  eid,h=external.ExternalDocuments.register(self,d,'crm-financial-document-001')
  f=fin();self.assertEqual(f['state'],'externa_registrada')
  self.assertEqual(f['external']['total_cents'],10700)
  self.assertIsNone(f['treasury'])
  q(a,'POST',pa+'/accounting/external-documents/'+str(eid)+'/post',dict(confirm=True,data_hash=h,request_key='crm-financial-post-001'))
  f=fin();self.assertEqual(f['state'],'contabilizada')
  m=q(a,'GET',mp)
  self.assertEqual(m['state'],'margen_disponible')
  self.assertEqual(m['posted_base_cents'],10000)
  self.assertEqual((m['methods']['fifo']['margin_cents'],m['methods']['pmp']['margin_cents']),(6000,5000))
  self.assertEqual(m['methods']['fifo']['margin_bp'],6000)
  # Actual campaign attribution, costs and grouped coverage share the same margin engine.
  report=pa+'/crm/profitability'
  for dim in ('cliente','comercial','centro','campana'):
   r=q(a,'GET',report+'?group_by='+dim)
   self.assertEqual(r['totals']['chains'],1)
   self.assertEqual(r['totals']['methods']['fifo']['margin_cents'],6000)
   self.assertTrue(r['totals']['methods']['fifo']['complete'])
   self.assertEqual(len(r['groups']),1)
  self.assertEqual(q(a,'GET',report)['groups'][0]['id'],c)
  unified=pa+'/crm/dashboard/integrated'
  combined=q(a,'GET',unified)
  self.assertIsNone(combined['budget'])
  self.assertEqual(combined['profitability']['totals']['methods']['fifo']['margin_cents'],6000)
  self.assertEqual(combined['profitability']['totals']['methods']['pmp']['margin_cents'],5000)
  from io import BytesIO
  from openpyxl import load_workbook
  response=a.get(unified+'/export?format=xlsx')
  self.assertEqual(response.status_code,200)
  workbook=load_workbook(BytesIO(response.content))
  self.assertEqual(workbook['Rentabilidad resumen']['H2'].value,60)
  self.assertEqual(workbook['Rentabilidad resumen']['H3'].value,50)
  q(self.b,'GET',unified,status=403)
  admin=q(a,'GET',pa+'/users')[0]['id']
  with base.erp.db() as db:
   db.execute("UPDATE contacts SET email='crm-profit@example.org' WHERE id=?",(c,))
  q(a,'PUT',pa+'/crm/communications/cliente/'+str(c)+'/email',dict(revision=0,state='documented',evidence='Referencia',reason='Alta'))
  criteria=dict(audience='clientes',q='crm-profit@example.org',city='',province='',country='',source='',prospect_state='all',contact_method='email',exclude_blocked=True)
  seg=q(a,'POST',pa+'/crm/segments',dict(code='SEG-PROFIT',name='Segmento',criteria=criteria,active=True,reason='Alta'))['id']
  d=dict(code='MKT-PROFIT',name='Campaña margen',objective='Prueba',channel='email',start_date='2020-01-01',end_date='2099-12-31',budget_cents=5000,center_id=None,owner_id=admin,state='borrador',reason='Alta')
  camp=q(a,'POST',pa+'/crm/campaigns',d)['id'];cr=pa+'/crm/campaigns/'+str(camp)
  q(a,'POST',cr+'/recipients/import',dict(segment_id=seg,segment_revision=1,campaign_revision=1,channel='email',reason='Preparar'))
  rec=q(a,'GET',cr+'/recipients')['items'][0]['id']
  d={k:v for k,v in d.items() if k!='code'}
  q(a,'PUT',cr,{**d,'revision':1,'state':'planificada'})
  q(a,'PUT',cr,{**d,'revision':2,'state':'activa'})
  q(a,'POST',cr+'/actions',dict(recipient_row_id=rec,campaign_revision=3,request_key='crm-profit-action-001',date=day,direction='saliente',outcome='contactado',note='Registro',reviewed=True))
  q(a,'POST',cr+'/attribution',dict(revision=0,campaign_revision=3,opportunity_id=i,recipient_row_id=rec,reason='Atribución'))
  q(a,'POST',cr+'/costs',dict(campaign_revision=3,request_key='crm-profit-cost-001',date=day,category='publicidad',description='Publicidad',reference='',amount_cents=1500))
  report_campaign=report+'?campaign_id='+str(camp)
  r=q(a,'GET',report_campaign)
  self.assertEqual(r['campaign']['net_cost_cents'],1500)
  self.assertEqual(r['campaign']['methods']['fifo']['contribution_cents'],4500)
  self.assertEqual(r['campaign']['methods']['pmp']['contribution_cents'],3500)
  self.assertEqual(r['campaign']['methods']['fifo']['contribution_to_campaign_cost_bp'],30000)
  # Missing sales chain must prevent a complete campaign contribution.
  extra=q(a,'POST',pa+'/crm/opportunities',dict(title='Sin cadena',amount_cents=10000,probability_bp=5000,expected_close='2099-12-31',stage='deteccion',reason='Alta',prospect_id=None,contact_id=c))['id']
  q(a,'POST',cr+'/attribution',dict(revision=0,campaign_revision=3,opportunity_id=extra,recipient_row_id=rec,reason='Otra atribución'))
  r=q(a,'GET',report_campaign)
  self.assertEqual(r['campaign']['opportunities_without_chain'],1)
  self.assertIsNone(r['campaign']['methods']['fifo']['contribution_cents'])
  q(a,'POST',cr+'/attribution/'+str(extra)+'/revoke',dict(revision=1,campaign_revision=3,reason='Revocar'))
  self.assertEqual(q(a,'GET',report_campaign)['campaign']['methods']['fifo']['contribution_cents'],4500)
  q(self.b,'GET',report,status=403)

  self.assertEqual(f['treasury']['state'],'sin_confirmar')
  self.assertIsNone(f['treasury']['pending_cents'])
  path=pa+'/treasury/portfolio/documents/'+str(eid)
  x=q(a,'GET',path)
  q(a,'POST',path+'/admit',dict(request_key='crm-financial-admit-001',confirm_unpaid=True,document_hash=x['data_hash'],journal_hash=x['posted_hash'],evidence='Revisión',due_date=day))
  self.assertEqual(fin()['treasury']['pending_cents'],10700)
  cash=q(a,'POST',pa+'/accounting/accounts',dict(code='57000001',name='Caja'))['id']
  tid=q(a,'POST',pa+'/treasury/accounts',dict(code='CAJA',name='Caja',kind='caja',account_id=cash))['id']
  mid=q(a,'POST',pa+'/treasury/methods',dict(code='EF',name='Efectivo',kind='efectivo',treasury_id=tid))['id']
  ep=pa+'/treasury/receipts'
  payload=dict(date=day,treasury_id=tid,method_id=mid,reference='CRM-REC',evidence='Recibo firmado',allocations=[dict(document_id=eid,maturity_revision=0,ordinal=1,amount=3000)])
  v=q(a,'POST',ep+'/preview',payload)
  rid=q(a,'POST',ep,{**payload,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'crm-financial-receipt-001'})['id']
  t=fin()['treasury'];self.assertEqual((t['paid_cents'],t['pending_cents'],t['settlement_status']),(3000,7700,'parcial'))
  # Verify server-side projections for a reader with gradually extended module access.
  uid=q(a,'POST',pa+'/users',dict(email='financial-scope@example.org',password=base.PW,role='consulta'))['id']
  reader=self.v
  q(reader,'POST','/api/login',dict(email='financial-scope@example.org',password=base.PW))
  rights={k:'none' for k in base.erp.MODULES}
  rights.update(crm='read',clientes='read',ventas='read')
  def refresh():q(a,'PUT',pa+'/users/'+str(uid),dict(role='consulta',permissions=rights))
  def item():return q(reader,'GET',root)['items'][0]
  refresh()
  self.assertIsNone(item()['finance']);self.assertIsNone(item()['logistics'])
  rights['facturacion']='read';refresh()
  self.assertEqual(item()['finance']['preparation']['id'],prep)
  self.assertIsNone(item()['finance']['external']);self.assertIsNone(item()['finance']['treasury'])
  rights['contabilidad']='read';refresh()
  self.assertEqual(item()['finance']['external']['id'],eid)
  self.assertIsNone(item()['finance']['treasury'])
  rights['tesoreria']='read';refresh()
  self.assertEqual(item()['finance']['treasury']['paid_cents'],3000)
  rights['almacen']='read';refresh()
  self.assertIsNotNone(item()['logistics']['dispatch'])
  q(reader,'GET',mp,status=403)
  rights.update(gestion='read',compras='read');refresh()
  self.assertEqual(q(reader,'GET',mp)['methods']['fifo']['margin_cents'],6000)
  rights['tesoreria']='none';refresh()
  self.assertIsNone(item()['finance']['treasury'])
  rights['contabilidad']='none';refresh()
  self.assertIsNone(item()['finance']['external'])
  q(reader,'GET',mp,status=403)
  rights['ventas']='none';refresh()
  q(reader,'GET',root,status=403)
  rpath=ep+'/'+str(rid)+'/reverse';payload=dict(date=day,reference='CRM-RECT',reason='Rectificación')
  v=q(a,'POST',rpath+'/preview',payload)
  q(a,'POST',rpath,{**payload,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'crm-financial-reversal-001'})
  t=fin()['treasury'];self.assertEqual((t['paid_cents'],t['pending_cents']),(0,10700))
  # Unallocated movements prevent a confirmed individual balance.
  ep=pa+'/accounting/journal'
  jid=q(a,'POST',ep,dict(request_key='crm-financial-manual-001',date=day,description='Cobro sin asignar',lines=[dict(account_id=chart['572'],debit=100,credit=0),dict(account_id=x['account_id'],debit=0,credit=100)]))['id']
  q(a,'POST',ep+'/'+str(jid)+'/post',dict(request_key='crm-financial-manual-post',revision=0))
  t=fin()['treasury'];self.assertEqual(t['state'],'por_revisar')
  self.assertIsNone(t['pending_cents']);self.assertIsNone(t['paid_cents'])
  movement=q(a,'GET',root)['items'][0]['logistics']['dispatch']['movements'][0]['id']
  q(a,'POST',pa+'/returns',dict(movement_id=movement,quantity='0.5',reason='Devolución parcial',request_key='crm-margin-return-001'))
  m=q(a,'GET',mp)
  self.assertEqual(m['state'],'devolucion_pendiente_conciliar')
  self.assertEqual(m['returned_quantity'],500)
  self.assertEqual(m['methods']['fifo']['return_cost_cents'],2000)
  self.assertEqual(m['methods']['pmp']['net_cost_cents'],2500)
  self.assertIsNone(m['methods']['fifo']['margin_cents'])
  r=q(a,'GET',report_campaign)
  self.assertEqual(r['totals']['methods']['fifo']['covered'],0)
  self.assertIsNone(r['totals']['methods']['fifo']['margin_cents'])
  self.assertIsNone(q(a,'GET',unified)['profitability']['totals']['methods']['fifo']['margin_cents'])
  self.assertIsNone(r['campaign']['methods']['fifo']['contribution_cents'])
  q(self.b,'GET',mp,status=403)
  q(self.b,'GET',root,status=403)

 def test_purchase_receipt_to_crm_sale_and_supplier_payment(self):
  """Real receipt costs, source-linked external invoices and both treasury directions."""
  q=self.req;a=self.a;pa=self.pa
  y,chart,c,s,p,day=external.ExternalDocuments.fixtures(self)
  w=q(a,'POST',pa+'/warehouses',dict(code='CHAIN',name='Almacén circuito'))['id']
  def purchase(price):
   return q(a,'POST',pa+'/purchases',dict(supplier_id=s,warehouse_id=w,lines=[dict(product_id=p,quantity='2',price=price,tax='7')]))['id']
  first=purchase('40');second=purchase('60')
  path=pa+'/purchases/'+str(first)
  line=q(a,'GET',path)['lines'][0]['id']
  invoice=external.ExternalDocuments.payload(self,chart,s,p,day,False)
  invoice.update(number='CHAIN-P',withholding=0,total=8560,purchase_order_id=first)
  invoice['lines'][0].update(gross=8000,discount=0,base=8000,tax_amount=560)
  ep=pa+'/accounting/external-documents'
  self.assertEqual(q(a,'GET',pa+'/stock'),[])
  q(a,'POST',ep+'/preview',invoice,409)
  receipt=dict(request_key='chain-receive-first-001',reference='ALB-CHAIN-1',lines=[dict(line_id=line,quantity='1')])
  q(a,'POST',path+'/receipts',receipt)
  self.assertTrue(q(a,'POST',path+'/receipts',receipt)['replayed'])
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],1000)
  q(a,'POST',ep+'/preview',invoice,409)
  q(a,'POST',path+'/receipts',{**receipt,'request_key':'chain-receive-first-002','reference':'ALB-CHAIN-2'})
  self.assertEqual(q(a,'GET',path)['status'],'recibido')
  q(a,'POST',pa+'/purchases/'+str(second)+'/receive')
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],4000)
  v=q(a,'GET',pa+'/valuation')
  self.assertEqual((v['fifo_total'],v['pmp_total']),(20000,20000))
  # Supplier external invoice is accepted only after receipt of the complete matching order.
  payable,h=external.ExternalDocuments.register(self,invoice,'chain-supplier-invoice-001')
  q(a,'POST',ep+'/'+str(payable)+'/post',dict(confirm=True,data_hash=h,request_key='chain-supplier-post-001'))
  # Accounting the invoice must not generate another physical receipt.
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],4000)
  quote=q(a,'POST',pa+'/documents',dict(kind='presupuesto',contact_id=c,lines=[dict(product_id=p,quantity='1')]))['id']
  opportunity=dict(title='Circuito Local integrado',amount_cents=10000,probability_bp=5000,expected_close=day,stage='deteccion',reason='Alta',prospect_id=None,contact_id=c)
  # Detection is an open stage. A probability of 100% is reserved for a won opportunity.
  q(a,'POST',pa+'/crm/opportunities',{**opportunity,'probability_bp':10000},422)
  opp=q(a,'POST',pa+'/crm/opportunities',opportunity)['id']
  root=pa+'/crm/opportunities/'+str(opp)+'/sales'
  q(a,'POST',root,dict(quotation_id=quote,revision=0,reason='Origen'))
  order=q(a,'POST',pa+'/documents/'+str(quote)+'/convert',{})['id']
  q(a,'POST',pa+'/documents/'+str(order)+'/reserve',dict(warehouse_id=w,trace_mode='ordinary'))
  row=q(a,'GET',pa+'/stock')[0]
  self.assertEqual((row['quantity'],row['reserved_qty']),(4000,1000))
  delivery=q(a,'POST',pa+'/documents/'+str(order)+'/convert',{})['id']
  q(a,'POST',pa+'/documents/'+str(delivery)+'/dispatch',dict(warehouse_id=w,trace_mode='ordinary'))
  row=q(a,'GET',pa+'/stock')[0]
  self.assertEqual((row['quantity'],row['reserved_qty']),(3000,0))
  q(a,'POST',pa+'/documents/'+str(delivery)+'/dispatch',dict(warehouse_id=w,trace_mode='ordinary'),409)
  src=q(a,'POST',pa+'/documents/'+str(delivery)+'/convert',{})['id']
  sid=q(a,'POST',pa+'/billing/series',dict(code='CHAIN-F',label='Serie circuito',year=int(day[:4]),kind='ordinaria'))['id']
  prep=q(a,'POST',pa+'/billing/preparations',dict(source_id=src,series_id=sid))['id']
  sale=external.ExternalDocuments.payload(self,chart,c,p,day)
  sale.update(number='CHAIN-S',withholding=0,total=10700,preparation_id=prep)
  sale['lines'][0].update(gross=10000,discount=0)
  receivable,h=external.ExternalDocuments.register(self,sale,'chain-customer-invoice-001')
  q(a,'POST',ep+'/'+str(receivable)+'/post',dict(confirm=True,data_hash=h,request_key='chain-customer-post-001'))
  margin=q(a,'GET',root+'/'+str(quote)+'/margin')
  self.assertEqual(margin['state'],'margen_disponible')
  self.assertEqual((margin['methods']['fifo']['margin_cents'],margin['methods']['pmp']['margin_cents']),(6000,5000))
  v=q(a,'GET',pa+'/valuation')
  self.assertEqual((v['fifo_total'],v['pmp_total']),(16000,15000))
  cash=q(a,'POST',pa+'/accounting/accounts',dict(code='57000001',name='Caja circuito'))['id']
  tid=q(a,'POST',pa+'/treasury/accounts',dict(code='CHAIN-CASH',name='Caja circuito',kind='caja',account_id=cash))['id']
  mid=q(a,'POST',pa+'/treasury/methods',dict(code='CHAIN-EF',name='Efectivo',kind='efectivo',treasury_id=tid))['id']
  for document,amount,route in [(payable,8560,'payments'),(receivable,10700,'receipts')]:
   port=pa+'/treasury/portfolio/documents/'+str(document)
   x=q(a,'GET',port)
   q(a,'POST',port+'/admit',dict(request_key='chain-admit-'+route,confirm_unpaid=True,document_hash=x['data_hash'],journal_hash=x['posted_hash'],evidence='Revisión circuito',due_date=day))
   self.assertEqual(q(a,'GET',port)['pending'],amount)
   payload=dict(date=day,treasury_id=tid,method_id=mid,reference='CHAIN-'+route,evidence='Justificante sintético',allocations=[dict(document_id=document,maturity_revision=0,ordinal=1,amount=amount)])
   target=pa+'/treasury/'+route
   v=q(a,'POST',target+'/preview',payload)
   req={**payload,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'chain-settle-'+route}
   first_result=q(a,'POST',target,req)
   self.assertEqual(q(a,'POST',target,req)['id'],first_result['id'])
   self.assertEqual(q(a,'GET',port)['pending'],0)
  self.assertEqual(q(a,'GET',pa+'/treasury/balances?year_id='+str(y))['total_mapped'],2140)
  fin=q(a,'GET',root)['items'][0]['finance']['treasury']
  self.assertEqual((fin['paid_cents'],fin['pending_cents']),(10700,0))
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],3000)
  q(self.b,'GET',root,status=403)
  self.assertEqual(q(self.b,'GET',self.pb+'/stock'),[])
  from integrity_report import inspect
  report=inspect(base.erp.DB)
  self.assertTrue(report['ok'],report)

 def test_profitability_pagination_over_previous_limit(self):
  q=self.req;a=self.a;pa=self.pa;co=int(pa.rsplit('/',1)[1])
  cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente volumen'))['id']
  uid=q(a,'GET',pa+'/users')[0]['id']
  day=__import__('datetime').date.today().isoformat()
  # Synthetic quotations with no dispatched stock are valid uncovered chains.
  with base.erp.db() as c:
   c.execute('BEGIN IMMEDIATE')
   oid=c.execute('INSERT INTO crm_opportunities(company_id,contact_id,created_by) VALUES(?,?,?)',(co,cid,uid)).lastrowid
   c.execute("""INSERT INTO crm_opportunity_events(company_id,opportunity_id,revision,title,amount_cents,probability_bp,expected_close,stage,reason,actor)
    VALUES(?,?,1,'Volumen',10000,5000,?,'deteccion','Alta',?)""",(co,oid,day,uid))
   for n in range(225):
    j=c.execute("INSERT INTO documents(company_id,kind,contact_id,date,created_by) VALUES(?,'presupuesto',?,?,?)",(co,cid,day,uid)).lastrowid
    c.execute("INSERT INTO crm_sales_links(company_id,quotation_id,revision,opportunity_id,state,reason,actor) VALUES(?,?,1,?,'linked','Alta',?)",(co,j,oid,uid))
  root=pa+'/crm/profitability'
  pages=[q(a,'GET',root+'?offset='+str(offset)) for offset in (0,100,200)]
  self.assertEqual([len(x['items']) for x in pages],[100,100,25])
  self.assertEqual(len({i['quotation_id'] for x in pages for i in x['items']}),225)
  for p in pages:
   self.assertEqual(p['count'],225)
   self.assertEqual(p['totals'],pages[0]['totals'])
   self.assertEqual(p['groups'],pages[0]['groups'])
   self.assertEqual(p['totals']['chains'],225)
   self.assertIsNone(p['totals']['methods']['fifo']['margin_cents'])
  self.assertEqual(q(a,'GET',root+'?offset=225')['items'],[])
  q(a,'GET',root+'?offset=-1',status=422)
  q(a,'GET',root+'?page_size=101',status=422)
  q(self.b,'GET',root+'?offset=100',status=403)
  integrated=q(a,'GET',pa+'/crm/dashboard/integrated')['profitability']
  self.assertEqual(integrated['totals']['chains'],225)
  self.assertNotIn('items',integrated)

 def complete_chain_benchmark(self,size=12,repeats=1):
  """Create real application records in the disposable V03 database, never issue fiscal invoices."""
  from time import perf_counter
  from crm_benchmark import measure
  from crm_profitability import build
  from integrity_report import inspect
  if not 1<=size<=2000 or not 1<=repeats<=10:raise ValueError('Benchmark bounds')
  q=self.req;a=self.a;pa=self.pa;co=int(pa.rsplit('/',1)[1])
  start=perf_counter()
  _,chart,c,_,p,day=external.ExternalDocuments.fixtures(self)
  warehouse=q(a,'POST',pa+'/warehouses',dict(code='BENCH',name='Almacén sintético'))['id']
  q(a,'POST',pa+'/stock-move',dict(kind='entrada',warehouse_id=warehouse,product_id=p,quantity=str(size),unit_cost='40',reason='Existencias sintéticas'))
  series=q(a,'POST',pa+'/billing/series',dict(code='BENCH',label='Serie sintética',year=int(day[:4]),kind='ordinaria'))['id']
  for n in range(size):
   j=q(a,'POST',pa+'/documents',dict(kind='presupuesto',contact_id=c,lines=[dict(product_id=p,quantity='1')]))['id']
   i=q(a,'POST',pa+'/crm/opportunities',dict(title='Cadena sintética '+str(n),amount_cents=10000,probability_bp=5000,expected_close=day,stage='deteccion',reason='Alta',prospect_id=None,contact_id=c))['id']
   q(a,'POST',pa+'/crm/opportunities/'+str(i)+'/sales',dict(quotation_id=j,revision=0,reason='Origen sintético'))
   src=j
   for kind in ('pedido','albaran','factura_borrador'):
    src=q(a,'POST',pa+'/documents/'+str(src)+'/convert',{})['id']
    if kind=='albaran':q(a,'POST',pa+'/documents/'+str(src)+'/dispatch',dict(warehouse_id=warehouse,trace_mode='ordinary'))
   prep=q(a,'POST',pa+'/billing/preparations',dict(source_id=src,series_id=series))['id']
   d=external.ExternalDocuments.payload(self,chart,c,p,day)
   d.update(withholding=0,total=10700,preparation_id=prep,series='BENCH',number=str(n+1))
   d['lines'][0].update(gross=10000,discount=0)
   eid,h=external.ExternalDocuments.register(self,d,'benchmark-invoice-%06d'%n)
   q(a,'POST',pa+'/accounting/external-documents/'+str(eid)+'/post',dict(confirm=True,data_hash=h,request_key='benchmark-post-%06d'%n))
  setup_seconds=round(perf_counter()-start,3)
  with base.erp.db() as db:
   db.execute('BEGIN')
   report,metrics=measure(db,lambda:build(db,co),repeats)
  self.assertEqual(report['count'],size)
  self.assertEqual(report['totals']['chains'],size)
  self.assertEqual(report['totals']['states'],{'margen_disponible':size})
  for method in ('fifo','pmp'):
   totals=report['totals']['methods'][method]
   self.assertTrue(totals['complete'])
   self.assertEqual((totals['covered'],totals['base_cents'],totals['cost_cents'],totals['margin_cents'],totals['margin_bp']),(size,size*10000,size*4000,size*6000,6000))
  root=pa+'/crm/profitability'
  page=q(a,'GET',root+'?offset='+str(max(0,size-1))+'&page_size=1')
  self.assertEqual(len(page['items']),1)
  self.assertEqual(page['totals'],report['totals'])
  q(self.b,'GET',root,status=403)
  audit=inspect(base.erp.DB)
  self.assertTrue(audit['ok'],audit)
  return {'chains':size,'setup_seconds':setup_seconds,'profitability':metrics,'covered':size,
          'base_cents':size*10000,'cost_cents':size*4000,'margin_cents':size*6000,
          'fifo_pmp_equal':True,'integrity_ok':True}

 def test_complete_chain_benchmark(self):
  print('CRM complete-chain benchmark:',self.complete_chain_benchmark())
