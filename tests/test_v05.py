import test_v03 as base

class CatalogueInventory(base.V03):
 def test_catalogue(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  f=q(a,'POST',pa+'/families',{'code':'F','name':'Familia'})['id']
  sub=q(a,'POST',pa+'/families',{'code':'S','name':'Subfamilia','parent_id':f})['id']
  q(a,'POST',pa+'/families',{'code':'X','name':'Nivel tres','parent_id':sub},422)
  q(b,'POST',pb+'/families',{'code':'X','name':'Ajena','parent_id':f},404)
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7','cost':'5'})['id']
  q(a,'PUT',pa+f'/products/{p}/classification',{'family_id':sub,'brand':'Marca','manufacturer':'Fábrica','pack_qty':'12'})
  c=q(a,'GET',pa+'/catalogue');self.assertEqual(c['classifications'][0]['pack_qty'],12000)
  self.assertEqual(c['classifications'][0]['parent_name'],'Familia')
  q(b,'PUT',pb+f'/products/{p}/classification',{'family_id':sub},404)
  self.assertEqual(q(b,'GET',pb+'/catalogue'),{'families':[],'classifications':[]})
 def test_inventory(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Central'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7','cost':'5'})['id']
  p2=q(a,'POST',pa+'/products',{'sku':'Z','name':'Producto 2','price':'10','tax':'7','cost':'5'})['id']
  m={'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'10','reason':'Inicial'}
  q(a,'POST',pa+'/stock-move',m)
  d={'warehouse_id':w,'product_ids':[p,p2],'reason':'Recuento'}
  i=q(a,'POST',pa+'/inventories',d)['id'];path=pa+f'/inventories/{i}'
  lines=q(a,'GET',path)['lines'];self.assertEqual([x['expected_qty'] for x in lines],[10000,0])
  amounts={'lines':[{'line_id':lines[0]['id'],'quantity':'8'},{'line_id':lines[1]['id'],'quantity':'2'}]}
  q(b,'GET',pb+f'/inventories/{i}',status=404)
  q(a,'POST',path+'/close',{'lines':amounts['lines'][:1]},422)
  q(a,'POST',path+'/close',amounts)
  self.assertEqual({x['product_id']:x['quantity'] for x in q(a,'GET',pa+'/stock')},{p:8000,p2:2000})
  q(a,'POST',path+'/close',amounts,409)
  j=q(a,'POST',pa+'/inventories',d)['id'];path2=pa+f'/inventories/{j}'
  lines2=q(a,'GET',path2)['lines']
  q(a,'POST',pa+'/stock-move',{**m,'quantity':'1'})
  q(a,'POST',path2+'/close',{'lines':[{'line_id':x['id'],'quantity':'0'} for x in lines2]},409)
  self.assertEqual(q(a,'GET',path2)['status'],'abierto')
  q(a,'POST',path2+'/cancel')
  self.assertEqual({x['product_id']:x['quantity'] for x in q(a,'GET',pa+'/stock')},{p:9000,p2:2000})
  q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  q(v,'POST',pa+'/inventories',d,403)
