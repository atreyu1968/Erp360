from contextlib import closing
import sys,tempfile,unittest,sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import app as erp
from fastapi.testclient import TestClient
H={'X-ERP-Request':'1'};PW='UnaClaveDePrueba-2026'
class V03(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  original=erp.DB;self.addCleanup(setattr,erp,'DB',original);erp.DB=Path(self.tmp.name)/'erp.sqlite3'
  # Recreate actual 0.2 schema before migrating, including old records.
  with closing(sqlite3.connect(erp.DB)) as c, c:
   c.executescript(erp.SCHEMA);c.execute("INSERT INTO companies(id,name,tax_id,region) VALUES(99,'Empresa antigua','X','IGIC')");c.execute("INSERT INTO contacts(company_id,kind,name,tax_id,email,phone) VALUES(99,'cliente','Cliente antiguo','','','')")
  erp.init();erp.init()
  self.root,self.a,self.b,self.v=[TestClient(erp.app,headers=H) for _ in range(4)]
  for client in (self.root,self.a,self.b,self.v):self.addCleanup(client.close)
  self.req(self.root,'POST','/api/setup',{'email':'root@example.org','password':PW})
  self.paths=[]
  for client,tag in [(self.a,'a'),(self.b,'b')]:
   co=self.req(self.root,'POST','/api/companies',{'name':tag,'tax_id':tag,'region':'IGIC','admin_email':tag+'@example.org','admin_password':PW})['id'];self.paths.append('/api/c/'+str(co));self.req(client,'POST','/api/login',{'email':tag+'@example.org','password':PW})
  self.pa,self.pb=self.paths
 def req(self,c,method,path,data=None,status=200):
  r=c.request(method,path,**({'json':data} if data is not None else {}));self.assertEqual(r.status_code,status,r.text);return r.json()
 def test_migration(self):
  with erp.db() as c:
   self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0],112);self.assertEqual(c.execute('SELECT name,active FROM contacts WHERE company_id=99').fetchone()[:],('Cliente antiguo',1))
 def test_master_data_and_centers(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  ca=q(a,'POST',pa+'/centers',{'code':'01','name':'Central'})['id'];cb=q(b,'POST',pb+'/centers',{'code':'01','name':'Otra'})['id'];q(a,'POST',pa+'/centers',{'code':'01','name':'Dup'},409);q(a,'PUT',pa+f'/centers/{cb}',{'code':'02','name':'No'},404)
  q(a,'PUT',pa+f'/centers/{ca}',{'code':'01','name':'Sucursal','city':'Adeje'});q(a,'PUT',pa+'/profile',{'name':'Empresa A','trade_name':'Atlántico','city':'Adeje'});self.assertEqual(q(a,'GET',pa+'/profile')['trade_name'],'Atlántico')
  ct=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente','address':'Calle 1'})['id'];pr=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7','cost':'5'})['id'];q(a,'PUT',pa+f'/contacts/{ct}',{'name':'Cliente cambiado','address':'Calle 2'});q(a,'PUT',pa+f'/products/{pr}',{'sku':'P','name':'Producto cambiado','price':'12','tax':'7','cost':'6'});self.assertEqual(q(a,'GET',pa+'/products')[0]['cost'],600)
  d={'kind':'presupuesto','contact_id':ct,'center_id':cb,'lines':[{'product_id':pr,'quantity':'1'}]};q(a,'POST',pa+'/documents',d,404);d['center_id']=ca;i=q(a,'POST',pa+'/documents',d)['id'];j=q(a,'POST',pa+f'/documents/{i}/convert',{})['id'];self.assertEqual(q(a,'GET',pa+f'/documents/{j}')['center_id'],ca);self.assertEqual(q(a,'GET',pa+'/documents')[0]['center_name'],'Sucursal');q(a,'PUT',pa+f'/contacts/{ct}',{'name':'Cliente cambiado','active':0});q(a,'POST',pa+'/documents',d,404);self.assertEqual(len(q(a,'GET',pa+'/documents')),2);self.assertEqual(q(a,'GET',pa+'/sales-options')['contacts'],[])
 def test_permissions(self):
  q=self.req;a,v=self.a,self.v;pa=self.pa
  i=q(a,'POST',pa+'/users',{'email':'v@example.org','password':PW,'role':'consulta'})['id'];q(v,'POST','/api/login',{'email':'v@example.org','password':PW});admin=q(a,'GET',pa+'/users')[0]['id'];q(a,'DELETE',pa+f'/users/{admin}',status=409);q(a,'PUT',pa+f'/users/{admin}',{'role':'consulta'},409)
  q(a,'POST',pa+'/contacts',{'kind':'proveedor','name':'Privado'});q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Visible'});per={k:'none' for k in erp.MODULES};per['clientes']='read';per['ventas']='write';q(a,'PUT',pa+f'/users/{i}',{'role':'consulta','permissions':per});self.assertEqual([x['name'] for x in q(v,'GET',pa+'/contacts')],['Visible']);q(v,'GET',pa+'/products',status=403);q(v,'POST',pa+'/contacts',{'kind':'cliente','name':'No'},403);q(v,'GET',pa+'/sales-options');q(v,'GET',pa+'/profile',status=403);q(v,'GET',pa+'/users',status=403);q(a,'DELETE',pa+f'/users/{i}');q(v,'GET',pa+'/contacts',status=403)
