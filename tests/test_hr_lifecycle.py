from concurrent.futures import ThreadPoolExecutor
import sqlite3
import test_v03 as base

class Lifecycle(base.V03):
 def test_changes_and_expirations(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  ep=pa+'/hr';other=pb+'/hr'
  center=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':center,'position_id':pos,'reason':'Inicial'})['id']
  d={'worker_id':w,'code':'CT1','kind':'Temporal de ensayo','start_date':'2027-01-01','end_date':'2027-06-30','weekly_minutes':2400,'reason':'Prueba'}
  i=q(a,'POST',ep+'/contracts',d)['id'];p=ep+'/contracts/'+str(i);path=p+'/lifecycle'
  ext={'ordinal':0,'kind':'extension','effective':'2027-06-01','end_date':'2027-12-31','reason':'Prueba prórroga'}
  q(a,'POST',path,ext,409)
  q(a,'POST',p+'/transition',{'revision':0,'state':'recorded','reason':'Registro'})
  q(a,'POST',path,{**ext,'end_date':'2027-05-01'},422)
  q(a,'POST',path,{**ext,'effective':'2027-07-01'},422)
  q(b,'GET',path,status=403);q(b,'GET',other+'/contracts/'+str(i)+'/lifecycle',status=404)
  self.assertEqual(q(a,'POST',path,ext)['ordinal'],1)
  self.assertEqual(q(a,'GET',path+'?as_of=2027-05-01')['current']['end_date'],'2027-06-30')
  self.assertEqual(q(a,'GET',path+'?as_of=2027-06-01')['current']['end_date'],'2027-12-31')
  self.assertIsNone(q(a,'GET',path+'?as_of=2026-12-31')['current'])
  q(a,'POST',path,ext,409)
  hours={'ordinal':1,'kind':'hours','effective':'2027-07-01','weekly_minutes':1800,'reason':'Prueba jornada'}
  q(a,'POST',path,{**hours,'weekly_minutes':True},422)
  with ThreadPoolExecutor(max_workers=2) as pool:
   rs=list(pool.map(lambda _:a.post(path,json=hours),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  q(a,'POST',path,{'ordinal':2,'kind':'category','effective':'2027-08-01','category':'Técnico de ensayo','reason':'Prueba categoría'})
  self.assertEqual(q(a,'GET',ep+'/contract-expirations?as_of=2027-12-01&days=31')['total'],1)
  q(a,'POST',path,{'ordinal':3,'kind':'termination','effective':'2027-09-30','reason':'Prueba finalización'})
  self.assertEqual(q(a,'GET',ep+'/contract-expirations?as_of=2027-09-01&days=30')['items'][0]['terminated'],1)
  self.assertEqual(q(a,'GET',ep+'/contract-expirations?as_of=2027-12-01&days=31')['total'],0)
  q(a,'POST',path,{**hours,'ordinal':4},409)
  self.assertEqual(q(a,'GET',p)['contract']['end_date'],'2027-06-30')
  self.assertEqual(len(q(a,'GET',path)['history']),4)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM hr_contract_changes WHERE contract_id=?',(i,))
  uid=q(a,'POST',pa+'/users',{'email':'lifecycle@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'lifecycle@example.org','password':base.PW})
  q(self.v,'GET',path,status=403)
  per={k:'none' for k in base.erp.MODULES};per['rrhh']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',path);q(self.v,'POST',path,ext,403)
