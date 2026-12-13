from concurrent.futures import ThreadPoolExecutor
import test_v03 as base

class CRM(base.V03):
 def test_prospects(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  ep=pa+'/crm/prospects';other=pb+'/crm/prospects'
  data=dict(name='Empresa potencial',email='INFO@EXAMPLE.ORG',phone='922000001',source='Feria',notes='Solicitud recibida',do_not_contact=True)
  i=q(a,'POST',ep,data)['id'];path=ep+'/'+str(i)
  q(a,'POST',ep,data,409)
  q(b,'POST',other,data)
  q(a,'POST',ep,{**data,'email':'incorrecto'},422)
  q(b,'GET',path,status=403)
  q(b,'GET',other+'/'+str(i),status=404)
  self.assertEqual(q(a,'GET',ep+'?q=empresa')['count'],1)
  q(a,'POST',path+'/convert',dict(revision=1,contact_id=None,confirm=True),409)
  d={**data,'revision':1,'state':'cualificado'}
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.put(path,json=d),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  j=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Empresa potencial','email':'info@example.org'})['id']
  z=q(b,'POST',pb+'/contacts',{'kind':'cliente','name':'Otra empresa'})['id']
  self.assertEqual(q(a,'GET',path+'/matches')['matches'][0]['id'],j)
  cv=dict(revision=2,contact_id=None,confirm=True)
  q(a,'POST',path+'/convert',cv,409)
  q(a,'POST',path+'/convert',{**cv,'contact_id':z},404)
  q(a,'POST',path+'/convert',{**cv,'contact_id':j,'confirm':False},422)
  self.assertEqual(q(a,'POST',path+'/convert',{**cv,'contact_id':j})['contact_id'],j)
  q(a,'POST',path+'/convert',{**cv,'contact_id':j},409)
  self.assertEqual(len(q(a,'GET',pa+'/contacts')),1)
  self.assertEqual(q(a,'GET',path)['prospect']['state'],'convertido')
  self.assertEqual(len(q(a,'GET',path)['history']),3)
  q(a,'PUT',path,{**d,'revision':3},409)
  new={**data,'name':'Nuevo cliente','email':'nuevo@example.org'}
  k=q(a,'POST',ep,new)['id'];p=ep+'/'+str(k)
  q(a,'PUT',p,{**new,'revision':1,'state':'cualificado'})
  uid=q(a,'POST',pa+'/users',{'email':'crm-user@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'crm-user@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['crm']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',ep);q(v,'POST',ep,new,403);q(v,'GET',p+'/matches',status=403)
  per['crm']='write';per['clientes']='read';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'POST',p+'/convert',cv,403)
  per['clientes']='write';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  result=q(v,'POST',p+'/convert',cv)
  self.assertTrue(result['do_not_contact'])
  self.assertEqual(len(q(a,'GET',pa+'/contacts')),2)
  self.assertEqual(q(a,'GET',ep+'?state=convertido')['count'],2)
  from integrity_report import inspect
  self.assertTrue(inspect(base.erp.DB)['ok'])
