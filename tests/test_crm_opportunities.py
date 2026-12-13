from concurrent.futures import ThreadPoolExecutor
from datetime import date
import sqlite3
import test_v03 as base
from crm_opportunities import weighted

class Opportunities(base.V03):
 def test_opportunities(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  pr=pa+'/crm/prospects';root=pa+'/crm/opportunities'
  data=dict(name='Prospecto A',email='a@test.org',phone='',source='Feria',notes='',do_not_contact=True)
  p=q(a,'POST',pr,data)['id']
  z=q(b,'POST',pb+'/contacts',{'kind':'cliente','name':'Otra empresa'})['id']
  d=dict(title='Implantación',amount_cents=100001,probability_bp=2500,expected_close='2025-01-31',stage='deteccion',reason='Alta',prospect_id=p,contact_id=None)
  self.assertEqual(weighted(2,2500),1)
  q(a,'POST',root,{**d,'contact_id':z},422)
  q(a,'POST',root,{**d,'prospect_id':None,'contact_id':z},404)
  q(a,'POST',root,{**d,'amount_cents':True},422)
  q(a,'POST',root,{**d,'probability_bp':10000},422)
  q(a,'POST',root,{**d,'expected_close':'2025-02-31'},422)
  i=q(a,'POST',root,d)['id'];path=root+'/'+str(i)
  row=q(a,'GET',path)['opportunity']
  self.assertEqual(row['weighted_cents'],25000)
  self.assertTrue(row['origin']['do_not_contact'])
  self.assertEqual(q(a,'GET',root)['open_amount_cents'],100001)
  self.assertEqual(q(a,'GET',root)['open_weighted_cents'],25000)
  self.assertEqual(q(a,'GET',root+'?q=Implantación')['count'],1)
  self.assertEqual(q(a,'GET',root+'?stage=negociacion')['count'],0)
  edit={k:x for k,x in d.items() if k not in ('prospect_id','contact_id')}
  edit.update(revision=1,stage='negociacion',probability_bp=5000,reason='Negociación')
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.put(path,json=edit),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  won={**edit,'revision':2,'stage':'ganada','probability_bp':10000,'reason':'Aceptada'}
  q(a,'PUT',path,won,409)
  q(a,'PUT',pr+'/'+str(p),{**data,'revision':1,'state':'cualificado'})
  customer=q(a,'POST',pr+'/'+str(p)+'/convert',dict(revision=2,contact_id=None,confirm=True))['contact_id']
  q(a,'PUT',path,won)
  x=q(a,'GET',path)
  self.assertEqual(x['opportunity']['origin']['resolved_contact_id'],customer)
  self.assertEqual(x['opportunity']['closed_date'],date.today().isoformat())
  self.assertEqual(len(x['history']),3)
  self.assertEqual(q(a,'GET',root)['open_amount_cents'],0)
  self.assertEqual(q(a,'GET',root)['stages']['ganada']['amount_cents'],100001)
  q(a,'PUT',path,{**won,'revision':3},409)
  q(a,'POST',root,d,409)
  d2={**d,'title':'Renovación','prospect_id':None,'contact_id':customer}
  k=q(a,'POST',root,d2)['id']
  q(a,'PUT',root+'/'+str(k),{**edit,'revision':1,'stage':'perdida','probability_bp':0,'reason':'No aceptada'})
  self.assertEqual(q(a,'GET',root)['stages']['perdida']['weighted_cents'],0)
  q(b,'GET',path,status=403)
  q(b,'GET',pb+'/crm/opportunities/'+str(i),status=404)
  self.assertEqual(q(a,'GET',pa+'/documents'),[])
  uid=q(a,'POST',pa+'/users',{'email':'opp@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'opp@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['crm']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',root,status=403)
  per['clientes']='read';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',root);q(v,'POST',root,d2,403)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM crm_opportunity_events')
  from integrity_report import inspect
  self.assertTrue(inspect(base.erp.DB)['ok'])
