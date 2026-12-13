"""Executive CRM dashboard: distinct periods, exact KPI math and authorization."""
from datetime import date,timedelta
import test_v03 as base

class CommercialDashboard(base.V03):
 def test_dashboard_scope_and_indicators(self):
  q=self.req;a=self.a;pa=self.pa;today=date.today();day=today.isoformat()
  owner=q(a,'GET',pa+'/users')[0]['id']
  center=q(a,'POST',pa+'/centers',dict(code='CRM',name='Centro comercial'))['id']
  tid=q(a,'POST',pa+'/crm/teams',dict(code='DASH',name='Equipo',center_id=center,leader_id=owner,members=[owner],active=True,reason='Alta'))['id']
  cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente dirección'))['id']
  ep=pa+'/crm/opportunities'
  d=dict(title='Vencida',amount_cents=10000,probability_bp=5000,expected_close=(today-timedelta(days=1)).isoformat(),stage='deteccion',reason='Alta',prospect_id=None,contact_id=cid)
  o=q(a,'POST',ep,d)['id']
  q(a,'PUT',ep+'/'+str(o)+'/assignment',dict(team_id=tid,owner_id=owner,revision=0,reason='Asignación'))
  for stage,bp in [('ganada',10000),('perdida',0)]:
   oid=q(a,'POST',ep,{**d,'title':stage})['id']
   if stage=='ganada':q(a,'PUT',ep+'/'+str(oid)+'/assignment',dict(team_id=tid,owner_id=owner,revision=0,reason='Asignación'))
   edit={k:v for k,v in d.items() if k not in ('prospect_id','contact_id')}
   q(a,'PUT',ep+'/'+str(oid),{**edit,'title':stage,'revision':1,'stage':stage,'probability_bp':bp,'reason':'Cierre'})
  goal=dict(month=day[:7],team_id=tid,owner_key=0,revision=0,target_count=2,target_cents=20000,reason='Objetivo de equipo')
  q(a,'PUT',pa+'/crm/teams/goals',goal)
  q(a,'PUT',pa+'/crm/teams/goals',{**goal,'owner_key':owner,'target_count':1,'target_cents':5000})
  root=pa+'/crm/dashboard'
  r=q(a,'GET',root+'?group_by=center')
  self.assertEqual(r['totals']['open_count'],1)
  self.assertEqual(r['totals']['weighted_cents'],5000)
  self.assertEqual(r['totals']['overdue_count'],1)
  self.assertEqual(r['totals']['win_rate_bp'],5000)
  self.assertEqual(r['priorities'][0]['id'],o)
  self.assertEqual(next(x for x in r['groups'] if x['id']==center)['open_cents'],10000)
  self.assertEqual(next(x for x in r['groups'] if x['id'] is None)['closed_count'],1)
  self.assertEqual(r['goals']['totals']['target_cents'],20000)
  self.assertEqual(r['goals']['totals']['actual_cents'],10000)
  self.assertEqual(r['goals']['totals']['amount_bp'],5000)
  individual=q(a,'GET',root+'?goal_scope=owner')['goals']
  self.assertEqual(individual['totals']['target_cents'],5000)
  self.assertEqual(individual['totals']['actual_cents'],10000)
  self.assertEqual(individual['totals']['amount_bp'],20000)
  from io import BytesIO
  from openpyxl import load_workbook
  export=root+'/export?group_by=center&goal_scope=owner&format='
  for fmt in ('pdf','xlsx'):
   response=a.get(export+fmt)
   self.assertEqual(response.status_code,200)
   self.assertTrue(response.content.startswith(b'%PDF' if fmt=='pdf' else b'PK'))
   self.assertEqual(response.headers['cache-control'],'no-store')
   self.assertEqual(self.b.get(export+fmt).status_code,403)
   if fmt=='xlsx':
    wb=load_workbook(BytesIO(response.content))
    self.assertEqual(wb['Resumen']['B2'].value,100)
    self.assertEqual(wb['Resumen objetivos']['D2'].value,50)
    self.assertEqual(wb['Resumen objetivos']['F2'].value,200)
    self.assertEqual(wb['Objetivos']['G2'].value,50)
  q(a,'GET',export+'csv',status=422)
  q(a,'GET',root+'?goal_scope=invalid',status=422)
  past=(today-timedelta(days=1)).isoformat()
  r=q(a,'GET',root+'?start='+past+'&end='+past)
  self.assertEqual(r['totals']['closed_count'],0)
  self.assertIsNone(r['totals']['win_rate_bp'])
  self.assertEqual(r['totals']['open_count'],1)
  q(a,'GET',root+'?group_by=invalid',status=422)
  q(self.b,'GET',root,status=403)
  uid=q(a,'POST',pa+'/users',dict(email='dash-seller@example.org',password=base.PW,role='ventas'))['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='write';per['clientes']='read'
  q(a,'PUT',pa+'/users/'+str(uid),dict(role='ventas',permissions=per))
  q(self.v,'POST','/api/login',dict(email='dash-seller@example.org',password=base.PW))
  q(self.v,'GET',root+'/integrated',status=403)
  q(self.v,'GET',root+'/integrated/export?format=pdf',status=403)
  q(a,'GET',root+'/integrated?revision=1',status=422)
  response=a.get(root+'/integrated/export?format=pdf')
  self.assertEqual(response.status_code,200)
  self.assertTrue(response.content.startswith(b'%PDF'))
  q(a,'PUT',pa+'/crm/scope-policy',dict(mode='assigned',revision=0,reason='Restringir'))
  q(self.v,'GET',root,status=403)
  q(self.v,'GET',export+'xlsx',status=403)

 def test_goal_aggregation_excludes_unset_metric(self):
  q=self.req;a=self.a;pa=self.pa;today=date.today().isoformat()
  uid=q(a,'GET',pa+'/users')[0]['id']
  cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente objetivos mixtos'))['id']
  ep=pa+'/crm/opportunities';goal=pa+'/crm/teams/goals';root=pa+'/crm/dashboard'
  for code,amount,target_count,target_cents in [('COUNT',90000,2,0),('AMOUNT',10000,0,20000),('BOTH',5000,2,10000)]:
   t=q(a,'POST',pa+'/crm/teams',dict(code=code,name=code,center_id=None,leader_id=uid,members=[uid],active=True,reason='Alta'))['id']
   d=dict(title=code,amount_cents=amount,probability_bp=5000,expected_close=today,stage='deteccion',reason='Alta')
   o=q(a,'POST',ep,{**d,'contact_id':cid,'prospect_id':None})['id']
   q(a,'PUT',ep+'/'+str(o)+'/assignment',dict(team_id=t,owner_id=uid,revision=0,reason='Asignar'))
   q(a,'PUT',ep+'/'+str(o),{**d,'stage':'ganada','probability_bp':10000,'revision':1})
   for owner in (0,uid):
    q(a,'PUT',goal,dict(month=today[:7],team_id=t,owner_key=owner,revision=0,target_count=target_count,target_cents=target_cents,reason='Objetivo mixto'))
  for scope in ('team','owner'):
   data=q(a,'GET',root+'?goal_scope='+scope)['goals']
   t=data['totals']
   self.assertEqual((t['target_count'],t['actual_count'],t['count_bp']),(4,2,5000))
   self.assertEqual((t['target_cents'],t['actual_cents'],t['amount_bp']),(30000,15000,5000))
   by={x['team_name']:x for x in data['items']}
   self.assertIsNone(by['COUNT']['amount_bp'])
   self.assertEqual(by['COUNT']['actual_cents'],90000)
   self.assertIsNone(by['AMOUNT']['count_bp'])
   self.assertEqual(by['AMOUNT']['actual_count'],1)
   self.assertEqual(by['BOTH']['amount_bp'],5000)
  self.assertEqual(q(a,'GET',root)['totals']['won_cents'],105000)
