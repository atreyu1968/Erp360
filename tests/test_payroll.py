import sqlite3
from concurrent.futures import ThreadPoolExecutor
import test_v03 as base

class Payroll(base.V03):
 def test_draft_scope_and_stale(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb;ep=pa+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  k=q(a,'POST',ep+'/contracts',{'worker_id':w,'code':'CT1','kind':'Ficticio','start_date':'2025-01-01','end_date':'','weekly_minutes':2400,'reason':'Prueba'})['id']
  q(a,'POST',ep+'/contracts/'+str(k)+'/transition',{'revision':0,'state':'recorded','reason':'Prueba'})
  path=pa+'/payroll';period=ep+'/periods/2025-03'
  d={'month':'2025-03','worker_id':w,'contract_id':k,'period_revision':1}
  q(a,'POST',path,d,409)
  q(a,'POST',period+'/close',{'revision':0,'zone':'UTC','reason':'Prueba'})
  self.assertEqual(q(a,'GET',path+'/options?month=2025-03&worker_id='+str(w))['contracts'][0]['id'],k)
  q(b,'POST',path,d,403)
  q(a,'POST',path,{**d,'period_revision':0},409)
  with ThreadPoolExecutor(max_workers=2) as pool:
   rs=list(pool.map(lambda _:a.post(path,json=d),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  i=next(r.json()['id'] for r in rs if r.status_code==200)
  detail=q(a,'GET',path+'/'+str(i));self.assertIsNone(detail['inputs']['calculation']);self.assertFalse(detail['stale'])
  q(b,'GET',pb+'/payroll/'+str(i),status=404)
  ap=path+'/agreements/catalog'
  ag={'code':'SIM','label':'Convenio ficticio','scope':'provincial'}
  aid=q(a,'POST',ap,ag)['id']
  foreign_aid=q(b,'POST',pb+'/payroll/agreements/catalog',ag)['id']
  q(a,'POST',ap,ag,409)
  tab=path+'/agreements/'+str(aid)+'/tables'
  data={'group_code':'G1','label':'Grupo ficticio','effective':'2025-01-01','base_cents':140025,'annual_minutes':105600,'payments':14,'source':'Fuente sintética, no oficial'}
  tid=q(a,'POST',tab,data)['id']
  q(a,'POST',tab,data,409)
  q(a,'POST',tab,{**data,'effective':'2025-02-15'},422)
  q(a,'POST',tab,{**data,'effective':'2025-02-01','base_cents':True},422)
  future=q(a,'POST',tab,{**data,'effective':'2025-04-01','base_cents':150000})['id']
  assign=path+'/contracts/'+str(k)+'/agreement'
  ref=path+'/'+str(i)+'/agreement-reference'
  self.assertIsNone(q(a,'GET',ref)['reference'])
  ass={'agreement_id':aid,'group_code':'G1','effective':'2025-01-01'}
  q(a,'POST',assign,{**ass,'agreement_id':foreign_aid},404)
  q(a,'POST',assign,{**ass,'group_code':'G2'},409)
  q(a,'POST',assign,ass)
  q(a,'POST',assign,ass,409)
  q(b,'GET',ref,status=403)
  rr=q(a,'GET',ref)
  self.assertFalse(rr['verified']);self.assertEqual(rr['reference']['table']['id'],tid)
  self.assertEqual(rr['reference']['table']['base_cents'],140025)
  self.assertNotEqual(rr['reference']['table']['id'],future)
  self.assertEqual(q(a,'GET',path+'/'+str(i))['digest'],detail['digest'])
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_salary_tables')
  cat=path+'/concepts/catalog';inputs=path+'/'+str(i)+'/inputs'
  concept={'code':'BASE','label':'Salario base ficticio','kind':'salary','effective':'2025-01-01','active':True}
  cid=q(a,'POST',cat,concept)['id']
  q(a,'POST',cat,{**concept,'effective':'2025-01-15'},422)
  q(a,'POST',cat,concept,409)
  future=q(a,'POST',cat,{**concept,'effective':'2025-04-01','label':'Nueva versión'})['id']
  ded=q(a,'POST',cat,{**concept,'code':'ANT','label':'Anticipo ficticio','kind':'deduction'})['id']
  foreign=q(b,'POST',pb+'/payroll/concepts/catalog',concept)['id']
  self.assertEqual(q(a,'GET',cat+'?month=2025-03')['items'][1]['id'],cid)
  q(a,'PUT',inputs,{'revision':0,'items':[{'concept_id':future,'amount_cents':100}]},409)
  q(a,'PUT',inputs,{'revision':0,'items':[{'concept_id':foreign,'amount_cents':100}]},409)
  q(a,'PUT',inputs,{'revision':0,'items':[{'concept_id':cid,'amount_cents':True}]},422)
  q(a,'PUT',inputs,{'revision':0,'items':[{'concept_id':cid,'amount_cents':100.5}]},422)
  lines=[{'concept_id':cid,'amount_cents':150025},{'concept_id':ded,'amount_cents':10000}]
  result=q(a,'PUT',inputs,{'revision':0,'items':lines})
  self.assertEqual(result['totals_cents'],{'salary':150025,'non_salary':0,'deduction':10000})
  q(a,'PUT',inputs,{'revision':0,'items':lines},409)
  q(a,'PUT',inputs,{'revision':1,'items':[lines[0],lines[0]]},422)
  q(a,'PUT',inputs,{'revision':1,'items':[lines[0]]})
  self.assertEqual(len(q(a,'GET',inputs)['history']),2)
  q(b,'GET',inputs,status=403)
  q(a,'POST',period+'/reopen',{'revision':1,'reason':'Prueba'})
  q(a,'PUT',inputs,{'revision':2,'items':[]},409)
  self.assertFalse(q(a,'GET',inputs)['editable'])
  self.assertTrue(q(a,'GET',path+'/'+str(i))['stale'])
  self.assertEqual(q(a,'GET',path+'/'+str(i))['digest'],detail['digest'])
  uid=q(a,'POST',pa+'/users',{'email':'payroll-reader@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'payroll-reader@example.org','password':base.PW})
  q(self.v,'GET',path+'?month=2025-03',status=403)
  per={x:'none' for x in base.erp.MODULES};per['nominas']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',path+'/'+str(i));q(self.v,'POST',path+'/'+str(i)+'/cancel',{'revision':0},403)
  q(a,'POST',path+'/'+str(i)+'/cancel',{'revision':0})
  q(a,'POST',period+'/close',{'revision':2,'zone':'UTC','reason':'Prueba'})
  j=q(a,'POST',path,{**d,'period_revision':3})['id']
  self.assertNotEqual(i,j)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_drafts')
