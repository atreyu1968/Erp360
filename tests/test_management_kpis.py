import io,sqlite3
from concurrent.futures import ThreadPoolExecutor
from openpyxl import load_workbook
import test_v03 as base
from management_kpis import status

class KPIs(base.V03):
 def test_status(self):
  g={'target':100,'direction':'min','tolerance':10,'active':True}
  self.assertEqual(status(None,g),'unknown')
  self.assertEqual(status(100,g),'met')
  self.assertEqual(status(90,g),'warning')
  self.assertEqual(status(89,g),'missed')
  self.assertEqual(status(110,{**g,'direction':'max'}),'warning')
  self.assertEqual(status(0,{**g,'active':False}),'no_goal')
 def test_kpis(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa=self.pa
  year=q(a,'POST',pa+'/accounting/years',{'label':'2025','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
  acc={}
  for code in ('572','700','600'):
   acc[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  for n,(dr,cr,cents,day) in enumerate([('572','700',10000,'2025-01-05'),('572','700',20000,'2025-02-05'),('600','572',5000,'2025-02-06')]):
   j=q(a,'POST',pa+'/accounting/journal',{'request_key':'kpi-create-request-%04d'%n,'date':day,'description':'Prueba','lines':[{'account_id':acc[dr],'debit':cents,'credit':0},{'account_id':acc[cr],'debit':0,'credit':cents}]})['id']
   q(a,'POST',pa+'/accounting/journal/'+str(j)+'/post',{'request_key':'kpi-post-request-%04d'%n,'revision':0})
  root=pa+'/management/kpis';dates='?start=2025-02-01&end=2025-02-28'
  args=dates+'&year_id='+str(year)+'&compare_start=2025-01-01&compare_end=2025-01-28&compare_year_id='+str(year)
  path=root+'/goals/income'+dates
  goal={'target':21000,'tolerance':1000,'direction':'min','active':True}
  d={'revision':0,'goal':goal,'reason':'Objetivo mensual'}
  q(a,'PUT',path,{**d,'goal':{**goal,'target':True}},422)
  q(a,'PUT',path,d)
  q(a,'PUT',path,d,409)
  items={x['metric']:x for x in q(a,'GET',root+args)['items']}
  self.assertEqual(items['income']['value'],20000)
  self.assertEqual(items['income']['previous'],10000)
  self.assertEqual(items['income']['difference'],10000)
  self.assertEqual(items['income']['status'],'warning')
  self.assertEqual(items['margin_rate']['value'],7500)
  self.assertIsNone(items['workers']['value'])
  self.assertEqual(items['workers']['status'],'unknown')
  q(a,'GET',root+args.replace('2025-01-28','2025-01-29'),status=422)
  revised={'revision':1,'goal':{**goal,'target':19000},'reason':'Revisión'}
  with ThreadPoolExecutor(max_workers=2) as pool:rs=list(pool.map(lambda _:a.put(path,json=revised),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  self.assertEqual(len(q(a,'GET',path)['items']),2)
  self.assertEqual(next(x for x in q(a,'GET',root+args)['items'] if x['metric']=='income')['status'],'met')
  q(b,'GET',root+args,status=403)
  uid=q(a,'POST',pa+'/users',{'email':'kpi-read@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'kpi-read@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per.update(gestion='read',contabilidad='read')
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  self.assertEqual(len(q(v,'GET',root+args)['items']),4)
  q(v,'PUT',path,{**revised,'revision':2},403)
  q(v,'GET',root+'/goals/workers'+dates,status=403)
  x=v.get(root+'/export'+args+'&format=xlsx');self.assertEqual(x.status_code,200)
  wb=load_workbook(io.BytesIO(x.content))
  self.assertEqual(wb.sheetnames,['Identificación','Importes','Porcentajes','Recuentos','Fuentes'])
  self.assertEqual(wb['Importes']['B2'].value,200)
  self.assertEqual(wb['Recuentos'].max_row,1)
  p=v.get(root+'/export'+args+'&format=pdf');self.assertEqual(p.status_code,200);self.assertTrue(p.content.startswith(b'%PDF'))
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM management_kpi_goals')
  from integrity_report import inspect
  result=inspect(base.erp.DB);self.assertTrue(result['ok'],result)
