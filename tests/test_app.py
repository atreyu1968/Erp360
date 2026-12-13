import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app as erp
from fastapi.testclient import TestClient
H={'X-ERP-Request':'1'};PW='UnaClaveDePrueba-2026'
class ERPTest(unittest.TestCase):
 def test_atomic_initial_setup(self):
  with tempfile.TemporaryDirectory() as tmp:
   old=erp.DB
   try:
    erp.DB=Path(tmp)/'setup.sqlite3';erp.init()
    root=TestClient(erp.app,headers=H)
    base={'email':'setup@example.org','password':PW}
    company={'name':'Empresa inicial','tax_id':'B12345678','region':'IGIC','center':{'code':'CENTRAL','name':''}}
    response=root.post('/api/setup',json={**base,'company':company})
    self.assertEqual(response.status_code,422,response.text)
    self.assertTrue(root.get('/api/setup').json()['needed'])
    with erp.db() as c:
     for table in ('users','companies','centers','memberships','sessions','audit'):
      self.assertEqual(c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],0,table)
    company['center']['name']='Sede central'
    response=root.post('/api/setup',json={**base,'company':company})
    self.assertEqual(response.status_code,200,response.text)
    me=root.get('/api/me').json()
    self.assertTrue(me['platform']);self.assertEqual(len(me['companies']),1)
    co=me['companies'][0];self.assertEqual(co['region'],'IGIC');self.assertEqual(co['role'],'admin')
    centers=root.get('/api/c/'+str(co['id'])+'/centers')
    self.assertEqual(centers.status_code,200,centers.text)
    self.assertEqual(centers.json()[0]['name'],'Sede central')
    self.assertEqual(root.post('/api/setup',json=base).status_code,409)
   finally:erp.DB=old
 def test_workflow(self):
  with tempfile.TemporaryDirectory() as tmp:
   erp.DB=Path(tmp)/'test.sqlite3';erp.init()
   root=TestClient(erp.app,headers=H);a=TestClient(erp.app,headers=H);b=TestClient(erp.app,headers=H);v=TestClient(erp.app,headers=H)
   def ok(client,path,data=None,status=200):
    r=client.get(path) if data is None else client.post(path,json=data);self.assertEqual(r.status_code,status,r.text);return r.json()
   ok(root,'/api/setup',{'email':'root@example.org','password':PW});ok(root,'/api/setup',{'email':'root@example.org','password':PW},409)
   for cl,name,em in [(a,'A','a@example.org'),(b,'B','b@example.org')]:
    ok(root,'/api/companies',{'name':name,'tax_id':name,'region':'IGIC','admin_email':em,'admin_password':PW});ok(cl,'/api/login',{'email':em,'password':PW})
   ca=ok(a,'/api/me')['companies'][0]['id'];cb=ok(b,'/api/me')['companies'][0]['id'];pa=f'/api/c/{ca}';pb=f'/api/c/{cb}'
   self.assertEqual(root.get(pa+'/contacts').status_code,403);self.assertEqual(a.get(pb+'/contacts').status_code,403)
   self.assertEqual(a.get('/api/companies').status_code,403)
   ct=ok(a,pa+'/contacts',{'kind':'cliente','name':'Cliente A'})['id'];ctb=ok(b,pb+'/contacts',{'kind':'cliente','name':'Cliente B'})['id'];pr=ok(a,pa+'/products',{'sku':'X','name':'Artículo','price':'1200.00','tax':'7'})['id'];prb=ok(b,pb+'/products',{'sku':'X','name':'Otro','price':'1','tax':'7'})['id']
   self.assertEqual(len(ok(a,pa+'/contacts')),1);self.assertEqual(ok(a,pa+'/contacts')[0]['name'],'Cliente A')
   for ct1,pr1 in [(ctb,pr),(ct,prb)]:ok(a,pa+'/documents',{'kind':'presupuesto','contact_id':ct1,'lines':[{'product_id':pr1,'quantity':'1'}]},404)
   i=ok(a,pa+'/documents',{'kind':'presupuesto','contact_id':ct,'lines':[{'product_id':pr,'quantity':'1'}]})['id'];self.assertEqual(ok(a,pa+'/documents')[0]['total'],128400)
   self.assertEqual(b.get(pb+'/documents/'+str(i)).status_code,404)
   j=ok(a,pa+f'/documents/{i}/convert',{})['id'];ok(a,pa+f'/documents/{i}/convert',{},409)
   k=ok(a,pa+f'/documents/{j}/convert',{})['id'];f=ok(a,pa+f'/documents/{k}/convert',{})['id'];ok(a,pa+f'/documents/{f}/convert',{},422)
   self.assertEqual(ok(a,pa+'/documents')[0]['kind'],'factura_borrador');self.assertEqual(ok(a,pa+'/documents')[0]['total'],128400)
   ok(a,pa+'/users',{'email':'v@example.org','password':PW,'role':'consulta'});ok(v,'/api/login',{'email':'v@example.org','password':PW});ok(v,pa+'/contacts');ok(v,pa+'/contacts',{'kind':'cliente','name':'No'},403);self.assertEqual(v.get(pa+'/audit').status_code,403)
   self.assertEqual(a.post(pa+'/contacts',headers={'X-ERP-Request':'0'},json={'kind':'cliente','name':'No'}).status_code,403)
   self.assertTrue(len(ok(a,pa+'/audit'))>=8);ok(a,'/api/logout',{});self.assertEqual(a.get(pa+'/contacts').status_code,401)
   erp.init();ok(a,'/api/login',{'email':'a@example.org','password':PW});self.assertEqual(len(ok(a,pa+'/documents')),4)
if __name__=='__main__':unittest.main()
