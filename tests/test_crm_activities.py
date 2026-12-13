from datetime import date
import sqlite3
import test_v03 as base

class Activities(base.V03):
 def test_activity_lifecycle(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa=self.pa
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente agenda'})['id']
  ep=pa+'/crm/opportunities';agenda=pa+'/crm/activities'
  opp=dict(title='Oferta',amount_cents=10001,probability_bp=5000,expected_close='2099-12-31',stage='deteccion',reason='Alta',prospect_id=None,contact_id=c)
  o=q(a,'POST',ep,opp)['id']
  x=dict(kind='llamada',title='Llamar al cliente',due_date='2000-01-01',state='pendiente',note='')
  i=q(a,'POST',agenda,{**x,'opportunity_id':o})['id']
  url=agenda+'/'+str(i)
  self.assertEqual(q(a,'GET',url)['activity']['revision'],1)
  self.assertEqual(q(a,'GET',agenda+'?overdue=true')['count'],1)
  self.assertEqual(q(a,'GET',agenda+'?start=2099-01-01')['count'],0)
  self.assertEqual(q(a,'GET',agenda+'?opportunity_id='+str(o))['count'],1)
  q(a,'GET',agenda+'?start=2099-01-01&end=2000-01-01',status=422)
  q(a,'POST',agenda,{**x,'opportunity_id':o,'due_date':'bad'},status=422)
  q(a,'PUT',url,{**x,'revision':1,'state':'realizada'},status=422)
  changed={**x,'due_date':'2099-01-01'}
  q(a,'PUT',url,{**changed,'revision':1})
  q(a,'PUT',url,{**x,'revision':1},status=409)
  self.assertEqual(q(a,'GET',agenda+'?overdue=true')['count'],0)
  q(a,'PUT',url,{**changed,'revision':2,'state':'realizada','note':'Cliente contactado'})
  self.assertEqual(len(q(a,'GET',url)['history']),3)
  q(a,'PUT',url,{**changed,'revision':3,'state':'cancelada','note':'No permitido'},status=409)
  q(b,'GET',agenda,status=403)
  q(b,'GET',self.pb+'/crm/activities/'+str(i),status=404)
  self.assertEqual(q(b,'GET',self.pb+'/crm/activities')['count'],0)
  uid=q(a,'POST',pa+'/users',{'email':'agenda@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'agenda@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['crm']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',agenda,status=403)
  per['clientes']='read';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',agenda)
  q(v,'POST',agenda,{**x,'opportunity_id':o},status=403)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute("UPDATE crm_activity_events SET title='alterado' WHERE activity_id=?",(i,))
 def test_no_contact(self):
  q=self.req;a=self.a;pa=self.pa
  p=q(a,'POST',pa+'/crm/prospects',dict(name='Prospecto no contactar',email='',phone='',source='',notes='',do_not_contact=True))['id']
  o=q(a,'POST',pa+'/crm/opportunities',dict(title='Seguimiento interno',amount_cents=100,probability_bp=100,expected_close='2099-01-01',stage='deteccion',reason='Alta',prospect_id=p,contact_id=None))['id']
  x=dict(kind='correo',title='Seguimiento',due_date='2099-01-01',state='pendiente',note='',opportunity_id=o)
  q(a,'POST',pa+'/crm/activities',x,status=409)
  q(a,'POST',pa+'/crm/activities',{**x,'kind':'tarea'})
