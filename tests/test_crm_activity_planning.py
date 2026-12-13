"""Activity plans: local times, overlapping appointments, delegation and ACL."""
import test_v03 as base
from fastapi.testclient import TestClient

class Planning(base.V03):
 def test_delegation_and_times(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  admin=q(a,'GET',pa+'/users')[0]['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='write';per['clientes']='read'
  def seller(email,client):
   uid=q(a,'POST',pa+'/users',{'email':email,'password':base.PW,'role':'ventas'})['id']
   q(a,'PUT',pa+'/users/'+str(uid),{'role':'ventas','permissions':per})
   q(client,'POST','/api/login',{'email':email,'password':base.PW});return uid
  delegate=seller('delegate@example.org',v)
  other=TestClient(base.erp.app,headers=base.H);outside=seller('outside@example.org',other)
  t=q(a,'POST',pa+'/crm/teams',dict(code='P',name='Planning',center_id=None,leader_id=admin,members=[admin,delegate],active=True,reason='Alta'))['id']
  cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente planificación'))['id']
  ep=pa+'/crm/opportunities';ap=pa+'/crm/activities'
  i=q(a,'POST',ep,dict(title='Plan comercial',amount_cents=10000,probability_bp=5000,expected_close='2099-01-01',stage='deteccion',reason='Alta',prospect_id=None,contact_id=cid))['id']
  q(a,'PUT',ep+'/'+str(i)+'/assignment',dict(team_id=t,owner_id=admin,revision=0,reason='Asignación'))
  p=dict(owner_id=delegate,start_time='10:00',end_time='11:00',time_zone='Atlantic/Canary')
  d=dict(opportunity_id=i,kind='reunion',title='Reunión delegada',due_date='2099-01-01',state='pendiente',note='',plan=p)
  q(a,'POST',ap,{**d,'plan':{**p,'owner_id':outside}},status=409)
  q(a,'POST',ap,{**d,'plan':{**p,'end_time':'09:00'}},status=422)
  q(a,'POST',ap,{**d,'plan':{**p,'time_zone':'Invalid'}},status=422)
  j=q(a,'POST',ap,d)['id'];url=ap+'/'+str(j)
  q(a,'POST',ap,{**d,'plan':{**p,'start_time':'10:30','end_time':'11:30'}},status=409)
  q(a,'POST',ap,{**d,'plan':{**p,'start_time':'12:00','end_time':'13:00','time_zone':'Europe/Madrid'}})
  self.assertEqual(q(a,'GET',url)['activity']['start_utc'],'2099-01-01T10:00:00+00:00')
  q(a,'PUT',pa+'/crm/scope-policy',dict(mode='assigned',revision=0,reason='Control'))
  self.assertEqual(q(v,'GET',ep)['count'],0)
  q(v,'GET',ep+'/'+str(i),status=404)
  self.assertEqual(q(v,'GET',ap)['count'],2)
  self.assertFalse(q(v,'GET',url)['activity']['can_open_opportunity'])
  self.assertEqual(q(v,'GET',pa+'/crm/my-workspace')['activities']['count'],2)
  self.assertEqual(q(a,'GET',pa+'/crm/my-workspace')['activities']['count'],0)
  q(other,'GET',url,status=404)
  q(b,'GET',url,status=403)
  x={k:d[k] for k in ('kind','title','due_date','state','note')}
  q(v,'PUT',url,{**x,'revision':1,'plan':{**p,'owner_id':None}},status=403)
  q(v,'PUT',url,{**x,'revision':1,'state':'realizada','note':'Resultado'})
  self.assertEqual(q(v,'GET',url)['activity']['owner_id'],delegate)
  self.assertEqual(len(q(v,'GET',url)['history']),2)
  self.assertEqual(q(v,'GET',pa+'/crm/my-workspace')['activities']['count'],1)
  q(a,'DELETE',pa+'/users/'+str(delegate))
  q(v,'GET',url,status=403)

 def test_reassignment_and_overdue(self):
  from unittest.mock import patch
  from crm_activity_planning import parse_slot
  from fastapi import HTTPException
  q=self.req;a,v=self.a,self.v;pa=self.pa
  admin=q(a,'GET',pa+'/users')[0]['id']
  uid=q(a,'POST',pa+'/users',{'email':'collision@example.org','password':base.PW,'role':'ventas'})['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='write';per['clientes']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'ventas','permissions':per})
  q(v,'POST','/api/login',{'email':'collision@example.org','password':base.PW})
  t=q(a,'POST',pa+'/crm/teams',dict(code='C',name='Equipo colisiones',center_id=None,leader_id=admin,members=[admin,uid],active=True,reason='Alta'))['id']
  cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente colisiones'))['id']
  ep=pa+'/crm/opportunities';ap=pa+'/crm/activities'
  items=[]
  for owner,title in ((admin,'Primera'),(uid,'Segunda')):
   i=q(a,'POST',ep,dict(title=title,amount_cents=10000,probability_bp=5000,expected_close='2099-01-01',stage='deteccion',reason='Alta',prospect_id=None,contact_id=cid))['id']
   q(a,'PUT',ep+'/'+str(i)+'/assignment',dict(team_id=t,owner_id=owner,revision=0,reason='Asignación'))
   q(a,'POST',ap,dict(opportunity_id=i,kind='reunion',title=title,due_date='2026-12-13',state='pendiente',note='',plan=dict(owner_id=None,start_time='10:00',end_time='11:00',time_zone='Atlantic/Canary')))
   items.append(i)
  url=ep+'/'+str(items[0])+'/assignment'
  q(a,'PUT',url,dict(team_id=t,owner_id=uid,revision=1,reason='Colisión'),status=409)
  d=q(a,'GET',url)
  self.assertEqual(d['assignment']['owner_id'],admin)
  self.assertEqual(len(d['history']),1)
  # Same-day timed activities become overdue by UTC end, not at midnight.
  with patch('crm_activities.clock',return_value=('2026-12-13','2026-12-13T10:59:00+00:00')):
   self.assertEqual(q(a,'GET',ap+'?overdue=true')['count'],0)
  with patch('crm_activities.clock',return_value=('2026-12-13','2026-12-13T11:01:00+00:00')):
   self.assertEqual(q(a,'GET',ap+'?overdue=true')['count'],2)
   self.assertTrue(all(x['overdue'] for x in q(a,'GET',ap)['items']))
  with self.assertRaises(HTTPException):parse_slot('2026-03-29','01:15','02:15','Atlantic/Canary')
  with self.assertRaises(HTTPException):parse_slot('2026-10-25','01:15','02:15','Atlantic/Canary')
