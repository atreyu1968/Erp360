import sqlite3
from concurrent.futures import ThreadPoolExecutor
import test_v03 as base
from integrity_report import inspect

class Journal(base.V03):
 def setup_chart(self):
  q=self.req;a=self.a
  y=q(a,'POST',self.pa+'/accounting/years',{'label':'2026','start_date':'2026-01-01','end_date':'2026-12-31'})['id']
  bank=q(a,'POST',self.pa+'/accounting/accounts',{'code':'572','name':'Bancos'})['id']
  capital=q(a,'POST',self.pa+'/accounting/accounts',{'code':'100','name':'Capital'})['id']
  return y,bank,capital
 def data(self,bank,capital,key='journal-create-0001'):
  return {'request_key':key,'date':'2026-01-01','description':'Aportación','reference':'REF1','lines':[{'account_id':bank,'debit':100000,'credit':0,'concept':'Banco'},{'account_id':capital,'debit':0,'credit':100000,'concept':'Capital'}]}
 def test_draft_post_and_reverse(self):
  q=self.req;a,b=self.a,self.b;ep=self.pa+'/accounting/journal';y,bank,capital=self.setup_chart()
  d=self.data(bank,capital);d['lines'][1]['credit']=99000
  i=q(a,'POST',ep,d)['id'];path=ep+'/'+str(i)
  self.assertTrue(q(a,'POST',ep,d)['replayed']);self.assertIsNone(q(a,'GET',path)['number'])
  q(a,'POST',path+'/post',{'request_key':'journal-post-0001','revision':0},422)
  d['lines'][1]['credit']=100000
  q(a,'PUT',path,{**d,'revision':0});q(a,'PUT',path,{**d,'revision':0},409)
  pd={'request_key':'journal-post-0001','revision':1}
  post=q(a,'POST',path+'/post',pd);self.assertEqual(post['number'],1)
  self.assertTrue(q(a,'POST',path+'/post',pd)['replayed'])
  q(a,'PUT',path,{**d,'revision':2},409);q(a,'POST',path+'/discard',{'revision':2,'reason':'No'},409)
  snap=q(a,'GET',path);self.assertEqual(snap['debit_total'],100000);self.assertEqual(snap['credit_total'],100000)
  q(b,'GET',path,status=403);q(b,'GET',path.replace(self.pa,self.pb),status=404)
  rev={'request_key':'journal-reverse-0001','date':'2026-01-02','reason':'Corrección'}
  j=q(a,'POST',path+'/reverse',rev)['id'];self.assertEqual(q(a,'GET',ep+'/'+str(j))['number'],2)
  self.assertTrue(q(a,'POST',path+'/reverse',rev)['replayed'])
  q(a,'POST',path+'/reverse',{**rev,'request_key':'journal-reverse-0002'},409)
  v=q(a,'GET',ep+'/'+str(j));self.assertEqual(v['source_id'],i)
  self.assertEqual([(l['debit'],l['credit']) for l in v['lines']],[(0,100000),(100000,0)])
  self.assertTrue(q(a,'GET',path)['reversed'])
  self.assertEqual(q(a,'GET',ep+'?year_id='+str(y))['total'],2)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('UPDATE journal_entries SET description=? WHERE id=?',('No',i))
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM journal_lines WHERE entry_id=?',(i,))
  report=inspect(base.erp.DB);self.assertTrue(report['ok'],report)
 def test_permissions_periods_and_discard(self):
  q=self.req;a,b,v=self.a,self.b,self.v;ep=self.pa+'/accounting/journal';y,bank,capital=self.setup_chart()
  d=self.data(bank,capital)
  other=q(b,'POST',self.pb+'/accounting/accounts',{'code':'100','name':'Otra'})['id']
  q(a,'POST',ep,{**d,'lines':[d['lines'][0],{**d['lines'][1],'account_id':other}]},404)
  z=q(b,'POST',self.pb+'/centers',{'code':'01','name':'Otro'})['id']
  q(a,'POST',ep,{**d,'center_id':z},404)
  q(a,'POST',ep,{**d,'date':'2027-01-01'},409)
  q(a,'POST',ep,{**d,'lines':[d['lines'][0],{**d['lines'][1],'debit':1}]},422)
  i=q(a,'POST',ep,d)['id'];path=ep+'/'+str(i)
  year=self.pa+'/accounting/years/'+str(y);pid=q(a,'GET',year)['periods'][0]['id'];period=year+'/periods/'+str(pid)
  lock={'revision':0,'year_revision':0,'status':'bloqueado','reason':'Revisión'}
  q(a,'PUT',period,lock,409)
  uid=q(a,'POST',self.pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW});q(v,'GET',path,status=403)
  per={k:'none' for k in base.erp.MODULES};per['contabilidad']='read'
  q(a,'PUT',self.pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(v,'GET',path)
  q(v,'POST',path+'/post',{'revision':0,'request_key':'journal-post-0002'},403)
  q(a,'POST',path+'/discard',{'revision':0,'reason':'Duplicado'})
  self.assertEqual(q(a,'GET',path)['status'],'descartado');self.assertIsNone(q(a,'GET',path)['number'])
  q(a,'PUT',period,lock)
  q(a,'POST',ep,{**d,'request_key':'journal-create-0002'},409)
 def test_concurrent_numbering(self):
  q=self.req;a=self.a;ep=self.pa+'/accounting/journal';y,bank,capital=self.setup_chart()
  ids=[q(a,'POST',ep,self.data(bank,capital,'journal-create-%04d'%n))['id'] for n in (1,2)]
  def post(n):
   r=a.post(ep+'/'+str(ids[n])+'/post',json={'request_key':'journal-post-%04d'%n,'revision':0})
   self.assertEqual(r.status_code,200,r.text);return r.json()['number']
  with ThreadPoolExecutor(max_workers=2) as pool:numbers=list(pool.map(post,(0,1)))
  self.assertEqual(sorted(numbers),[1,2])
  self.assertTrue(inspect(base.erp.DB)['ok'])
