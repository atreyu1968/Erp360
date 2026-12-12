from datetime import date
import test_v03 as base

class FaceRoutes(base.V03):
 def test_routes(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  path=pa+'/billing/face-routes'
  cid=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Entidad de ensayo','tax_id':'B00000002'})['id']
  other=q(b,'POST',pb+'/contacts',{'kind':'cliente','name':'Otra'})['id']
  v={'contact_id':cid,'label':'Contrato ficticio','office':'LAB000001','manager':'LAB000002','unit':'LAB000003','reviewed':date.today().isoformat()}
  q(a,'POST',path,{**v,'contact_id':other},404)
  q(a,'POST',path,{**v,'office':'X'},422)
  i=q(a,'POST',path,v)['id'];q(a,'POST',path,v,409)
  self.assertFalse(q(a,'GET',path)['official_verification'])
  q(b,'GET',path,status=403)
  q(b,'PUT',pb+'/billing/face-routes/'+str(i),{**v,'revision':0},404)
  q(a,'PUT',path+'/'+str(i),{**v,'revision':0,'unit':'LAB000004'})
  self.assertEqual(q(a,'GET',path)['routes'][0]['reviewed'],'')
  q(a,'PUT',path+'/'+str(i),{**v,'revision':0},409)
  sid=q(a,'POST',pa+'/billing/series',{'code':'F','label':'General','year':date.today().year,'kind':'ordinaria'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'P','name':'Servicio','price':'100','tax':'7'})['id']
  source=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':cid,'lines':[{'product_id':p,'quantity':'1'}]})['id']
  draft=q(a,'POST',pa+'/billing/preparations',{'source_id':source,'series_id':sid})['id']
  data={'preparation_id':draft,'route_id':i,'revision':0}
  result=q(a,'POST',pa+'/billing/face-check',data)
  self.assertFalse(result['submission_ready']);self.assertIn('RELACION_SIN_REVISION_MANUAL',result['warnings']);self.assertEqual(result['dir3']['unit'],'LAB000004')
  q(a,'POST',pa+'/billing/face-check',{**data,'revision':1},409)
  q(b,'POST',pa+'/billing/face-check',data,403)
  q(a,'PUT',path+'/'+str(i),{**v,'unit':'LAB000004','revision':1,'active':False})
  q(a,'POST',pa+'/billing/face-check',data,404)
