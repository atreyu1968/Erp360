"""CRM teams, allocation, permissions and cross-company regression."""
import test_v03 as base

class Teams(base.V03):
 def test_teams_and_assignments(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  admin=q(a,'GET',pa+'/users')[0]['id'];foreign=q(b,'GET',pb+'/users')[0]['id']
  seller=q(a,'POST',pa+'/users',{'email':'seller@example.org','password':base.PW,'role':'ventas'})['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='write';per['clientes']='read'
  q(a,'PUT',pa+'/users/'+str(seller),{'role':'ventas','permissions':per})
  q(v,'POST','/api/login',{'email':'seller@example.org','password':base.PW})
  center=q(a,'POST',pa+'/centers',{'code':'01','name':'Central'})['id']
  other=q(b,'POST',pb+'/centers',{'code':'01','name':'Ajeno'})['id']
  root=pa+'/crm/teams'
  self.assertIn(seller,[u['id'] for u in q(a,'GET',root+'/options')['users']])
  q(v,'GET',root+'/options',status=403)
  d=dict(code='SUR',name='Equipo Sur',center_id=center,leader_id=admin,members=[admin,seller],active=True,reason='Alta')
  q(a,'POST',root,{**d,'center_id':other},status=404)
  q(a,'POST',root,{**d,'members':[admin,foreign]},status=409)
  q(v,'POST',root,d,status=403)
  i=q(a,'POST',root,d)['id'];url=root+'/'+str(i)
  q(a,'POST',root,{**d,'code':'sur'},status=409)
  self.assertEqual(q(v,'GET',root)['count'],1)
  q(b,'GET',pb+'/crm/teams/'+str(i),status=404)
  self.assertEqual(q(a,'GET',url)['team']['revision'],1)
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente equipo'})['id']
  o=q(a,'POST',pa+'/crm/opportunities',dict(title='Venta equipo',amount_cents=10000,probability_bp=5000,expected_close='2099-01-01',stage='deteccion',reason='Alta',prospect_id=None,contact_id=c))['id']
  ass=pa+'/crm/opportunities/'+str(o)+'/assignment'
  self.assertEqual(q(a,'GET',ass)['assignment']['revision'],0)
  x=dict(team_id=i,owner_id=seller,revision=0,reason='Distribución')
  q(v,'PUT',ass,x,status=403)
  q(a,'PUT',ass,{**x,'owner_id':foreign},status=409)
  q(a,'PUT',ass,x)
  self.assertTrue(q(v,'GET',ass)['assignment']['effective'])
  q(a,'PUT',ass,{**x,'owner_id':admin},status=409)
  work=pa+'/crm/teams/workload'
  q(a,'POST',pa+'/crm/activities',dict(opportunity_id=o,kind='tarea',title='Seguimiento interno',due_date='2000-01-01',state='pendiente',note=''))
  w=q(a,'GET',work+'?owner_id='+str(seller))
  self.assertEqual((w['count'],w['origin_count'],w['amount_cents'],w['weighted_cents'],w['pending_count'],w['overdue_count']),(1,1,10000,5000,1,1))
  self.assertEqual(q(a,'GET',work+'?scope=review')['count'],0)
  self.assertEqual(q(b,'GET',pb+'/crm/teams/workload')['count'],0)
  q(b,'GET',work,status=403)
  q(a,'DELETE',pa+'/users/'+str(seller))
  self.assertEqual(q(a,'GET',work)['count'],0)
  self.assertEqual(q(a,'GET',work+'?scope=review')['count'],1)
  self.assertFalse(q(a,'GET',ass)['assignment']['effective'])
  revised={k:v for k,v in d.items() if k!='code'}
  q(a,'PUT',url,{**revised,'revision':1,'active':False,'reason':'Cierre equipo'})
  self.assertFalse(q(a,'GET',url)['team']['active'])
  q(a,'PUT',ass,{**x,'revision':1,'owner_id':admin},status=409)
  q(a,'PUT',ass,dict(team_id=None,owner_id=None,revision=1,reason='Reasignación pendiente'))
  self.assertEqual(len(q(a,'GET',ass)['history']),2)
  self.assertEqual(len(q(a,'GET',url)['history']),2)
