import test_v03 as base
from catalogue_transfer import FIELDS
import csv,io

class CatalogueTransfer(base.V03):
 def test_import_export_lookup(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  header=';'.join(FIELDS)+'\n'
  raw=header+'R-01;Artículo;10,00;7,00;Familia;ud;4006381333931;5,00;Nota\n'
  d={'csv':raw}
  pre=q(a,'POST',pa+'/catalogue-import/preview',d)
  self.assertEqual(pre['summary'],{'crear':1,'actualizar':0,'sin_cambios':0})
  self.assertEqual(q(a,'GET',pa+'/products'),[])
  q(a,'POST',pa+'/catalogue-import/apply',{**d,'token':pre['token']})
  product=q(a,'GET',pa+'/products')[0];pid=product['id']
  self.assertEqual((product['price'],product['cost'],product['tax']),(1000,500,700))
  self.assertEqual(q(a,'GET',pa+'/barcode-search?code=4006381333931')[0]['id'],pid)
  self.assertEqual(q(b,'GET',pb+'/barcode-search?code=4006381333931'),[])
  q(a,'POST',pa+'/catalogue-import/apply',{**d,'token':pre['token']},409)
  updated={'csv':raw.replace('10,00','12,00')}
  pre=q(a,'POST',pa+'/catalogue-import/preview',updated)
  self.assertEqual(pre['summary']['actualizar'],1)
  q(a,'POST',pa+'/catalogue-import/apply',{**updated,'token':pre['token']})
  self.assertEqual(q(a,'GET',pa+'/products')[0]['price'],1000)
  q(a,'POST',pa+'/catalogue-import/apply',{**updated,'token':pre['token'],'update_existing':True})
  product=q(a,'GET',pa+'/products')[0]
  self.assertEqual((product['id'],product['price']),(pid,1200))
  res=a.get(pa+'/catalogue-export')
  self.assertEqual(res.status_code,200)
  exported=list(csv.DictReader(io.StringIO(res.text.lstrip('\ufeff')),delimiter=';'))
  self.assertEqual(exported[0]['price'],'12,00')
  q(a,'POST',pa+'/catalogue-import/preview',{'csv':raw+raw.split('\n')[1]+'\n'},422)
  q(a,'POST',pa+'/catalogue-import/preview',{'csv':raw.replace('10,00','-1')},422)
  q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})
  q(v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  q(v,'POST',pa+'/catalogue-import/preview',d,403)
 def test_formula_export(self):
  from catalogue_transfer import safe_cell
  self.assertEqual(safe_cell('=1+1'),"'=1+1")
  self.assertEqual(safe_cell('normal'),'normal')
