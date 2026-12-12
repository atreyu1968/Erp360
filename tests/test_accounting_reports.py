import io,json,hashlib,zipfile
from openpyxl import load_workbook
import test_v03 as base
from test_accounting_year_end import YearEnd

class Reports(base.V03):
 def fixtures(self):return YearEnd.fixtures(self)
 def lock(self,y):return YearEnd.lock(self,y)
 def test_exports_and_access(self):
  q=self.req;a=self.a;pa=self.pa;ys,chart,z=self.fixtures();y,n=ys
  ep=pa+'/accounting/reports?year_id='+str(y)
  r=a.get(ep+'&kind=diario&format=xlsx');self.assertEqual(r.status_code,200,r.text[:200] if r.status_code!=200 else '')
  self.assertIn('no-store',r.headers['cache-control'])
  wb=load_workbook(io.BytesIO(r.content));self.assertIn('Diario',wb.sheetnames)
  self.assertEqual(wb['Diario'].max_row,9)
  self.assertEqual(wb['Diario']['G2'].value,1000);self.assertEqual(wb['Diario']['G2'].data_type,'n')
  r=a.get(ep+'&kind=mayor&format=xlsx&account_id='+str(chart['572']))
  self.assertEqual(r.status_code,200);wb=load_workbook(io.BytesIO(r.content));self.assertEqual(wb['Mayor'].max_row,3)
  self.assertEqual(wb['Mayor']['I3'].value,1100)
  for kind in ('diario','balance','estados','fiscal'):
   r=a.get(ep+'&kind='+kind+'&format=pdf');self.assertEqual(r.status_code,200,kind);self.assertTrue(r.content.startswith(b'%PDF-'))
  r=a.get(ep+'&kind=estados&format=xlsx&compare_year_id='+str(n));self.assertEqual(r.status_code,200)
  wb=load_workbook(io.BytesIO(r.content));self.assertIn('Comparativo', [c.value for c in wb['Situación patrimonial'][1]])
  self.assertEqual(self.b.get(ep+'&kind=diario&format=xlsx').status_code,403)
  self.assertEqual(a.get(ep+'&kind=diario&format=zip').status_code,422)
  self.assertEqual(a.get(ep+'&kind=cierre&format=zip').status_code,409)
  self.lock(y);path=pa+'/accounting/year-end/'+str(y);p=q(a,'POST',path+'/preview',{'next_year_id':n})
  q(a,'POST',path+'/close',{'next_year_id':n,'confirm':True,'reviewed_adjustments':True,'reason':'Cierre','request_key':'report-close-test-0001','preview_hash':p['preview_hash']})
  r=a.get(ep+'&kind=cierre&format=zip');self.assertEqual(r.status_code,200)
  with zipfile.ZipFile(io.BytesIO(r.content)) as zz:
   m=json.loads(zz.read('manifest.json'))
   self.assertEqual(set(m['files']),{'datos.json','informes.xlsx','informe.pdf'})
   for name,v in m['files'].items():self.assertEqual(hashlib.sha256(zz.read(name)).hexdigest(),v['sha256'])
   wb=load_workbook(io.BytesIO(zz.read('informes.xlsx')));self.assertIn('Apertura',wb.sheetnames)
 def test_formula_text(self):
  from accounting_reports import xlsx,sheet
  b=xlsx({'empresa':'=1+1'},[sheet('Prueba',['Concepto','Importe'],[['=HYPERLINK("https://example.org")',1234],['+1',200]])])
  w=load_workbook(io.BytesIO(b));self.assertEqual(w['Prueba']['A2'].data_type,'s');self.assertEqual(w['Prueba']['B2'].value,12.34)
  self.assertEqual(w['Prueba']['A3'].value,'+1')
