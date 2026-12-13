from concurrent.futures import ThreadPoolExecutor
import sqlite3
import test_v03 as base
from integrity_report import inspect

class HumanResources(base.V03):
 def test_organization_and_worker_history(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  ep=pa+'/hr';other=pb+'/hr'
  center=q(a,'POST',pa+'/centers',{'code':'01','name':'Central'})['id']
  second=q(a,'POST',pa+'/centers',{'code':'02','name':'Sucursal'})['id']
  foreign_center=q(b,'POST',pb+'/centers',{'code':'01','name':'Otra empresa'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  other_dep=q(b,'POST',other+'/departments',{'code':'ADM','name':'Otra administración'})['id']
  q(a,'POST',ep+'/departments',{'code':'adm','name':'Duplicado'},409)
  p=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  p2=q(a,'POST',ep+'/positions',{'code':'TEC','name':'Técnico','department_id':dep})['id']
  q(a,'POST',ep+'/positions',{'code':'EX','name':'Incompatible','department_id':other_dep},404)
  foreign_pos=q(b,'POST',other+'/positions',{'code':'AUX','name':'Auxiliar','department_id':other_dep})['id']
  d={'code':'T-001','given_name':'Persona','surnames':'Ficticia','work_email':'prueba@example.org','work_phone':'000','center_id':center,'position_id':p,'reason':'Asignación inicial'}
  q(a,'POST',ep+'/workers',{**d,'center_id':foreign_center},404)
  q(a,'POST',ep+'/workers',{**d,'position_id':foreign_pos},404)
  q(a,'POST',ep+'/workers',{**d,'work_email':'incorrecto'},422)
  i=q(a,'POST',ep+'/workers',d)['id'];path=ep+'/workers/'+str(i)
  q(a,'POST',ep+'/workers',{**d,'code':'t-001'},409)
  q(a,'PUT',ep+'/positions/'+str(p),{'revision':0,'name':'Auxiliar','active':False},409)
  q(a,'PUT',ep+'/departments/'+str(dep),{'revision':0,'name':'Administración','active':False},409)
  q(a,'PUT',pa+'/centers/'+str(center),{'code':'01','name':'Central','active':0},409)
  upd={**d,'revision':0,'center_id':second,'position_id':p2,'reason':'Reasignación'}
  with ThreadPoolExecutor(max_workers=2) as pool:
   rs=list(pool.map(lambda _:a.put(path,json=upd),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  x=q(a,'GET',path);self.assertEqual(x['worker']['revision'],1);self.assertEqual(x['worker']['position_id'],p2)
  self.assertEqual([v['position_code'] for v in x['history']],['TEC','AUX'])
  self.assertEqual(q(a,'GET',ep+'/workers?q=Ficticia')['total'],1)
  self.assertNotIn('work_email',q(a,'GET',ep+'/workers')['items'][0])
  self.assertEqual(q(a,'GET',ep+'/workers?q=%25')['total'],0)
  q(a,'PUT',path,{**upd,'revision':1,'active':False,'reason':'Desactivación administrativa'})
  self.assertEqual(q(a,'GET',ep+'/workers?state=active')['total'],0)
  self.assertEqual(q(a,'GET',ep+'/workers?state=inactive')['total'],1)
  q(a,'PUT',ep+'/positions/'+str(p2),{'revision':0,'name':'Técnico','active':False})
  q(a,'PUT',path,{**upd,'revision':2,'active':True},409)
  q(b,'GET',path,status=403);q(b,'GET',other+'/workers/'+str(i),status=404)
  self.assertTrue(inspect(base.erp.DB)['ok'])
  with base.erp.db() as conn:
   with self.assertRaises(sqlite3.IntegrityError):conn.execute('DELETE FROM hr_assignment_events WHERE worker_id=?',(i,))
   # An out-of-band revision without corresponding history is detectable.
   conn.execute('UPDATE hr_workers SET revision=revision+1 WHERE id=?',(i,))
  self.assertFalse(inspect(base.erp.DB)['ok'])
 def test_hr_permissions(self):
  q=self.req;a=self.a;pa=self.pa;ep=pa+'/hr';v=self.v
  q(self.root,'GET',ep+'/workers',status=403)
  uid=q(a,'POST',pa+'/users',{'email':'hr@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'hr@example.org','password':base.PW})
  q(v,'GET',ep+'/options',status=403)
  per={k:'none' for k in base.erp.MODULES};per['rrhh']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(v,'GET',ep+'/options')
  q(v,'POST',ep+'/departments',{'code':'HR','name':'RRHH'},403)
  per['rrhh']='write';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'POST',ep+'/departments',{'code':'HR','name':'RRHH'});q(v,'GET',pa+'/users',status=403)
