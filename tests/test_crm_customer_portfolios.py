"""Direct customer portfolios: scope, permissions, history, and revoked membership."""
import sqlite3
import test_v03 as base

class Portfolios(base.V03):
 def test_direct_customer_assignment(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  admin=q(a,'GET',pa+'/users')[0]['id'];foreign=q(b,'GET',pb+'/users')[0]['id']
  seller=q(a,'POST',pa+'/users',{'email':'portfolio@example.org','password':base.PW,'role':'ventas'})['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='write';per['clientes']='read'
  q(a,'PUT',pa+'/users/'+str(seller),{'role':'ventas','permissions':per})
  q(v,'POST','/api/login',{'email':'portfolio@example.org','password':base.PW})
  t=q(a,'POST',pa+'/crm/teams',dict(code='P',name='Equipo cartera',center_id=None,leader_id=admin,members=[admin,seller],active=True,reason='Alta'))['id']
  c=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente cartera'))['id']
  p=q(a,'POST',pa+'/contacts',dict(kind='proveedor',name='Proveedor'))['id']
  other=q(b,'POST',pb+'/contacts',dict(kind='cliente',name='Cliente ajeno'))['id']
  root=pa+'/crm/customer-portfolios';url=root+'/'+str(c)
  self.assertEqual(q(a,'GET',root)['count'],1)
  self.assertEqual(q(a,'GET',url)['assignment']['status'],'unassigned')
  x=dict(team_id=t,owner_id=seller,revision=0,reason='Asignación')
  q(a,'PUT',root+'/'+str(p),x,status=404)
  q(a,'PUT',root+'/'+str(other),x,status=404)
  q(v,'PUT',url,x,status=403)
  q(a,'PUT',url,{**x,'owner_id':foreign},status=409)
  q(a,'PUT',url,x)
  self.assertEqual(q(v,'GET',url)['assignment']['status'],'effective')
  self.assertEqual(q(a,'GET',root+'?scope=effective&owner_id='+str(seller))['count'],1)
  q(a,'PUT',url,x,status=409)
  self.assertEqual(q(b,'GET',pb+'/crm/customer-portfolios')['counts']['effective'],0)
  q(b,'GET',root,status=403)
  q(a,'DELETE',pa+'/users/'+str(seller))
  self.assertEqual(q(a,'GET',url)['assignment']['status'],'review')
  self.assertEqual(q(a,'GET',root+'?scope=review')['count'],1)
  q(a,'PUT',url,dict(team_id=t,owner_id=admin,revision=1,reason='Reasignación'))
  self.assertEqual(q(a,'GET',url)['assignment']['status'],'effective')
  q(a,'PUT',url,dict(team_id=None,owner_id=None,revision=2,reason='Liberar cartera'))
  self.assertEqual(q(a,'GET',url)['assignment']['status'],'unassigned')
  self.assertEqual(len(q(a,'GET',url)['history']),3)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_customer_assignment_events WHERE contact_id=?',(c,))

  from integrity_report import inspect
  clean=inspect(base.erp.DB)
  self.assertTrue(clean['ok'],clean)
  with base.erp.db() as db:
   db.execute('DROP TRIGGER crm_customer_assignment_no_update')
   db.execute('UPDATE crm_customer_assignment_events SET owner_id=? WHERE contact_id=? AND revision=1',(foreign,c))
  result=inspect(base.erp.DB)
  self.assertFalse(result['ok'])
  self.assertEqual(result['checks']['crm_customer_assignment_history'][0]['contact_id'],c)
