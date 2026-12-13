"""FUN-05: multi-chain campaign contribution and incomplete coverage."""
import test_v03 as base
import test_accounting_documents as external
from integrity_report import inspect

class CampaignMultiChain(base.V03):
 def test_campaign_cost_once_and_partial_coverage(self):
  q=self.req;a=self.a;pa=self.pa
  _,chart,customer,_,product,day=external.ExternalDocuments.fixtures(self)
  warehouse=q(a,'POST',pa+'/warehouses',dict(code='AUD-CRM',name='Almacén ensayo'))['id']
  for cost in ('40','60'):
   q(a,'POST',pa+'/stock-move',dict(kind='entrada',warehouse_id=warehouse,product_id=product,quantity='1',unit_cost=cost,reason='Entrada ficticia'))
  series=q(a,'POST',pa+'/billing/series',dict(code='AUD-CRM',label='Serie ensayo',year=int(day[:4]),kind='ordinaria'))['id']
  admin=q(a,'GET',pa+'/users')[0]['id']
  with base.erp.db() as db:
   db.execute("UPDATE contacts SET email='audit-campaign@example.org' WHERE id=?",(customer,))
  q(a,'PUT',pa+'/crm/communications/cliente/'+str(customer)+'/email',dict(revision=0,state='documented',evidence='Referencia ficticia',reason='Alta'))
  criteria=dict(audience='clientes',q='audit-campaign@example.org',city='',province='',country='',source='',prospect_state='all',contact_method='email',exclude_blocked=True)
  segment=q(a,'POST',pa+'/crm/segments',dict(code='AUD-CRM',name='Segmento ensayo',criteria=criteria,active=True,reason='Alta'))['id']
  d=dict(code='AUD-CRM',name='Campaña ensayo',objective='Prueba',channel='email',start_date='2020-01-01',end_date='2099-12-31',budget_cents=5000,center_id=None,owner_id=admin,state='borrador',reason='Alta')
  camp=q(a,'POST',pa+'/crm/campaigns',d)['id'];cr=pa+'/crm/campaigns/'+str(camp)
  q(a,'POST',cr+'/recipients/import',dict(segment_id=segment,segment_revision=1,campaign_revision=1,channel='email',reason='Preparar'))
  rec=q(a,'GET',cr+'/recipients')['items'][0]['id']
  d={k:v for k,v in d.items() if k!='code'}
  q(a,'PUT',cr,{**d,'revision':1,'state':'planificada'})
  q(a,'PUT',cr,{**d,'revision':2,'state':'activa'})
  q(a,'POST',cr+'/actions',dict(recipient_row_id=rec,campaign_revision=3,request_key='audit-crm-action-001',date=day,direction='saliente',outcome='contactado',note='Registro ficticio',reviewed=True))
  expense=dict(campaign_revision=3,request_key='audit-crm-cost-001',date=day,category='publicidad',description='Publicidad ficticia',reference='',amount_cents=2500)
  q(a,'POST',cr+'/costs',expense)
  chains=[]
  for n in (1,2):
   opp=q(a,'POST',pa+'/crm/opportunities',dict(title='Oportunidad '+str(n),amount_cents=10000,probability_bp=5000,expected_close=day,stage='deteccion',reason='Alta',prospect_id=None,contact_id=customer))['id']
   quote=q(a,'POST',pa+'/documents',dict(kind='presupuesto',contact_id=customer,date=day,lines=[dict(product_id=product,quantity='1')]))['id']
   root=pa+'/crm/opportunities/'+str(opp)+'/sales'
   q(a,'POST',root,dict(quotation_id=quote,revision=0,reason='Origen'))
   q(a,'POST',root,dict(quotation_id=quote,revision=0,reason='Duplicado'),409)
   src=quote
   for kind in ('pedido','albaran','factura_borrador'):
    src=q(a,'POST',pa+'/documents/'+str(src)+'/convert',{})['id']
    if kind=='albaran':
     q(a,'POST',pa+'/documents/'+str(src)+'/dispatch',dict(warehouse_id=warehouse,trace_mode='ordinary'))
   prep=q(a,'POST',pa+'/billing/preparations',dict(source_id=src,series_id=series))['id']
   invoice=external.ExternalDocuments.payload(self,chart,customer,product,day)
   invoice.update(withholding=0,total=10700,preparation_id=prep,series='AUD-CRM',number=str(n))
   invoice['lines'][0].update(gross=10000,discount=0)
   eid,h=external.ExternalDocuments.register(self,invoice,'audit-crm-invoice-'+str(n))
   q(a,'POST',pa+'/accounting/external-documents/'+str(eid)+'/post',dict(confirm=True,data_hash=h,request_key='audit-crm-post-'+str(n)))
   q(a,'POST',cr+'/attribution',dict(revision=0,campaign_revision=3,opportunity_id=opp,recipient_row_id=rec,reason='Atribución'))
   movement=q(a,'GET',root)['items'][0]['logistics']['dispatch']['movements'][0]['id']
   chains.append((opp,quote,movement))
  url=pa+'/crm/profitability?campaign_id='+str(camp)
  report=q(a,'GET',url)
  self.assertEqual(report['count'],2)
  self.assertEqual(report['campaign']['attributed_opportunities'],2)
  self.assertEqual(report['campaign']['opportunities_without_chain'],0)
  self.assertEqual(report['campaign']['net_cost_cents'],2500)
  for method in ('fifo','pmp'):
   t=report['totals']['methods'][method]
   self.assertEqual((t['covered'],t['base_cents'],t['cost_cents'],t['margin_cents'],t['margin_bp']),(2,20000,10000,10000,5000))
   self.assertTrue(t['complete'])
   self.assertEqual(report['campaign']['methods'][method]['contribution_cents'],7500)
  for dim in ('cliente','centro','comercial','campana'):
   for offset in (0,1):
    page=q(a,'GET',url+'&group_by='+dim+'&page_size=1&offset='+str(offset))
    self.assertEqual(len(page['items']),1)
    self.assertEqual(page['totals'],report['totals'])
    self.assertEqual(page['campaign']['methods'],report['campaign']['methods'])
  q(self.b,'GET',url,status=403)
  q(a,'POST',pa+'/returns',dict(movement_id=chains[0][2],quantity='0.5',reason='Devolución ficticia',request_key='audit-crm-return-001'))
  after=q(a,'GET',url)
  self.assertEqual(after['count'],2)
  self.assertEqual(after['totals']['states'],{'devolucion_pendiente_conciliar':1,'margen_disponible':1})
  for method,expected in [('fifo',4000),('pmp',5000)]:
   t=after['totals']['methods'][method]
   self.assertEqual((t['covered'],t['coverage_bp'],t['margin_cents']),(1,5000,expected))
   self.assertFalse(t['complete'])
   self.assertIsNone(after['campaign']['methods'][method]['contribution_cents'])
  self.assertEqual(after['campaign']['net_cost_cents'],2500)
  self.assertTrue(inspect(base.erp.DB)['ok'])
