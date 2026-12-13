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
  from crm_teams import bulk_assignments,current_assignment
  co=int(pa.rsplit('/',1)[1])
  def compare_bulk():
   with base.erp.db() as db:
    db.execute('BEGIN')
    expected={key:current_assignment(db,co,key) for key in (o,99999999)}
    self.assertEqual(bulk_assignments(db,co,[o,o,99999999]),expected)
    self.assertFalse(bulk_assignments(db,int(pb.rsplit('/',1)[1]),[o])[o]['effective'])
  compare_bulk()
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
  compare_bulk()
  revised={k:v for k,v in d.items() if k!='code'}
  q(a,'PUT',url,{**revised,'revision':1,'active':False,'reason':'Cierre equipo'})
  self.assertFalse(q(a,'GET',url)['team']['active'])
  q(a,'PUT',ass,{**x,'revision':1,'owner_id':admin},status=409)
  q(a,'PUT',ass,dict(team_id=None,owner_id=None,revision=1,reason='Reasignación pendiente'))
  self.assertEqual(len(q(a,'GET',ass)['history']),2)
  self.assertEqual(len(q(a,'GET',url)['history']),2)
  compare_bulk()
  from integrity_report import inspect
  clean=inspect(base.erp.DB)
  self.assertTrue(clean['ok'],clean)
  with base.erp.db() as db:
   db.execute('DROP TRIGGER crm_assignment_events_no_update')
   db.execute('UPDATE crm_assignment_events SET owner_id=? WHERE opportunity_id=? AND revision=1',(foreign,o))
  result=inspect(base.erp.DB)
  self.assertFalse(result['ok'])
  self.assertEqual(result['checks']['crm_assignment_history'][0]['opportunity_id'],o)

 def test_monthly_goals(self):
  from datetime import date
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  admin=q(a,'GET',pa+'/users')[0]['id'];foreign=q(b,'GET',pb+'/users')[0]['id']
  t=q(a,'POST',pa+'/crm/teams',dict(code='G',name='Equipo objetivos',center_id=None,leader_id=admin,members=[admin],active=True,reason='Alta'))['id']
  root=pa+'/crm/teams/goals';month=date.today().isoformat()[:7]
  x=dict(month=month,team_id=t,owner_key=0,revision=0,target_count=2,target_cents=20000,reason='Plan mensual')
  q(a,'PUT',root,{**x,'month':'2026-13'},status=422)
  q(a,'PUT',root,{**x,'owner_key':foreign},status=409)
  q(b,'PUT',root,x,status=403)
  q(a,'PUT',root,x)
  q(a,'PUT',root,{**x,'owner_key':admin})
  q(a,'PUT',root,x,status=409)
  q(a,'PUT',root,{**x,'revision':1,'target_count':4,'reason':'Revisión'})
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente objetivo'})['id']
  ep=pa+'/crm/opportunities'
  data=dict(title='Venta objetivo',amount_cents=10000,probability_bp=5000,expected_close=date.today().isoformat(),stage='deteccion',reason='Alta',prospect_id=None,contact_id=c)
  o=q(a,'POST',ep,data)['id']
  q(a,'PUT',ep+'/'+str(o)+'/assignment',dict(team_id=t,owner_id=admin,revision=0,reason='Asignar'))
  self.assertEqual(q(a,'GET',root+'?month='+month)['items'][0]['actual_count'],0)
  edit={k:v for k,v in data.items() if k not in ('prospect_id','contact_id')}
  q(a,'PUT',ep+'/'+str(o),{**edit,'revision':1,'stage':'ganada','probability_bp':10000,'reason':'Cierre'})
  rows=q(a,'GET',root+'?month='+month)['items']
  self.assertEqual(len(rows),2)
  self.assertEqual([(r['actual_count'],r['actual_cents']) for r in rows],[(1,10000),(1,10000)])
  self.assertEqual(rows[0]['target_count'],4)
  self.assertEqual(q(b,'GET',pb+'/crm/teams/goals?month='+month)['count'],0)
  q(a,'PUT',ep+'/'+str(o)+'/assignment',dict(team_id=None,owner_id=None,revision=1,reason='No permitido'),status=409)

  from integrity_report import inspect
  clean=inspect(base.erp.DB)
  self.assertTrue(clean['ok'],clean)
  with base.erp.db() as db:
   db.execute('DROP TRIGGER crm_goal_events_no_update')
   db.execute('UPDATE crm_goal_events SET month=? WHERE team_id=? AND owner_key=0',('2026-13',t))
  result=inspect(base.erp.DB)
  self.assertFalse(result['ok'])
  self.assertTrue(result['checks']['crm_goal_history'])

 def test_bulk_assignment_query_budget(self):
  from crm_teams import bulk_assignments,current_assignment
  from datetime import date
  q=self.req;a=self.a;pa=self.pa;co=int(pa.rsplit('/',1)[1])
  uid=q(a,'GET',pa+'/users')[0]['id']
  tid=q(a,'POST',pa+'/crm/teams',dict(code='BULK',name='Equipo consulta',center_id=None,leader_id=uid,members=[uid],active=True,reason='Alta'))['id']
  cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente consulta'))['id']
  ids=[]
  for n in range(25):
   o=q(a,'POST',pa+'/crm/opportunities',dict(title='Consulta '+str(n),amount_cents=100,probability_bp=5000,expected_close=date.today().isoformat(),stage='deteccion',reason='Alta',prospect_id=None,contact_id=cid))['id']
   q(a,'PUT',pa+'/crm/opportunities/'+str(o)+'/assignment',dict(team_id=tid,owner_id=uid,revision=0,reason='Asignar'))
   ids.append(o)
  with base.erp.db() as db:
   db.execute('BEGIN')
   statements=[];db.set_trace_callback(statements.append)
   expected={i:current_assignment(db,co,i) for i in ids}
   old_count=len(statements);statements.clear()
   actual=bulk_assignments(db,co,ids)
   new_count=len(statements);db.set_trace_callback(None)
   self.assertEqual(actual,expected)
   self.assertLessEqual(new_count,6)
   self.assertLess(new_count*5,old_count)
