"""Personal workspace resolves the owner from the authenticated session."""
from datetime import date
import test_v03 as base

class Workspace(base.V03):
 def test_personal_workspace(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  admin=q(a,'GET',pa+'/users')[0]['id']
  seller=q(a,'POST',pa+'/users',{'email':'desk@example.org','password':base.PW,'role':'ventas'})['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='write';per['clientes']='read'
  q(a,'PUT',pa+'/users/'+str(seller),{'role':'ventas','permissions':per})
  q(v,'POST','/api/login',{'email':'desk@example.org','password':base.PW})
  t=q(a,'POST',pa+'/crm/teams',dict(code='D',name='Equipo escritorio',center_id=None,leader_id=admin,members=[admin,seller],active=True,reason='Alta'))['id']
  month=date.today().isoformat()[:7]
  for uid,name in ((seller,'Vendedor'),(admin,'Administrador')):
   c=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente '+name))['id']
   ass=dict(team_id=t,owner_id=uid,revision=0,reason='Asignación')
   q(a,'PUT',pa+'/crm/customer-portfolios/'+str(c),ass)
   ep=pa+'/crm/opportunities'
   o=q(a,'POST',ep,dict(title='Oportunidad '+name,amount_cents=10000,probability_bp=5000,expected_close='2099-01-01',stage='deteccion',reason='Alta',prospect_id=None,contact_id=c))['id']
   q(a,'PUT',ep+'/'+str(o)+'/assignment',ass)
   q(a,'POST',pa+'/crm/activities',dict(opportunity_id=o,kind='tarea',title='Actividad '+name,due_date='2000-01-01',state='pendiente',note=''))
   q(a,'PUT',pa+'/crm/teams/goals',dict(month=month,team_id=t,owner_key=uid,revision=0,target_count=2,target_cents=20000,reason='Objetivo'))
  root=pa+'/crm/my-workspace'
  d=q(v,'GET',root+'?month='+month+'&owner_id='+str(admin))
  self.assertEqual([x['name'] for x in d['customers']['items']],['Cliente Vendedor'])
  self.assertEqual([x['title'] for x in d['opportunities']['items']],['Oportunidad Vendedor'])
  self.assertEqual([x['title'] for x in d['activities']['items']],['Actividad Vendedor'])
  self.assertEqual((d['amount_cents'],d['weighted_cents'],d['pending_count'],d['overdue_count']),(10000,5000,1,1))
  self.assertEqual(d['goals']['count'],1)
  self.assertEqual(q(v,'GET',root+'?customer_offset=50')['customers']['items'],[])
  self.assertEqual(q(a,'GET',root)['customers']['items'][0]['name'],'Cliente Administrador')
  q(b,'GET',root,status=403)
  q(v,'GET',pb+'/crm/my-workspace',status=403)
  q(v,'GET',root+'?activity_offset=-1',status=422)
  q(v,'GET',root+'?month=2026-99',status=422)
  per['crm']='read'
  q(a,'PUT',pa+'/users/'+str(seller),{'role':'ventas','permissions':per})
  d=q(v,'GET',root)
  self.assertEqual([d[k]['count'] for k in ('customers','opportunities','activities','goals')],[0,0,0,0])
  q(a,'DELETE',pa+'/users/'+str(seller))
  q(v,'GET',root,status=403)
