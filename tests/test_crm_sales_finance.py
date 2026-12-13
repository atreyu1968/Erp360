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
  q(self.b,'GET',mp,status=403)
  q(self.b,'GET',root,status=403)
