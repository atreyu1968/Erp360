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
  for k in ('pedido','albaran','factura_borrador'):
   ids.append(q(a,'POST',pa+'/documents/'+str(ids[-1])+'/convert',{})['id'])
  trace=q(a,'GET',root)['items'][0]['documents']
  self.assertEqual([x['kind'] for x in trace],['presupuesto','pedido','albaran','factura_borrador'])
  self.assertEqual([x['id'] for x in trace],ids)
  self.assertTrue(all(x['base_cents']==20000 for x in trace))
  q(a,'POST',root,{**d,'quotation_id':ids[1]},status=409)
  uid=q(a,'POST',pa+'/users',{'email':'crm-sales@example.org','password':base.PW,'role':'consulta'})['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='read';per['clientes']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'POST','/api/login',{'email':'crm-sales@example.org','password':base.PW})
  q(v,'GET',root,status=403)
  per['ventas']='read';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  self.assertEqual(q(v,'GET',root)['count'],1)
  q(v,'POST',root2,d,status=403)
  q(a,'PUT',pa+'/crm/scope-policy',dict(mode='assigned',revision=0,reason='Restringir'))
  q(v,'GET',root,status=404)
  q(b,'GET',root,status=403)
  q(a,'POST',root+'/'+str(j)+'/revoke',dict(revision=1,reason='Rectificar vínculo'))
  self.assertEqual(q(a,'GET',root)['count'],0)
  self.assertEqual(len(q(a,'GET',root+'/history')['items']),2)
  q(a,'POST',root2,{**d,'revision':2})
  self.assertEqual(q(a,'GET',root2)['count'],1)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_sales_links WHERE quotation_id=?',(j,))
