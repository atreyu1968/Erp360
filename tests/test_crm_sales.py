"""CRM sales linkage, conversion trace, permissions and immutable history."""
import sqlite3
import test_v03 as base

class SalesTrace(base.V03):
 def test_sales_trace(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente CRM ventas'))['id']
  other=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Otro cliente'))['id']
  product=q(a,'POST',pa+'/products',dict(sku='CRM-V',name='Artículo CRM',price='100',tax='7'))['id']
  doc=dict(kind='presupuesto',contact_id=cid,lines=[dict(product_id=product,quantity='2')])
  j=q(a,'POST',pa+'/documents',doc)['id']
  other_quote=q(a,'POST',pa+'/documents',{**doc,'contact_id':other})['id']
  op=pa+'/crm/opportunities'
  data=dict(title='Oportunidad CRM ventas',amount_cents=20000,probability_bp=5000,expected_close='2099-12-31',stage='deteccion',reason='Alta',prospect_id=None,contact_id=cid)
  i=q(a,'POST',op,data)['id'];i2=q(a,'POST',op,{**data,'title':'Otra oportunidad'})['id']
  root=op+'/'+str(i)+'/sales';root2=op+'/'+str(i2)+'/sales'
  self.assertEqual(q(a,'GET',root+'/options')['count'],1)
  d=dict(quotation_id=j,revision=0,reason='Presupuesto existente')
  q(a,'POST',root,{**d,'quotation_id':other_quote},status=409)
  q(a,'POST',root,d)
  q(a,'POST',root2,d,status=409)
  q(a,'POST',root2,{**d,'revision':1},status=409)
  self.assertEqual(q(a,'GET',root+'/options')['count'],0)
  first=q(a,'GET',root)['items'][0]
  self.assertTrue(first['consistent'])
  self.assertEqual(first['documents'][0]['total_cents'],21400)
  ids=[j]
  convert=root+'/'+str(j)+'/convert'
  q(a,'POST',convert,dict(revision=1,source_id=other_quote,reason='Ajeno'),status=404)
  q(a,'POST',convert,dict(revision=2,source_id=j,reason='Obsoleto'),status=409)
  for k in ('pedido','albaran','factura_borrador'):
   payload=dict(revision=1,source_id=ids[-1],reason='Avanzar cadena')
   result=q(a,'POST',convert,payload)
   self.assertFalse(result['repeated'])
   self.assertEqual(q(a,'POST',convert,payload),dict(id=result['id'],repeated=True))
   ids.append(result['id'])
  q(a,'POST',convert,dict(revision=1,source_id=ids[-1],reason='No emitir'),status=422)
  self.assertIsNone(q(a,'GET',root)['items'][0]['logistics']['dispatch'])
  w=q(a,'POST',pa+'/warehouses',dict(code='CRM',name='Almacén CRM'))['id']
  q(a,'POST',pa+'/stock-move',dict(kind='entrada',warehouse_id=w,product_id=product,quantity='5',unit_cost='50',reason='Existencias de prueba'))
  q(a,'POST',pa+'/documents/'+str(ids[1])+'/reserve',dict(warehouse_id=w,trace_mode='ordinary'))
  l=q(a,'GET',root)['items'][0]['logistics']
  self.assertTrue(l['active_reservation'])
  self.assertIsNone(l['dispatch'])
  q(a,'POST',pa+'/documents/'+str(ids[2])+'/dispatch',dict(warehouse_id=w,trace_mode='ordinary'))
  l=q(a,'GET',root)['items'][0]['logistics']
  self.assertFalse(l['active_reservation'])
  self.assertEqual(l['dispatch']['movements'][0]['dispatched_qty'],2000)
  self.assertEqual(l['dispatch']['movements'][0]['returned_qty'],0)
  self.assertEqual(q(a,'GET',op+'/'+str(i))['opportunity']['stage'],'deteccion')
  trace=q(a,'GET',root)['items'][0]['documents']
  self.assertEqual([x['kind'] for x in trace],['presupuesto','pedido','albaran','factura_borrador'])
  self.assertEqual([x['id'] for x in trace],ids)
  self.assertTrue(all(x['base_cents']==20000 for x in trace))
  # A commercial draft is not fiscal issuance; preparation must actually exist.
  from datetime import date
  self.assertEqual(q(a,'GET',root)['items'][0]['finance']['state'],'sin_preparar')
  series=q(a,'POST',pa+'/billing/series',dict(code='CRM',label='Serie CRM',kind='ordinaria',year=date.today().year,first_number=1))['id']
  prep=q(a,'POST',pa+'/billing/preparations',dict(source_id=ids[-1],series_id=series))['id']
  fin=q(a,'GET',root)['items'][0]['finance']
  self.assertEqual(fin['state'],'preparada_no_fiscal')
  self.assertEqual(fin['preparation']['id'],prep)
  self.assertEqual(fin['preparation']['totals']['total'],21400)
  self.assertIsNone(fin['external'])
  self.assertIsNone(fin['treasury'])
  # Group two independent draft sources: no full-invoice amount attributed to each.
  group_roots=[];group_sources=[]
  for n in range(2):
   g=q(a,'POST',pa+'/documents',doc)['id'];group_roots.append(g)
   q(a,'POST',root2,dict(quotation_id=g,revision=0,reason='Presupuesto agrupado'))
   for k in ('pedido','albaran','factura_borrador'):
    g=q(a,'POST',pa+'/documents/'+str(g)+'/convert',{})['id']
   group_sources.append(g)
  gp=q(a,'POST',pa+'/billing/group',dict(source_ids=group_sources,series_id=series))['id']
  group=q(a,'GET',root2)['items']
  self.assertEqual(len(group),2)
  for chain in group:
   p=chain['finance']['preparation']
   self.assertEqual(p['id'],gp)
   self.assertTrue(p['shared'])
   self.assertIsNone(p['totals'])
  q(a,'POST',root,{**d,'quotation_id':ids[1]},status=409)
  uid=q(a,'POST',pa+'/users',{'email':'crm-sales@example.org','password':base.PW,'role':'consulta'})['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='read';per['clientes']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'POST','/api/login',{'email':'crm-sales@example.org','password':base.PW})
  q(v,'GET',root,status=403)
  per['ventas']='read';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  read=q(v,'GET',root)
  self.assertEqual(read['count'],1)
  self.assertFalse(read['logistics_access'])
  self.assertIsNone(read['items'][0]['logistics'])
  self.assertIsNone(read['items'][0]['finance'])
  per['facturacion']='read';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  limited=q(v,'GET',root)
  self.assertEqual(limited['items'][0]['finance']['preparation']['id'],prep)
  self.assertFalse(limited['financial_permissions']['contabilidad'])
  self.assertIsNone(limited['items'][0]['finance']['external'])
  q(v,'POST',root2,d,status=403)
  q(a,'PUT',pa+'/crm/scope-policy',dict(mode='assigned',revision=0,reason='Restringir'))
  q(v,'GET',root,status=404)
  q(b,'GET',root,status=403)
  q(a,'POST',root+'/'+str(j)+'/revoke',dict(revision=1,reason='Rectificar vínculo'))
  self.assertEqual(q(a,'GET',root)['count'],0)
  self.assertEqual(len(q(a,'GET',root+'/history')['items']),2)
  q(a,'POST',root2,{**d,'revision':2})
  self.assertEqual(q(a,'GET',root2)['count'],3)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_sales_links WHERE quotation_id=?',(j,))

  from integrity_report import inspect
  report=inspect(base.erp.DB)
  self.assertTrue(report['ok'],report)
