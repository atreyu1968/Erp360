"""FUN-06: reconcile approved budget, journal and independent analytic dimensions."""
import test_v03 as base
from integrity_report import inspect

class ManagementReconciliation(base.V03):
 def test_budget_and_analytic_dimensions(self):
  q=self.req;a=self.a;pa=self.pa
  year=q(a,'POST',pa+'/accounting/years',dict(label='2026',start_date='2026-01-01',end_date='2026-12-31'))['id']
  period=q(a,'GET',pa+'/accounting/years/'+str(year))['periods'][0]['id']
  centers=[q(a,'POST',pa+'/centers',dict(code=code,name=name))['id'] for code,name in [('A','Comercial'),('B','Operaciones')]]
  ac={code:q(a,'POST',pa+'/accounting/accounts',dict(code=code,name='Cuenta '+code))['id'] for code in ('572','700','629')}
  bp=pa+'/management/budgets'
  plan=[dict(period_id=period,account_id=ac[code],center_id=center,planned_cents=amount)
        for code,center,amount in [('700',centers[0],250000),('629',centers[0],80000),('629',centers[1],70000)]]
  created=q(a,'POST',bp,dict(year_id=year,code='AUD',name='Presupuesto ensayo',items=plan,reason='Prueba'))
  path=bp+'/'+str(created['id'])
  reviewer=q(a,'POST',pa+'/users',dict(email='audit-management@example.org',password=base.PW,role='consulta'))['id']
  permissions={k:'none' for k in base.erp.MODULES}
  permissions.update(contabilidad='read',gestion='read',gestion_aprobacion='write')
  q(a,'PUT',pa+'/users/'+str(reviewer),dict(role='consulta',permissions=permissions))
  q(self.v,'POST','/api/login',dict(email='audit-management@example.org',password=base.PW))
  approval=dict(revision=1,digest=created['digest'],reason='Revisión independiente')
  q(a,'POST',path+'/approve',approval,403)
  q(self.v,'POST',path+'/approve',approval)
  comparison=path+'/comparison'
  journal=pa+'/accounting/journal'
  def entry(key,dr,cr,amount,center,post=True):
   j=q(a,'POST',journal,dict(request_key='management-audit-create-'+key,date='2026-01-10',description='Ensayo '+key,center_id=center,
     lines=[dict(account_id=ac[dr],debit=amount,credit=0),dict(account_id=ac[cr],debit=0,credit=amount)]))['id']
   if not post:
    x=q(a,'GET',journal+'/'+str(j))
    self.assertEqual(x['status'],'borrador')
    self.assertTrue(all('id' not in l for l in x['lines']))
    return None
   q(a,'POST',journal+'/'+str(j)+'/post',dict(request_key='management-audit-post-'+key,revision=0))
   x=q(a,'GET',journal+'/'+str(j))
   self.assertEqual(x['status'],'contabilizado')
   return next(l['id'] for l in x['lines'] if l['account_id']!=ac['572'])
  income=entry('income','572','700',270000,centers[0])
  commercial=entry('commercial','629','572',75000,centers[0])
  operations=entry('operations','629','572',90000,centers[1])
  shared=entry('shared','629','572',20000,None)
  cut=q(a,'GET',comparison)['as_of']
  entry('draft','629','572',999999,centers[0],False)
  result=q(a,'GET',comparison)
  self.assertEqual(result['as_of'],cut)
  self.assertEqual(result['totals'],dict(planned_income_cents=250000,planned_expense_cents=150000,
    actual_income_cents=270000,actual_expense_cents=185000,planned_margin_cents=100000,
    actual_margin_cents=85000,margin_variance_cents=-15000))
  by_key={(r['account_code'],r['center_id']):r for r in result['rows']}
  self.assertEqual(by_key['700',centers[0]]['favorable_cents'],20000)
  self.assertEqual(by_key['629',centers[0]]['favorable_cents'],5000)
  self.assertEqual(by_key['629',centers[1]]['favorable_cents'],-20000)
  self.assertFalse(by_key['629',None]['budgeted'])
  self.assertEqual(by_key['629',None]['favorable_cents'],-20000)
  analytics=pa+'/management/analytics'
  cost=q(a,'POST',analytics+'/dimensions',dict(code='COSTE',name='Centros de coste'))['id']
  proj=q(a,'POST',analytics+'/dimensions',dict(code='PROY',name='Proyectos'))['id']
  def value(dim,code):
   return q(a,'POST',analytics+'/dimensions/'+str(dim)+'/values',dict(code=code,name=code))['id']
  commercial_value,operations_value=value(cost,'COM'),value(cost,'OPE')
  project=value(proj,'P1')
  def allocate(line,dim,items,revision=0):
   return q(a,'PUT',analytics+'/lines/'+str(line),dict(dimension_id=dim,revision=revision,
       items=[dict(value_id=v,cents=cents) for v,cents in items],reason='Imputación ensayo'))
  for line,v,amount in [(income,commercial_value,270000),(commercial,commercial_value,75000),(operations,operations_value,90000)]:
   allocate(line,cost,[(v,amount)])
  allocate(shared,cost,[(commercial_value,12000),(operations_value,8000)])
  for line,amount in [(income,270000),(commercial,75000),(operations,90000),(shared,20000)]:
   allocate(line,proj,[(project,amount)])
  url=analytics+'/report?year_id='+str(year)+'&dimension_id='+str(cost)
  report=q(a,'GET',url)
  self.assertTrue(report['reconciled'])
  self.assertEqual(report['fully_allocated_lines'],4)
  self.assertEqual(report['totals'],dict(income_cents=270000,expense_cents=185000,margin_cents=85000))
  groups={x['value_id']:x for x in report['groups']}
  self.assertEqual(groups[commercial_value]['margin_cents'],183000)
  self.assertEqual(groups[operations_value]['expense_cents'],98000)
  self.assertEqual(groups[None]['expense_cents'],0)
  self.assertEqual(q(a,'GET',url.replace('dimension_id='+str(cost),'dimension_id='+str(proj)))['totals'],report['totals'])
  allocation_cut=report['allocation_cut']
  allocate(shared,cost,[(commercial_value,10000),(operations_value,9000)],1)
  revised=q(a,'GET',url)
  self.assertEqual(revised['totals'],report['totals'])
  self.assertEqual(next(x for x in revised['groups'] if x['value_id'] is None)['expense_cents'],1000)
  self.assertEqual(q(a,'GET',url+'&allocation_cut='+str(allocation_cut))['groups'],report['groups'])
  self.assertEqual(q(a,'GET',comparison),result)
  entry('later','572','700',10000,centers[0])
  self.assertEqual(q(a,'GET',comparison)['totals']['actual_margin_cents'],95000)
  self.assertEqual(q(a,'GET',comparison+'?as_of='+str(cut))['totals'],result['totals'])
  historic=q(a,'GET',url+'&as_of='+str(cut)+'&allocation_cut='+str(allocation_cut))
  self.assertEqual(historic['groups'],report['groups'])
  q(self.b,'GET',comparison,status=403)
  q(self.b,'GET',url,status=403)
  self.assertTrue(inspect(base.erp.DB)['ok'])
