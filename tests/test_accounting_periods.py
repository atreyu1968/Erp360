import sqlite3
from concurrent.futures import ThreadPoolExecutor
from fastapi import HTTPException
from accounting_periods import open_period
import test_v03 as base

class AccountingPeriods(base.V03):
 def create(self,label='2026',start='2026-01-01',end='2026-12-31'):
  return self.req(self.a,'POST',self.pa+'/accounting/years',{'label':label,'start_date':start,'end_date':end})['id']
 def test_calendars_and_selection(self):
  q=self.req;a,b=self.a,self.b;ep=self.pa+'/accounting/years'
  i=self.create('Desplazado','2024-02-29','2025-02-28')
  d=q(a,'GET',ep+'/'+str(i));ps=d['periods']
  self.assertEqual(len(ps),13);self.assertEqual(ps[0]['start_date'],'2024-02-29');self.assertEqual(ps[0]['end_date'],'2024-02-29');self.assertEqual(ps[-1]['end_date'],'2025-02-28')
  for start,end,code in [('2024-02-28','2024-03-01',409),('2026-01-01','2027-01-01',422),('2026-02-30','2026-03-01',422),('2026-03-01','2026-02-01',422)]:
   q(a,'POST',ep,{'label':start,'start_date':start,'end_date':end},code)
  k=self.create('Parcial','2025-03-01','2025-04-15')
  self.assertEqual(q(a,'GET',ep+'/'+str(k))['periods'][-1]['end_date'],'2025-04-15')
  q(a,'PUT',ep+'/'+str(i)+'/select',{})
  self.assertEqual(q(a,'GET',ep)['selected_id'],i)
  self.assertIsNone(q(b,'GET',self.pb+'/accounting/years')['selected_id'])
  q(b,'GET',ep+'/'+str(i),status=403);q(b,'GET',self.pb+'/accounting/years/'+str(i),status=404)
  q(b,'POST',self.pb+'/accounting/years',{'label':'Desplazado','start_date':'2024-02-29','end_date':'2025-02-28'})
 def test_lock_close_and_history(self):
  q=self.req;a=self.a;i=self.create('Corto','2026-01-15','2026-02-01');ep=self.pa+'/accounting/years/'+str(i)
  p1,p2=q(a,'GET',ep)['periods'];path=ep+'/periods/'+str(p1['id'])
  q(a,'POST',ep+'/close',{'revision':0,'confirm':True,'reason':'Cierre'},409)
  d={'revision':0,'year_revision':0,'status':'bloqueado','reason':'Revisión'}
  q(a,'PUT',path,d);q(a,'PUT',path,d,409)
  co=int(self.pa.rsplit('/',1)[1])
  with base.erp.db() as c:
   with self.assertRaises(HTTPException):open_period(c,co,'2026-01-20')
   self.assertEqual(open_period(c,co,'2026-02-01')['id'],p2['id'])
  q(a,'PUT',path,{'revision':1,'year_revision':1,'status':'abierto','reason':'Corrección'})
  q(a,'PUT',path,{'revision':2,'year_revision':2,'status':'bloqueado','reason':'Validado'})
  q(a,'PUT',ep+'/periods/'+str(p2['id']),{'revision':0,'year_revision':3,'status':'bloqueado','reason':'Validado'})
  q(a,'POST',ep+'/close',{'revision':4,'confirm':False,'reason':'Cierre'},422)
  q(a,'POST',ep+'/close',{'revision':4,'confirm':True,'reason':'Cierre'})
  d=q(a,'GET',ep);self.assertEqual(d['year']['status'],'cerrado');self.assertEqual(len(d['events']),6)
  q(a,'PUT',path,{'revision':3,'year_revision':5,'status':'abierto','reason':'No'},409)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute("UPDATE accounting_years SET status='abierto' WHERE id=?",(i,))
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM accounting_period_events WHERE year_id=?',(i,))
 def test_permissions_and_race(self):
  q=self.req;a,v=self.a,self.v;ep=self.pa+'/accounting/years';i=self.create();path=ep+'/'+str(i)
  uid=q(a,'POST',self.pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW});q(v,'GET',ep,status=403)
  per={k:'none' for k in base.erp.MODULES};per['contabilidad']='read'
  q(a,'PUT',self.pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'PUT',path+'/select',{});self.assertEqual(q(v,'GET',ep)['selected_id'],i);self.assertIsNone(q(a,'GET',ep)['selected_id'])
  p=q(a,'GET',path)['periods'][0];sub=path+'/periods/'+str(p['id'])
  data={'revision':0,'year_revision':0,'status':'bloqueado','reason':'Prueba'}
  q(v,'PUT',sub,data,403)
  per['contabilidad']='write';q(a,'PUT',self.pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  with ThreadPoolExecutor(max_workers=2) as pool:
   results=list(pool.map(lambda client:client.put(sub,json=data).status_code,(a,v)))
  self.assertEqual(sorted(results),[200,409])
  q(v,'PUT',sub,{'revision':1,'year_revision':1,'status':'abierto','reason':'No'},403)
  q(v,'POST',path+'/close',{'revision':1,'confirm':True,'reason':'No'},403)
