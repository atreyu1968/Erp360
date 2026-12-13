from concurrent.futures import ThreadPoolExecutor
import sqlite3
import test_v03 as base
from deploy import SCHEMA as EXPECTED_SCHEMA

class Contracts(base.V03):
 def test_future_schema_rejected(self):
  with base.erp.db() as c:c.execute(f'PRAGMA user_version={EXPECTED_SCHEMA+1}')
  with self.assertRaisesRegex(RuntimeError,'versión posterior'):base.erp.init()
  with base.erp.db() as c:self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],EXPECTED_SCHEMA+1)

 def test_draft_contract_and_scope(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  ep=pa+'/hr';other=pb+'/hr'
  center=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  worker=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':center,'position_id':pos,'reason':'Inicial'})['id']
  d={'worker_id':worker,'code':'CT1','kind':'Modalidad interna de prueba','start_date':'2027-01-01','end_date':'2027-06-30','weekly_minutes':2400,'reason':'Prueba ficticia'}
  q(a,'POST',ep+'/contracts',{**d,'start_date':'2027-02-30'},422)
  q(a,'POST',ep+'/contracts',{**d,'end_date':'2026-01-01'},422)
  q(a,'POST',ep+'/contracts',{**d,'weekly_minutes':True},422)
  q(b,'POST',other+'/contracts',d,404)
  i=q(a,'POST',ep+'/contracts',d)['id'];path=ep+'/contracts/'+str(i)
  q(a,'POST',ep+'/contracts',{**d,'code':'ct1'},409)
  q(b,'GET',path,status=403)
  q(b,'GET',other+'/contracts/'+str(i),status=404)
  self.assertEqual(q(a,'GET',ep+'/contracts?worker_id='+str(worker))['total'],1)
  upd={'revision':0,'state':'recorded','reason':'Registro interno'}
  with ThreadPoolExecutor(max_workers=2) as pool:
   rs=list(pool.map(lambda _:a.post(path+'/transition',json=upd),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  x=q(a,'GET',path);self.assertEqual(x['contract']['state'],'recorded')
  self.assertEqual([v['state'] for v in x['history']],['draft','recorded'])
  q(a,'POST',path+'/transition',{'revision':1,'state':'cancelled','reason':'Prueba'},409)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM hr_contract_events WHERE contract_id=?',(i,))
  uid=q(a,'POST',pa+'/users',{'email':'contract-reader@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'contract-reader@example.org','password':base.PW})
  q(self.v,'GET',ep+'/contracts',status=403)
  per={k:'none' for k in base.erp.MODULES};per['rrhh']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',ep+'/contracts')
  q(self.v,'POST',ep+'/contracts',{**d,'code':'CT2'},403)
