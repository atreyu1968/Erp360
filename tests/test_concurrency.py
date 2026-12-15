from contextlib import closing
import test_v03 as base
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from pathlib import Path
import subprocess,sys,sqlite3
from integrity_report import inspect

class ConcurrentOperations(base.V03):
 def race(self,requests):
  barrier=Barrier(len(requests))
  def run(args):
   client,method,path,data=args
   barrier.wait(timeout=10)
   return client.request(method,path,json=data).status_code
  with ThreadPoolExecutor(max_workers=len(requests)) as pool:
   return sorted(pool.map(run,requests))
 def second_admin(self):
  self.req(self.a,'POST',self.pa+'/users',{'email':'v@example.org','password':base.PW,'role':'admin'})
  self.req(self.v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  return self.v
 def test_race_reserve_and_dispatch(self):
  q=self.req;a=self.a;v=self.second_admin();pa=self.pa
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'10','reason':'Inicial'})
  orders=[q(a,'POST',pa+'/documents',{'kind':'pedido','contact_id':cl,'lines':[{'product_id':p,'quantity':'7'}]})['id'] for _ in range(2)]
  self.assertEqual(self.race([(client,'POST',pa+f'/documents/{i}/reserve',{'warehouse_id':w}) for client,i in zip((a,v),orders)]),[200,409])
  rs=q(a,'GET',pa+'/reservations');self.assertEqual(len(rs),1)
  row=q(a,'GET',pa+'/stock')[0];self.assertEqual((row['quantity'],row['reserved_qty'],row['available_qty']),(10000,7000,3000))
  i=q(a,'POST',pa+f"/documents/{rs[0]['order_id']}/convert")['id']
  self.assertEqual(self.race([(client,'POST',pa+f'/documents/{i}/dispatch',{'warehouse_id':w}) for client in (a,v)]),[200,409])
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],3000)
  self.assertEqual(q(a,'GET',pa+'/reservations'),[])
  self.assertTrue(inspect(base.erp.DB)['ok'])
 def test_race_product_and_admin_removal(self):
  q=self.req;a=self.a;v=self.second_admin();pa=self.pa
  d={'sku':'P','name':'Producto','price':'10','tax':'7'}
  self.assertEqual(self.race([(client,'POST',pa+'/products',d) for client in (a,v)]),[200,409])
  self.assertEqual(len(q(a,'GET',pa+'/products')),1)
  uid={x['email']:x['id'] for x in q(a,'GET',pa+'/users')}
  self.assertEqual(self.race([(client,'PUT',pa+f'/users/{uid[email]}',{'role':'consulta'}) for client,email in ((a,'a@example.org'),(v,'v@example.org'))]),[200,409])
  with base.erp.db() as c:
   self.assertEqual(c.execute("SELECT COUNT(*) FROM memberships WHERE company_id=? AND role='admin'",(int(pa.split('/')[-1]),)).fetchone()[0],1)
 def test_backup_restore_and_isolation(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7'})['id']
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'5','reason':'Inicial'})
  q(b,'GET',pa+'/stock',status=403);q(b,'PUT',pb+f'/products/{p}/trace-policy',{'mode':'serie'},404)
  root=Path(__file__).resolve().parents[1]
  subprocess.run([sys.executable,str(root/'backup.py'),str(base.erp.DB)],cwd=self.tmp.name,check=True,capture_output=True,text=True)
  copy=next((Path(self.tmp.name)/'backups').glob('*.sqlite3'))
  self.assertTrue(inspect(copy)['ok'])
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'2','reason':'Posterior'})
  original=base.erp.DB
  try:
   base.erp.DB=copy;base.erp.init()
   self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],5000)
   self.assertEqual(q(b,'GET',pb+'/stock'),[])
  finally:base.erp.DB=original
  self.assertEqual(q(a,'GET',pa+'/stock')[0]['quantity'],7000)
  with closing(sqlite3.connect(copy)) as c, c:c.execute('UPDATE stock_movements SET quantity=-1000')
  self.assertFalse(inspect(copy)['ok'])
