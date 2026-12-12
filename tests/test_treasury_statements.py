import base64,io,sqlite3
from concurrent.futures import ThreadPoolExecutor
from openpyxl import Workbook
import test_v03 as base
import test_treasury as treasury
from integrity_report import inspect

class BankStatements(base.V03):
 def fixtures(self):
  q=self.req;a=self.a;pa=self.pa;chart,z,y=treasury.Treasury.fixtures(self)
  bban='00000000000000000001';iban='ES'+str(98-int(bban+'142800')%97).zfill(2)+bban
  tid=q(a,'POST',pa+'/treasury/accounts',{'code':'BANK','kind':'banco','name':'Banco de pruebas','account_id':chart['57200001'],'iban':iban})['id']
  return tid,iban,y
 def payload(self,tid,iban):
  return {'treasury_id':tid,'iban':iban,'format':'csv','separator':';','encoding':'utf-8-sig','decimal':',','date_format':'%d/%m/%Y',
    'filename':'test.csv','file':base64.b64encode('Fecha;Valor;Concepto;Importe;Ref\n01/08/2026;02/08/2026;Abono;100,00;A\n03/08/2026;;Cargo;-25,00;B\n03/08/2026;;Cargo;-25,00;B\n'.encode()).decode(),
    'mapping':{'booking_date':'Fecha','value_date':'Valor','description':'Concepto','amount':'Importe','reference':'Ref'},
    'start_date':'2026-08-01','end_date':'2026-08-31','opening':1000,'closing':6000}
 def test_import_idempotency_continuity_and_no_posting(self):
  q=self.req;a=self.a;pa=self.pa;tid,iban,y=self.fixtures();ep=pa+'/treasury/statements';d=self.payload(tid,iban)
  x=q(a,'POST',ep+'/inspect',d);self.assertEqual(x['row_count'],3);self.assertEqual(x['headers'][0],'Fecha')
  q(a,'POST',ep+'/preview',{**d,'closing':5999},422)
  q(a,'POST',ep+'/preview',{**d,'iban':'ES0000000000000000000001'},422)
  q(a,'POST',ep+'/preview',{**d,'mapping':{'booking_date':'Fecha','amount':'Fecha','description':'Concepto'}},422)
  q(a,'POST',ep+'/preview',{**d,'start_date':'2026-08-02'},422)
  v=q(a,'POST',ep+'/preview',d);self.assertEqual(v['proposal']['credits'],10000);self.assertEqual(v['proposal']['debits'],5000)
  req={**d,'preview_hash':v['preview_hash'],'confirm':True,'request_key':'bank-import-test-0001'}
  q(a,'POST',ep,{**req,'preview_hash':'bad'},409)
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.post(ep,json=req),range(2)))
  self.assertEqual([r.status_code for r in rs],[200,200]);self.assertEqual(rs[0].json()['id'],rs[1].json()['id'])
  i=rs[0].json()['id'];x=q(a,'GET',ep+'/'+str(i));self.assertEqual(len(x['data']['movements']),3)
  self.assertEqual(x['data']['movements'][1]['amount'],-2500);self.assertEqual(x['data']['movements'][2]['amount'],-2500)
  q(a,'POST',ep+'/preview',d,409)
  wb=Workbook();ws=wb.active;ws.title='Banco';ws.append(['Fecha','Concepto','Importe']);ws.append(['2026-09-01','Ingreso',50.25])
  b=io.BytesIO();wb.save(b)
  p={**d,'format':'xlsx','sheet':'Banco','filename':'test.xlsx','file':base64.b64encode(b.getvalue()).decode(),'date_format':'%Y-%m-%d','decimal':'.',
      'mapping':{'booking_date':'Fecha','description':'Concepto','amount':'Importe'},'start_date':'2026-09-01','end_date':'2026-09-30','opening':6000,'closing':11025}
  q(a,'POST',ep+'/preview',{**p,'opening':5000,'closing':10025},409)
  v=q(a,'POST',ep+'/preview',p);q(a,'POST',ep,{**p,'confirm':True,'preview_hash':v['preview_hash'],'request_key':'bank-import-test-0002'})
  self.assertEqual(len(q(a,'GET',ep)),2)
  self.assertEqual(q(a,'GET',pa+'/treasury/balances?year_id='+str(y))['total_mapped'],0)
  self.assertTrue(inspect(base.erp.DB)['ok'])
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM treasury_bank_movements WHERE statement_id=?',(i,))
 def test_permissions_and_formula_rejection(self):
  q=self.req;a=self.a;pa=self.pa;tid,iban,y=self.fixtures();ep=pa+'/treasury/statements';d=self.payload(tid,iban)
  wb=Workbook();ws=wb.active;ws.append(['Fecha','Concepto','Importe']);ws.append(['2026-08-01','Formula','=1+1'])
  b=io.BytesIO();wb.save(b)
  q(a,'POST',ep+'/inspect',{'format':'xlsx','file':base64.b64encode(b.getvalue()).decode()},422)
  q(self.b,'GET',ep,status=403);q(self.b,'POST',ep.replace(pa,self.pb)+'/preview',d,404)
  uid=q(a,'POST',pa+'/users',{'email':'v@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'v@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per['tesoreria']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per});q(self.v,'GET',ep)
  q(self.v,'POST',ep+'/inspect',d,403);q(self.v,'POST',ep+'/preview',d,403)
