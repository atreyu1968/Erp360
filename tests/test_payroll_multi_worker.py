"""FUN-03: multi-worker payroll aggregation, segregation and historical scope."""
from datetime import datetime
from unittest.mock import patch
import test_v03 as base
import hr_attendance
from integrity_report import inspect

class PayrollMultiWorker(base.V03):
 def test_closed_payrolls_by_center_and_open_draft_exclusion(self):
  q=self.req;a=self.a;pa=self.pa;hr=pa+'/hr';pay=pa+'/payroll'
  centers=[q(a,'POST',pa+'/centers',dict(code=code,name=name))['id']
           for code,name in [('A','Central'),('B','Sucursal')]]
  department=q(a,'POST',hr+'/departments',dict(code='ADM',name='Administración'))['id']
  position=q(a,'POST',hr+'/positions',dict(code='AUX',name='Auxiliar',department_id=department))['id']
  workers=[]
  for n,center in enumerate([centers[0],centers[1],centers[0]],1):
   w=q(a,'POST',hr+'/workers',dict(code='AUD-'+str(n),given_name='Persona',surnames='Ensayo '+str(n),
      center_id=center,position_id=position,reason='Alta ficticia'))['id']
   k=q(a,'POST',hr+'/contracts',dict(worker_id=w,code='AUD-CT-'+str(n),kind='Contrato ficticio',
      start_date='2025-01-01',end_date='',weekly_minutes=2400,reason='Ensayo'))['id']
   q(a,'POST',hr+'/contracts/'+str(k)+'/transition',dict(revision=0,state='recorded',reason='Ensayo'))
   for ordinal,kind,stamp in [(0,'in','2025-03-03T08:00:00+00:00'),(1,'out','2025-03-03T16:00:00+00:00')]:
    with patch.object(hr_attendance,'now',return_value=datetime.fromisoformat(stamp)):
     q(a,'POST',hr+'/workers/'+str(w)+'/attendance',dict(kind=kind,ordinal=ordinal,request_key=f'audit-payroll-punch-{n}-{ordinal}'))
   workers.append((w,k))
  q(a,'POST',hr+'/periods/2025-03/close',dict(revision=0,zone='Atlantic/Canary',reason='Ensayo de jornada'))
  concept=q(a,'POST',pay+'/concepts/catalog',dict(code='BASE',label='Salario ficticio',kind='salary',effective='2025-01-01',active=True))['id']
  rule=q(a,'POST',pay+'/contributions/catalog',dict(profile='AUD',code='R1',label='Regla ficticia',
      effective='2025-01-01',base_code='B1',min_cents=0,max_cents=500000,
      worker_ppm=50000,employer_ppm=100000,active=True,source='Parámetros sintéticos'))['id']
  q(a,'POST',pa+'/accounting/accounts/seed',{})
  year=q(a,'POST',pa+'/accounting/years',dict(label='2025',start_date='2025-01-01',end_date='2025-12-31'))['id']
  uid=q(a,'POST',pa+'/users',dict(email='audit-payroll-review@example.org',password=base.PW,role='consulta'))['id']
  rights={k:'none' for k in base.erp.MODULES}
  rights.update(nominas='read',contabilidad='read',nominas_aprobacion='write')
  q(a,'PUT',pa+'/users/'+str(uid),dict(role='consulta',permissions=rights))
  q(self.v,'POST','/api/login',dict(email='audit-payroll-review@example.org',password=base.PW))
  drafts=[]
  for idx,((worker,contract),gross) in enumerate(zip(workers,[120000,180000,99900])):
   i=q(a,'POST',pay,dict(month='2025-03',worker_id=worker,contract_id=contract,period_revision=1))['id']
   drafts.append(i)
   path=pay+'/'+str(i)
   self.assertEqual(q(a,'GET',path)['inputs']['worker']['worked_seconds_closed'],28800)
   q(a,'PUT',path+'/inputs',dict(revision=0,items=[dict(concept_id=concept,amount_cents=gross)]))
   if idx==2:continue
   q(a,'POST',path+'/contributions',dict(revision=0,input_revision=1,profile='AUD',rule_ids=[rule],bases={'B1':gross}))
   q(a,'POST',path+'/withholding',dict(revision=0,input_revision=1,payment_date='2025-03-31',base_cents=gross,rate_bp=500,reference='Retención ficticia'))
   q(a,'POST',path+'/calculation',dict(revision=0,input_revision=1,contribution_revision=1,withholding_revision=1,confirm_no_double_count=True))
   totals=q(a,'GET',path+'/calculation')['calculation']['totals']
   self.assertEqual(totals['net_cents'],gross*90//100)
   self.assertEqual(totals['employer_cost_cents'],gross*110//100)
   proposal=path+'/accounting-proposals'
   opts=q(a,'GET',proposal)
   accounts={x['code']:dict(id=x['id'],revision=x['revision']) for x in opts['accounts']}
   codes={'employer_cost':'642','social_security':'476','withholding':'475','payable':'465'}
   mapping={x['role']:accounts['640' if x['role'].startswith('concept_') else codes[x['role']]] for x in opts['required_items']}
   q(a,'POST',proposal,dict(revision=0,calculation_revision=1,accounts=mapping,confirm_mapping=True,method='synthetic_accounting_v2'))
   p=q(a,'GET',proposal)['proposal']
   self.assertEqual((p['debit_cents'],p['credit_cents']),(gross*110//100,gross*110//100))
   self.assertFalse(p['posted'])
   approval=path+'/approval'
   req=dict(revision=0,action='submit',reason='Ensayo',calculation_revision=1,proposal_revision=1)
   q(a,'POST',approval,req)
   q(a,'POST',approval,{**req,'revision':1,'action':'approve'},403)
   q(self.v,'POST',approval,{**req,'revision':1,'action':'approve'})
   q(self.v,'POST',approval,{**req,'revision':2,'action':'close'})
   self.assertEqual(q(a,'GET',approval)['state'],'closed')
  report=pa+'/payroll-reports?start=2025-03&end=2025-03'
  before=q(a,'GET',report)
  self.assertEqual(before['totals']['payroll_count'],2)
  self.assertEqual(before['excluded_open_drafts'],1)
  self.assertEqual({x['draft_id'] for x in before['items']},set(drafts[:2]))
  for key,amount in [('gross_cents',300000),('worker_contributions_cents',15000),('withholding_cents',15000),
      ('net_cents',270000),('employer_contributions_cents',30000),('employer_cost_cents',330000)]:
   self.assertEqual(before['totals'][key],amount)
   self.assertEqual(sum(x[key] for x in before['centers']),amount)
  self.assertEqual({x['center']:x['net_cents'] for x in before['centers']},{'Central':108000,'Sucursal':162000})
  self.assertFalse(before['legal_validated'])
  q(a,'PUT',pa+'/centers/'+str(centers[0]),dict(code='A',name='Central actualizada'))
  self.assertEqual(q(a,'GET',report),before)
  q(self.b,'GET',report,status=403)
  q(self.b,'GET',self.pb+'/payroll/'+str(drafts[0]),status=404)
  self.assertEqual(q(a,'GET',pa+'/accounting/journal?year_id='+str(year))['total'],0)
  self.assertTrue(inspect(base.erp.DB)['ok'])
