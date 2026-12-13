from datetime import date
import test_v03 as base

class Pipeline(base.V03):
 def test_pipeline(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa=self.pa
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente embudo'})['id']
  ep=pa+'/crm/opportunities';board=pa+'/crm/pipeline'
  data=dict(title='Oferta',amount_cents=10001,probability_bp=5000,expected_close='2025-01-31',stage='deteccion',reason='Alta',prospect_id=None,contact_id=c)
  ids=[q(a,'POST',ep,{**data,'title':'Oferta '+str(i)})['id'] for i in range(26)]
  other=q(a,'POST',ep,{**data,'title':'Renovación','expected_close':'2099-12-31'})['id']
  d=q(a,'GET',board);cols={x['stage']:x for x in d['columns']}
  self.assertEqual(d['open_count'],27)
  self.assertEqual(d['open_amount_cents'],270027)
  self.assertEqual(d['open_weighted_cents'],135027)
  self.assertEqual(len(cols['deteccion']['items']),25)
  self.assertEqual(cols['deteccion']['count'],27)
  d=q(a,'GET',board+'?offset_deteccion=25')
  self.assertEqual(len(d['columns'][0]['items']),2)
  self.assertEqual(d['open_count'],27)
  q(a,'GET',board+'?offset_deteccion=1',status=422)
  q(a,'GET',board+'?start=2025-02-01&end=2025-01-01',status=422)
  self.assertEqual(q(a,'GET',board+'?q=Renovaci')['open_count'],1)
  self.assertEqual(q(a,'GET',board+'?start=2025-01-01&end=2025-01-31')['open_count'],26)
  edit={k:x for k,x in data.items() if k not in ('prospect_id','contact_id')}
  q(a,'PUT',ep+'/'+str(ids[0]),{**edit,'revision':1,'stage':'ganada','probability_bp':10000,'reason':'Aceptada'})
  d=q(a,'GET',board)
  self.assertEqual(d['open_count'],26)
  self.assertEqual(d['columns'][3]['count'],1)
  self.assertEqual(d['columns'][3]['weighted_cents'],10001)
  if date.today().isoformat()>'2025-01-31':
   self.assertEqual(q(a,'GET',board+'?overdue=true')['open_count'],25)
  q(b,'GET',board,status=403)
  self.assertEqual(q(b,'GET',self.pb+'/crm/pipeline')['open_count'],0)
  uid=q(a,'POST',pa+'/users',{'email':'pipeline@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'pipeline@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['crm']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',board,status=403)
  per['clientes']='read';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',board)
  q(v,'PUT',ep+'/'+str(other),{**edit,'revision':1,'stage':'propuesta','reason':'Prueba'},403)
