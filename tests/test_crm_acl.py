"""Opt-in CRM row scope: administrators, sellers, leaders and revocation."""
import test_v03 as base
from fastapi.testclient import TestClient

class Scope(base.V03):
 def test_assigned_scope(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  admin=q(a,'GET',pa+'/users')[0]['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='write';per['clientes']='read'
  def seller(email,client):
   uid=q(a,'POST',pa+'/users',{'email':email,'password':base.PW,'role':'ventas'})['id']
   q(a,'PUT',pa+'/users/'+str(uid),{'role':'ventas','permissions':per})
   q(client,'POST','/api/login',{'email':email,'password':base.PW});return uid
  lead=TestClient(base.erp.app,headers=base.H)
  other=TestClient(base.erp.app,headers=base.H)
  uid=seller('scope-seller@example.org',v);lid=seller('scope-leader@example.org',lead);oid=seller('scope-other@example.org',other)
  teams=pa+'/crm/teams'
  t=q(a,'POST',teams,dict(code='S',name='Equipo scope',center_id=None,leader_id=lid,members=[lid,uid],active=True,reason='Alta'))['id']
  t2=q(a,'POST',teams,dict(code='O',name='Otro equipo',center_id=None,leader_id=oid,members=[oid],active=True,reason='Alta'))['id']
  ep=pa+'/crm/opportunities';ap=pa+'/crm/activities';policy=pa+'/crm/scope-policy'
  opp=[];acts=[]
  for user,tid,label in ((uid,t,'Propia'),(lid,t,'Equipo'),(oid,t2,'Ajena'),(None,None,'Sin asignar')):
   cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente '+label))['id']
   i=q(a,'POST',ep,dict(title=label,amount_cents=10000,probability_bp=5000,expected_close='2099-01-01',stage='deteccion',reason='Alta',prospect_id=None,contact_id=cid))['id']
   if tid:q(a,'PUT',ep+'/'+str(i)+'/assignment',dict(team_id=tid,owner_id=user,revision=0,reason='Asignación'))
   acts.append(q(a,'POST',ap,dict(opportunity_id=i,kind='tarea',title='Actividad '+label,due_date='2099-01-01',state='pendiente',note=''))['id']);opp.append(i)
  self.assertEqual(q(v,'GET',ep)['count'],4)
  x=dict(mode='assigned',revision=0,reason='Control de acceso')
  q(v,'PUT',policy,x,status=403)
  q(a,'PUT',policy,x)
  q(a,'PUT',policy,x,status=409)
  self.assertTrue(q(v,'GET',policy)['restricted'])
  self.assertFalse(q(a,'GET',policy)['restricted'])
  self.assertEqual(q(v,'GET',ep)['count'],1)
  self.assertEqual(q(v,'GET',ep)['open_amount_cents'],10000)
  self.assertEqual(q(lead,'GET',ep)['count'],2)
  self.assertEqual(q(other,'GET',ep)['count'],1)
  self.assertEqual(q(a,'GET',ep)['count'],4)
  self.assertEqual(q(v,'GET',pa+'/crm/pipeline')['open_count'],1)
  self.assertEqual(q(lead,'GET',pa+'/crm/pipeline')['open_count'],2)
  self.assertEqual(q(v,'GET',ap)['count'],1)
  self.assertEqual(q(v,'GET',ap+'?opportunity_id='+str(opp[2]))['count'],0)
  q(v,'GET',ep+'/'+str(opp[0]));q(v,'GET',ap+'/'+str(acts[0]))
  q(lead,'GET',ep+'/'+str(opp[0]));q(lead,'GET',ap+'/'+str(acts[0]))
  for i,j in zip(opp[1:],acts[1:]):
   q(v,'GET',ep+'/'+str(i),status=404)
   q(v,'GET',ep+'/'+str(i)+'/assignment',status=404)
   q(v,'GET',ap+'/'+str(j),status=404)
   q(v,'POST',ap,dict(opportunity_id=i,kind='tarea',title='No autorizada',due_date='2099-01-01',state='pendiente',note=''),status=404)
   q(v,'PUT',ap+'/'+str(j),dict(revision=1,kind='tarea',title='No autorizada',due_date='2099-01-01',state='pendiente',note=''),status=404)
   q(v,'PUT',ep+'/'+str(i),dict(revision=1,title='No autorizada',amount_cents=10000,probability_bp=5000,expected_close='2099-01-01',stage='propuesta',reason='Cambio'),status=404)
  for suffix in ('/prospects','/opportunities/options','/teams','/teams/workload','/teams/goals?month=2026-12','/customer-portfolios'):
   q(v,'GET',pa+'/crm'+suffix,status=403)
  q(v,'PUT',ep+'/'+str(opp[0]),dict(revision=1,title='Propia',amount_cents=10000,probability_bp=5000,expected_close='2099-01-01',stage='propuesta',reason='Cambio'))
  q(a,'PUT',ep+'/'+str(opp[0])+'/assignment',dict(team_id=t,owner_id=lid,revision=1,reason='Reasignación'))
  self.assertEqual(q(v,'GET',ep)['count'],0)
  q(v,'GET',ap+'/'+str(acts[0]),status=404)
  self.assertEqual(q(b,'GET',pb+'/crm/scope-policy')['mode'],'company')
  q(a,'PUT',policy,dict(mode='company',revision=1,reason='Restaurar'))
  self.assertEqual(q(v,'GET',ep)['count'],4)

  from integrity_report import inspect
  clean=inspect(base.erp.DB)
  self.assertTrue(clean['ok'],clean)
  with base.erp.db() as db:
   db.execute('DROP TRIGGER crm_scope_no_update')
   db.execute("UPDATE crm_scope_events SET mode='company' WHERE company_id=? AND revision=1",(int(pa.rsplit('/',1)[1]),))
  result=inspect(base.erp.DB)
  self.assertFalse(result['ok'])
  self.assertTrue(result['checks']['crm_scope_history'])
