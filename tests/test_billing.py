import test_v03 as base

class Billing(base.V03):
 def test_draft_snapshot(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  s={'code':'F','label':'General','year':2026,'kind':'ordinaria','first_number':1}
  sid=q(a,'POST',pa+'/billing/series',s)['id'];other=q(b,'POST',pb+'/billing/series',s)['id']
  q(a,'POST',pa+'/billing/series',s,409)
  c=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente','tax_id':'X'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'10','tax':'7'})['id']
  source=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':c,'lines':[{'product_id':p,'quantity':'2'}]})['id']
  self.assertEqual(q(a,'GET',pa+'/billing/sources')[0]['id'],source)
  d={'source_id':source,'series_id':sid}
  q(a,'POST',pa+'/billing/preparations',{**d,'series_id':other},404)
  i=q(a,'POST',pa+'/billing/preparations',d)['id']
  self.assertTrue(q(a,'POST',pa+'/billing/preparations',d)['replayed'])
  self.assertEqual(q(a,'GET',pa+'/billing/sources'),[])
  snap=q(a,'GET',pa+f'/billing/preparations/{i}')
  self.assertIsNone(snap['number']);self.assertEqual(snap['totals'],{'base':2000,'tax':140,'total':2140})
  self.assertEqual(snap['issuer']['region'],'IGIC');self.assertTrue(snap['warnings'])
  q(a,'PUT',pa+f'/contacts/{c}',{'name':'Otro'})
  self.assertEqual(q(a,'GET',pa+f'/billing/preparations/{i}')['customer']['name'],'Cliente')
  self.assertFalse(q(a,'GET',pa+'/billing')['fiscal_issuance'])
  self.assertEqual(q(a,'GET',pa+'/billing')['series'][0]['first_number'],1)
  q(b,'GET',pb+f'/billing/preparations/{i}',status=404)
  self.assertEqual(q(b,'GET',pb+'/billing')['preparations'],[])
  q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'ventas'})
  q(self.v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  q(self.v,'GET',pa+'/billing',status=403)
