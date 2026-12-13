from datetime import date
import test_v03 as base

class ManagementDashboard(base.V03):
 def test_dashboard(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  year=q(a,'POST',pa+'/accounting/years',{'label':'2025','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
  period=q(a,'GET',pa+'/accounting/years/'+str(year))['periods'][0]['id']
  accounts={}
  for code in ('572','600','700'):
   accounts[code]=q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':'Cuenta '+code})['id']
  journal=pa+'/accounting/journal'
  for n,(dr,cr,cents) in enumerate([('572','700',25000),('600','572',10000)]):
   j=q(a,'POST',journal,{'request_key':'dashboard-create-request-%04d'%n,'date':'2025-01-05','description':'Prueba','lines':[{'account_id':accounts[dr],'debit':cents,'credit':0},{'account_id':accounts[cr],'debit':0,'credit':cents}]})['id']
   q(a,'POST',journal+'/'+str(j)+'/post',{'request_key':'dashboard-post-request-%04d'%n,'revision':0})
  plan=[dict(period_id=period,account_id=accounts['700'],center_id=None,planned_cents=20000),dict(period_id=period,account_id=accounts['600'],center_id=None,planned_cents=9000)]
  bgt=q(a,'POST',pa+'/management/budgets',{'year_id':year,'code':'BASE','name':'Presupuesto','items':plan,'reason':'Ensayo'})
  root=pa+'/management/dashboard'
  opts=q(a,'GET',root+'/options');self.assertEqual(opts['budgets'],[])
  uid=q(a,'POST',pa+'/users',{'email':'dashboard-review@example.org','password':base.PW,'role':'consulta'})['id']
  q(v,'POST','/api/login',{'email':'dashboard-review@example.org','password':base.PW})
  per={k:'none' for k in base.erp.MODULES};per.update(contabilidad='read',gestion='read',gestion_aprobacion='write')
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'POST',pa+'/management/budgets/'+str(bgt['id'])+'/approve',{'revision':1,'digest':bgt['digest'],'reason':'Revisado'})
  args='?year_id='+str(year)+'&start=2025-01-01&end=2025-01-31&budget_id='+str(bgt['id'])
  d=q(a,'GET',root+args)['sections']
  self.assertEqual(d['economics']['data']['margin_cents'],15000)
  self.assertEqual(d['budget']['data']['totals']['margin_variance_cents'],4000)
  self.assertEqual(d['budget']['data']['revision'],2)
  self.assertEqual(d['budget']['data']['alerts']['unfavorable'],1)
  self.assertEqual(d['treasury']['data']['sales']['pending'],0)
  self.assertEqual(d['people']['data']['active_workers'],0)
  self.assertEqual(q(a,'GET',root+args+'&as_of=0')['sections']['economics']['data']['margin_cents'],0)
  self.assertEqual(q(a,'GET',root+args.replace('2025-01-31','2025-01-30'))['sections']['budget']['status'],'unavailable')
  self.assertEqual(q(a,'GET',root+'/options')['budgets'][0]['revision'],2)
  q(b,'GET',root+args,status=403)
  d=q(v,'GET',root+args)['sections']
  for k in ('sales','profitability','treasury','inventory','people'):self.assertEqual(d[k],{'status':'restricted'})
  self.assertEqual(d['economics']['data']['margin_cents'],15000)
  per['contabilidad']='none';per['gestion_aprobacion']='none';per['almacen']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  self.assertEqual(q(v,'GET',root+'/options'),{'years':[],'budgets':[]})
  d=q(v,'GET',root+args)['sections'];self.assertEqual(d['economics'],{'status':'restricted'});self.assertEqual(d['inventory']['status'],'ok')
  per['gestion']='none';q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(v,'GET',root+args,status=403)
  w=q(a,'POST',pa+'/warehouses',{'code':'W','name':'Almacén'})['id']
  cl=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  p=q(a,'POST',pa+'/products',{'sku':'U','name':'Producto','price':'30','tax':'7','cost':'0'})['id']
  q(a,'POST',pa+'/stock-move',{'warehouse_id':w,'product_id':p,'kind':'entrada','quantity':'2','reason':'Coste desconocido'})
  doc=q(a,'POST',pa+'/documents',{'kind':'albaran','contact_id':cl,'lines':[{'product_id':p,'quantity':'1'}]})['id']
  q(a,'POST',pa+'/documents/'+str(doc)+'/dispatch',{'warehouse_id':w})
  today=date.today().isoformat()
  d=q(a,'GET',root+'?start='+today+'&end='+today)['sections']
  self.assertEqual(d['inventory']['data']['references_in_stock'],1)
  self.assertEqual(d['profitability']['data']['dispatch_base_cents'],3000)
  self.assertIsNone(d['profitability']['data']['fifo_margin_cents'])
  self.assertEqual(d['economics']['data'],{'selection_required':True})
