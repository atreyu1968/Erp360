import sqlite3
from concurrent.futures import ThreadPoolExecutor
import test_v03 as base

class Payroll(base.V03):
 def test_draft_scope_and_stale(self):
  self._scenario(False)
 def test_approval_and_close(self):
  self._scenario(True)
 def _scenario(self,close):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb;ep=pa+'/hr'
  z=q(a,'POST',pa+'/centers',{'code':'HR','name':'Central'})['id']
  dep=q(a,'POST',ep+'/departments',{'code':'ADM','name':'Administración'})['id']
  pos=q(a,'POST',ep+'/positions',{'code':'AUX','name':'Auxiliar','department_id':dep})['id']
  w=q(a,'POST',ep+'/workers',{'code':'T1','given_name':'Persona','surnames':'Ficticia','center_id':z,'position_id':pos,'reason':'Inicial'})['id']
  k=q(a,'POST',ep+'/contracts',{'worker_id':w,'code':'CT1','kind':'Ficticio','start_date':'2025-01-01','end_date':'','weekly_minutes':2400,'reason':'Prueba'})['id']
  q(a,'POST',ep+'/contracts/'+str(k)+'/transition',{'revision':0,'state':'recorded','reason':'Prueba'})
  path=pa+'/payroll';period=ep+'/periods/2025-03'
  d={'month':'2025-03','worker_id':w,'contract_id':k,'period_revision':1}
  q(a,'POST',path,d,409)
  if close:
   from datetime import datetime
   from unittest.mock import patch
   import hr_attendance
   attendance=ep+'/workers/'+str(w)+'/attendance'
   for ordinal,kind,stamp in [(0,'in','2025-03-03T08:00:00+00:00'),(1,'out','2025-03-03T16:00:00+00:00')]:
    with patch.object(hr_attendance,'now',return_value=datetime.fromisoformat(stamp)):
     q(a,'POST',attendance,{'kind':kind,'ordinal':ordinal,'request_key':'payroll-chain-attendance-'+str(ordinal)})
  q(a,'POST',period+'/close',{'revision':0,'zone':'UTC','reason':'Prueba'})
  self.assertEqual(q(a,'GET',path+'/options?month=2025-03&worker_id='+str(w))['contracts'][0]['id'],k)
  q(b,'POST',path,d,403)
  q(a,'POST',path,{**d,'period_revision':0},409)
  with ThreadPoolExecutor(max_workers=2) as pool:
   rs=list(pool.map(lambda _:a.post(path,json=d),range(2)))
  self.assertEqual(sorted(r.status_code for r in rs),[200,409])
  i=next(r.json()['id'] for r in rs if r.status_code==200)
  detail=q(a,'GET',path+'/'+str(i));self.assertIsNone(detail['inputs']['calculation']);self.assertFalse(detail['stale'])
  if close:self.assertEqual(detail['inputs']['worker']['worked_seconds_closed'],28800)
  q(b,'GET',pb+'/payroll/'+str(i),status=404)
  ap=path+'/agreements/catalog'
  ag={'code':'SIM','label':'Convenio ficticio','scope':'provincial'}
  aid=q(a,'POST',ap,ag)['id']
  foreign_aid=q(b,'POST',pb+'/payroll/agreements/catalog',ag)['id']
  q(a,'POST',ap,ag,409)
  tab=path+'/agreements/'+str(aid)+'/tables'
  data={'group_code':'G1','label':'Grupo ficticio','effective':'2025-01-01','base_cents':140025,'annual_minutes':105600,'payments':14,'source':'Fuente sintética, no oficial'}
  tid=q(a,'POST',tab,data)['id']
  q(a,'POST',tab,data,409)
  q(a,'POST',tab,{**data,'effective':'2025-02-15'},422)
  q(a,'POST',tab,{**data,'effective':'2025-02-01','base_cents':True},422)
  future=q(a,'POST',tab,{**data,'effective':'2025-04-01','base_cents':150000})['id']
  assign=path+'/contracts/'+str(k)+'/agreement'
  ref=path+'/'+str(i)+'/agreement-reference'
  self.assertIsNone(q(a,'GET',ref)['reference'])
  ass={'agreement_id':aid,'group_code':'G1','effective':'2025-01-01'}
  q(a,'POST',assign,{**ass,'agreement_id':foreign_aid},404)
  q(a,'POST',assign,{**ass,'group_code':'G2'},409)
  q(a,'POST',assign,ass)
  q(a,'POST',assign,ass,409)
  q(b,'GET',ref,status=403)
  rr=q(a,'GET',ref)
  self.assertFalse(rr['verified']);self.assertEqual(rr['reference']['table']['id'],tid)
  self.assertEqual(rr['reference']['table']['base_cents'],140025)
  self.assertNotEqual(rr['reference']['table']['id'],future)
  self.assertEqual(q(a,'GET',path+'/'+str(i))['digest'],detail['digest'])
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_salary_tables')
  cat=path+'/concepts/catalog';inputs=path+'/'+str(i)+'/inputs'
  concept={'code':'BASE','label':'Salario base ficticio','kind':'salary','effective':'2025-01-01','active':True}
  cid=q(a,'POST',cat,concept)['id']
  q(a,'POST',cat,{**concept,'effective':'2025-01-15'},422)
  q(a,'POST',cat,concept,409)
  future=q(a,'POST',cat,{**concept,'effective':'2025-04-01','label':'Nueva versión'})['id']
  ded=q(a,'POST',cat,{**concept,'code':'ANT','label':'Anticipo ficticio','kind':'deduction'})['id']
  foreign=q(b,'POST',pb+'/payroll/concepts/catalog',concept)['id']
  self.assertEqual(q(a,'GET',cat+'?month=2025-03')['items'][1]['id'],cid)
  q(a,'PUT',inputs,{'revision':0,'items':[{'concept_id':future,'amount_cents':100}]},409)
  q(a,'PUT',inputs,{'revision':0,'items':[{'concept_id':foreign,'amount_cents':100}]},409)
  q(a,'PUT',inputs,{'revision':0,'items':[{'concept_id':cid,'amount_cents':True}]},422)
  q(a,'PUT',inputs,{'revision':0,'items':[{'concept_id':cid,'amount_cents':100.5}]},422)
  lines=[{'concept_id':cid,'amount_cents':150025},{'concept_id':ded,'amount_cents':10000}]
  result=q(a,'PUT',inputs,{'revision':0,'items':lines})
  self.assertEqual(result['totals_cents'],{'salary':150025,'non_salary':0,'deduction':10000})
  q(a,'PUT',inputs,{'revision':0,'items':lines},409)
  q(a,'PUT',inputs,{'revision':1,'items':[lines[0],lines[0]]},422)
  q(a,'PUT',inputs,{'revision':1,'items':[lines[0]]})
  self.assertEqual(len(q(a,'GET',inputs)['history']),2)
  cc=path+'/contributions/catalog';sim=path+'/'+str(i)+'/contributions'
  rule={'profile':'SIM','code':'R1','label':'Regla ficticia','effective':'2025-01-01','base_code':'B1','min_cents':100000,'max_cents':200000,'worker_ppm':50000,'employer_ppm':100000,'active':True,'source':'Ficticia, no oficial'}
  rid=q(a,'POST',cc,rule)['id']
  rid2=q(a,'POST',cc,{**rule,'code':'R2','worker_ppm':25000,'employer_ppm':0})['id']
  q(a,'POST',cc,rule,409)
  q(a,'POST',cc,{**rule,'code':'R3','worker_ppm':True},422)
  q(a,'POST',cc,{**rule,'code':'R3','min_cents':300000},422)
  future_rule=q(a,'POST',cc,{**rule,'effective':'2025-04-01','worker_ppm':100000})['id']
  foreign_rule=q(b,'POST',pb+'/payroll/contributions/catalog',rule)['id']
  self.assertEqual([x['id'] for x in q(a,'GET',cc+'?month=2025-03')['items']],[rid,rid2])
  sd={'revision':0,'input_revision':2,'profile':'SIM','rule_ids':[rid,rid2],'bases':{'B1':150010}}
  q(a,'POST',sim,{**sd,'rule_ids':[foreign_rule,rid2]},409)
  q(a,'POST',sim,{**sd,'rule_ids':[future_rule,rid2]},409)
  q(a,'POST',sim,{**sd,'bases':{'B1':99999}},422)
  q(a,'POST',sim,{**sd,'bases':{'B1':150010.5}},422)
  q(a,'POST',sim,{**sd,'bases':{'B1':150010,'B2':1}},422)
  with ThreadPoolExecutor(max_workers=2) as pool:
   sr=list(pool.map(lambda _:a.post(sim,json=sd),range(2)))
  self.assertEqual(sorted(r.status_code for r in sr),[200,409])
  saved=q(a,'GET',sim)['simulation']
  self.assertEqual(saved['worker_cents'],11251)
  self.assertEqual(saved['employer_cents'],15001)
  self.assertFalse(saved['legal_validated'])
  self.assertFalse(q(a,'GET',sim)['outdated'])
  q(b,'GET',sim,status=403)
  wh=path+'/'+str(i)+'/withholding'
  wd={'revision':0,'input_revision':2,'payment_date':'2025-03-31','base_cents':150010,'rate_bp':500,'reference':'Prueba ficticia'}
  q(a,'POST',wh,{**wd,'rate_bp':True},422)
  q(a,'POST',wh,{**wd,'rate_bp':10001},422)
  q(a,'POST',wh,{**wd,'base_cents':-1},422)
  q(a,'POST',wh,{**wd,'payment_date':'2025-02-28'},422)
  q(a,'POST',wh,{**wd,'input_revision':1},409)
  q(b,'POST',wh,wd,403)
  with ThreadPoolExecutor(max_workers=2) as pool:
   wr=list(pool.map(lambda _:a.post(wh,json=wd),range(2)))
  self.assertEqual(sorted(r.status_code for r in wr),[200,409])
  saved_wh=q(a,'GET',wh)['simulation']
  self.assertEqual(saved_wh['withheld_cents'],7501)
  self.assertEqual(saved_wh['tax_year'],2025)
  self.assertFalse(saved_wh['legal_validated'])
  calc=path+'/'+str(i)+'/calculation'
  cd={'revision':0,'input_revision':2,'contribution_revision':1,'withholding_revision':1,'confirm_no_double_count':True}
  q(a,'POST',calc,{**cd,'confirm_no_double_count':False},422)
  q(a,'POST',calc,{**cd,'input_revision':1},409)
  q(b,'POST',calc,cd,403)
  with ThreadPoolExecutor(max_workers=2) as pool:
   cr=list(pool.map(lambda _:a.post(calc,json=cd),range(2)))
  self.assertEqual(sorted(r.status_code for r in cr),[200,409])
  saved_calc=q(a,'GET',calc)['calculation']
  self.assertEqual(saved_calc['totals']['gross_cents'],150025)
  self.assertEqual(saved_calc['totals']['deductions_cents'],18752)
  self.assertEqual(saved_calc['totals']['net_cents'],131273)
  self.assertEqual(saved_calc['totals']['employer_cost_cents'],165026)
  self.assertFalse(q(a,'GET',calc)['outdated'])
  ap11=path+'/'+str(i)+'/accounting-proposals'
  q(a,'POST',pa+'/accounting/accounts/seed',{})
  q(b,'POST',pb+'/accounting/accounts/seed',{})
  opt=q(a,'GET',ap11)
  accounts={v['code']:{'id':v['id'],'revision':v['revision']} for v in opt['accounts']}
  foreign_accounts={v['code']:{'id':v['id'],'revision':v['revision']} for v in q(b,'GET',pb+'/accounting/accounts')['accounts']}
  mapping={'salary':accounts['640'],'employer_cost':accounts['642'],'social_security':accounts['476'],'withholding':accounts['475'],'payable':accounts['465']}
  request11={'revision':0,'calculation_revision':1,'accounts':mapping,'confirm_mapping':True}
  q(a,'POST',ap11,{**request11,'confirm_mapping':False},422)
  q(a,'POST',ap11,{**request11,'calculation_revision':0},409)
  q(a,'POST',ap11,{**request11,'accounts':{**mapping,'salary':{**mapping['salary'],'revision':99}}},409)
  q(a,'POST',ap11,{**request11,'accounts':{**mapping,'salary':foreign_accounts['640']}},404)
  q(a,'POST',ap11,{**request11,'accounts':{k:v for k,v in mapping.items() if k!='payable'}},422)
  q(b,'POST',ap11,request11,403)
  with base.erp.db() as c:
   journal_count=c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0]
  with ThreadPoolExecutor(max_workers=2) as pool:
   results11=list(pool.map(lambda _:a.post(ap11,json=request11),range(2)))
  self.assertEqual(sorted(r.status_code for r in results11),[200,409])
  proposal=q(a,'GET',ap11)['proposal']
  self.assertEqual(proposal['debit_cents'],165026)
  self.assertEqual(proposal['credit_cents'],165026)
  self.assertFalse(proposal['posted'])
  self.assertFalse(q(a,'GET',ap11)['outdated'])
  with base.erp.db() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],journal_count)
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_accounting_proposals')

  opt12=q(a,'GET',ap11)
  items12=opt12['required_items']
  self.assertIn('concept_'+str(cid),[v['role'] for v in items12])
  mapping12={v['role']:mapping['salary'] if v['role'].startswith('concept_') else mapping[v['role']] for v in items12}
  request12={'revision':1,'calculation_revision':1,'accounts':mapping12,'confirm_mapping':True,'method':'synthetic_accounting_v2'}
  q(a,'POST',ap11,{**request12,'accounts':{}},422)
  q(b,'POST',ap11,request12,403)
  with ThreadPoolExecutor(max_workers=2) as pool:
   results12=list(pool.map(lambda _:a.post(ap11,json=request12),range(2)))
  self.assertEqual(sorted(r.status_code for r in results12),[200,409])
  proposal12=q(a,'GET',ap11)['proposal']
  self.assertEqual(proposal12['method'],'synthetic_accounting_v2')
  self.assertEqual(proposal12['debit_cents'],165026)
  self.assertEqual(proposal12['credit_cents'],165026)
  self.assertEqual(q(a,'GET',ap11+'?revision=1')['proposal'],proposal)
  with base.erp.db() as c:
   self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],journal_count)

  approval=path+'/'+str(i)+'/approval'
  review_user=q(a,'POST',pa+'/users',{'email':'reviewer@example.org','password':base.PW,'role':'consulta'})['id']
  per={k:'none' for k in base.erp.MODULES};per.update(nominas='read',contabilidad='read')
  q(a,'PUT',pa+'/users/'+str(review_user),{'role':'consulta','permissions':per})
  q(self.v,'POST','/api/login',{'email':'reviewer@example.org','password':base.PW})
  req13={'revision':0,'action':'submit','reason':'Prueba ficticia','calculation_revision':1,'proposal_revision':2}
  self.assertIn('submit',q(a,'GET',approval)['actions'])
  q(b,'GET',approval,status=403)
  q(a,'POST',approval,{**req13,'proposal_revision':1},409)
  with ThreadPoolExecutor(max_workers=2) as pool:
   results13=list(pool.map(lambda _:a.post(approval,json=req13),range(2)))
  self.assertEqual(sorted(r.status_code for r in results13),[200,409])
  q(a,'POST',approval,{**req13,'revision':1,'action':'approve'},403)
  q(self.v,'POST',approval,{**req13,'revision':1,'action':'approve'},403)
  per['nominas_aprobacion']='write'
  q(a,'PUT',pa+'/users/'+str(review_user),{'role':'consulta','permissions':per})
  self.assertIn('approve',q(self.v,'GET',approval)['actions'])
  q(a,'PUT',inputs,{'revision':2,'items':[{'concept_id':cid,'amount_cents':160000}]},409)
  q(a,'POST',path+'/'+str(i)+'/cancel',{'revision':0},409)
  q(a,'POST',period+'/reopen',{'revision':1,'reason':'Prueba'},409)
  q(self.v,'POST',approval,{**req13,'revision':1,'action':'approve'})
  self.assertEqual(q(a,'GET',approval)['state'],'approved')
  if close:
   q(self.v,'POST',approval,{**req13,'revision':2,'action':'close'})
   self.assertEqual(q(a,'GET',approval)['state'],'closed')
   self.assertEqual(q(a,'GET',approval)['actions'],[])
   q(self.v,'POST',approval,{**req13,'revision':3,'action':'return'},409)
   q(a,'POST',period+'/reopen',{'revision':1,'reason':'Prueba'},409)
   q(a,'POST',path+'/'+str(i)+'/cancel',{'revision':0},409)
   with base.erp.db() as c:
    self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],journal_count)
    with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_approval_events')
   from datetime import date
   from io import BytesIO
   from openpyxl import load_workbook
   report=pa+'/payroll-reports'
   params='?start=2025-01&end=2025-12'
   rd=q(a,'GET',report+params)
   self.assertEqual(rd['totals']['payroll_count'],1)
   self.assertEqual(rd['totals']['gross_cents'],150025)
   self.assertEqual(rd['totals']['net_cents'],131273)
   self.assertEqual(rd['totals']['employer_cost_cents'],165026)
   self.assertEqual(rd['centers'][0]['center'],'Central')
   self.assertEqual(rd['departments'][0]['department'],'Administración')
   self.assertEqual(rd['retention_by_simulated_year'],[{'tax_year':2025,'payroll_count':1,'withholding_cents':7501}])
   self.assertEqual(rd['items'][0]['approval_revision'],3)
   q(b,'GET',report+params,status=403)
   q(a,'GET',report+'?start=2025-01&end=2026-01',status=422)
   self.assertEqual(q(a,'GET',report+'?start=2025-04&end=2025-04')['totals']['payroll_count'],0)
   rx=a.get(report+'/export'+params+'&format=xlsx')
   self.assertEqual(rx.status_code,200)
   ws=load_workbook(BytesIO(rx.content),data_only=True)['Totales']
   self.assertEqual(ws['B2'].value,1500.25)
   self.assertEqual(ws['J2'].value,1312.73)
   rp=a.get(report+'/export'+params+'&format=pdf')
   self.assertEqual(rp.status_code,200)
   self.assertTrue(rp.content.startswith(b'%PDF-'))
   exchange=pa+'/payroll-exchange'
   xp=exchange+'/preview'+params+'&kind=retentions_period'
   preview=q(a,'GET',xp)
   self.assertEqual(preview['snapshot']['count'],1)
   self.assertFalse(preview['snapshot']['official_submission_enabled'])
   self.assertEqual(preview['snapshot']['groups'][0]['withholding_cents'],7501)
   q(b,'GET',xp,status=403)
   q(self.v,'GET',xp,status=403)
   for kind in ('retentions_annual','contributions','contracts','worker_summary'):
    sample=q(a,'GET',exchange+'/preview'+params+'&kind='+kind)['snapshot']
    self.assertEqual(sample['count'],1)
    self.assertFalse(sample['official_submission_enabled'])
   ex={'code':'IRPF-ENSAYO','kind':'retentions_period','start':'2025-01','end':'2025-12','digest':preview['digest'],'confirm_lab':True}
   q(a,'POST',exchange,{**ex,'digest':'0'*64},409)
   q(a,'POST',exchange,{**ex,'confirm_lab':False},422)
   eid=q(a,'POST',exchange,ex)['id']
   q(a,'POST',exchange,ex,409)
   exported=q(a,'GET',exchange+'/'+str(eid)+'/export')
   self.assertEqual(exported['digest'],preview['digest'])
   self.assertEqual(exported['snapshot'],preview['snapshot'])
   q(b,'GET',exchange+'/'+str(eid),status=403)
   with base.erp.db() as c:
    with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_exchange_packages')
   rem=pa+'/payroll-remittances'
   account=q(a,'POST',pa+'/accounting/accounts',{'code':'57200001','name':'Banco ficticio'})['id']
   bban='00000000000000000001';iban='ES'+str(98-int(bban+'142800')%97).zfill(2)+bban
   bank=q(a,'POST',pa+'/treasury/accounts',{'code':'NOM','kind':'banco','name':'Banco ensayo','account_id':account,'iban':iban,'bic':'TESTESMM','bank_name':'Ficticio'})['id']
   options=q(a,'GET',rem+'/options?month=2025-03')
   self.assertEqual(options['items'][0]['amount_cents'],131273)
   req14={'code':'NOM-1','month':'2025-03','treasury_id':bank,'bank_revision':0,'execution_date':date.today().isoformat(),'items':[{'draft_id':i,'approval_revision':3}],'confirm_lab':True}
   q(a,'POST',rem,{**req14,'confirm_lab':False},422)
   q(a,'POST',rem,{**req14,'items':[{'draft_id':i,'approval_revision':2}]},409)
   q(b,'POST',rem,req14,403)
   with ThreadPoolExecutor(max_workers=2) as pool:
    rr14=list(pool.map(lambda n:a.post(rem,json={**req14,'code':'NOM-'+str(n)}),range(2)))
   self.assertEqual(sorted(r.status_code for r in rr14),[200,409])
   rid=next(r.json()['id'] for r in rr14 if r.status_code==200)
   url=rem+'/'+str(rid)
   self.assertEqual(q(a,'GET',url)['snapshot']['total_cents'],131273)
   q(b,'GET',url,status=403)
   q(a,'GET',url+'/export',status=409)
   per['tesoreria']='write'
   q(a,'PUT',pa+'/users/'+str(review_user),{'role':'consulta','permissions':per})
   decision={'revision':0,'action':'authorize','reason':'Ensayo'}
   q(a,'POST',url+'/decision',decision,403)
   q(self.v,'POST',url+'/decision',decision)
   exported=q(a,'GET',url+'/export')
   self.assertFalse(exported['snapshot']['bank_execution_enabled'])
   self.assertNotIn(iban,str(exported))
   q(a,'POST',rem,{**req14,'code':'DUP'},409)
   q(a,'PUT',pa+'/treasury/accounts/'+str(bank),{'name':'Banco revisado','center_id':None,'bank_name':'Ficticio','bic':'TESTESMM','active':True,'revision':0})
   q(a,'GET',url+'/export',status=409)
   q(self.v,'POST',url+'/decision',{'revision':1,'action':'cancel','reason':'Ensayo'})
   q(a,'GET',url+'/export',status=409)
   q(a,'POST',rem,{**req14,'code':'REINTENTO','bank_revision':1})
   with base.erp.db() as c:
    self.assertEqual(c.execute('SELECT COUNT(*) FROM journal_entries').fetchone()[0],journal_count)
    with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_remittances')
   diag=pa+'/payroll-readiness'
   check=q(a,'GET',diag)
   self.assertTrue(check['sample_ok'],check)
   self.assertFalse(check['production_ready'])
   self.assertEqual(check['sampled'],{'closed':1,'remittances':2,'exchange_packages':1})
   q(b,'GET',diag,status=403)
   q(self.v,'GET',diag,status=403)
   self.assertEqual(q(b,'GET',pb+'/payroll-readiness')['counts']['drafts'],0)
   from deploy import snapshot
   from integrity_report import inspect
   from pathlib import Path
   backup=Path(self.tmp.name)/'payroll-backup.sqlite3'
   snapshot(base.erp.DB,backup)
   report=inspect(backup)
   self.assertTrue(report['ok'],report)
   import subprocess,sys
   cli=subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/'integrity_report.py'),str(backup)],capture_output=True,text=True)
   self.assertEqual(cli.returncode,0,cli.stdout+cli.stderr)
   original=base.erp.DB
   try:
    base.erp.DB=backup
    base.erp.init();base.erp.init()
    self.assertEqual(q(a,'GET',diag),check)
    self.assertEqual(q(a,'GET',exchange+'/'+str(eid))['digest'],preview['digest'])
    self.assertEqual(q(a,'GET',pa+'/payroll-reports'+params)['totals']['net_cents'],131273)
   finally:
    base.erp.DB=original
   # Closed simulations, including a remittance, must not become actual costs.
   year=q(a,'POST',pa+'/accounting/years',{'label':'Ejercicio control salarial','start_date':'2025-01-01','end_date':'2025-12-31'})['id']
   period_id=q(a,'GET',pa+'/accounting/years/'+str(year))['periods'][2]['id']
   budget=pa+'/management/budgets'
   plan=[dict(period_id=period_id,account_id=accounts['640']['id'],center_id=z,planned_cents=150025),dict(period_id=period_id,account_id=accounts['642']['id'],center_id=z,planned_cents=15001)]
   created=q(a,'POST',budget,dict(year_id=year,code='NOM-COSTE',name='Presupuesto salarial sintético',items=plan,reason='Prueba de integración'))
   bp=budget+'/'+str(created['id'])
   def comparison():return q(a,'GET',bp+'/comparison?revision=1')['totals']
   self.assertEqual(comparison()['planned_expense_cents'],165026)
   self.assertEqual(comparison()['actual_expense_cents'],0)
   analytics=pa+'/management/analytics'
   dim=q(a,'POST',analytics+'/dimensions',dict(code='NOM-COSTE',name='Centro de coste salarial'))['id']
   value=q(a,'POST',analytics+'/dimensions/'+str(dim)+'/values',dict(code='ADM',name='Administración'))['id']
   params='?year_id='+str(year)+'&dimension_id='+str(dim)
   self.assertEqual(q(a,'GET',analytics+'/report'+params)['totals']['expense_cents'],0)
   # Independent synthetic accounting control: a draft is excluded; a posted
   # entry contributes exactly once. It is not a posting of the payroll proposal.
   journal=pa+'/accounting/journal'
   j=q(a,'POST',journal,dict(request_key='payroll-chain-control-draft',date='2025-03-05',center_id=z,description='Control contable independiente de ensayo',lines=[dict(account_id=accounts['640']['id'],debit=10000,credit=0),dict(account_id=account,debit=0,credit=10000)]))['id']
   self.assertEqual(comparison()['actual_expense_cents'],0)
   q(a,'POST',journal+'/'+str(j)+'/post',dict(request_key='payroll-chain-control-post',revision=0))
   self.assertEqual(comparison()['actual_expense_cents'],10000)
   items=q(a,'GET',analytics+'/lines'+params)['items']
   self.assertEqual(len(items),1)
   q(a,'PUT',analytics+'/lines/'+str(items[0]['id']),dict(dimension_id=dim,revision=0,items=[dict(value_id=value,cents=10000)],reason='Imputación control independiente'))
   analytic=q(a,'GET',analytics+'/report'+params)
   self.assertTrue(analytic['reconciled'])
   self.assertEqual(analytic['totals']['expense_cents'],10000)
   self.assertEqual(next(x for x in analytic['groups'] if x['value_id']==value)['expense_cents'],10000)
   self.assertEqual(q(a,'GET',pa+'/payroll-reports?start=2025-01&end=2025-12')['totals']['employer_cost_cents'],165026)
   q(b,'GET',bp+'/comparison?revision=1',status=403)
   q(b,'GET',analytics+'/report'+params,status=403)
   integrity=inspect(base.erp.DB)
   self.assertTrue(integrity['ok'],integrity)
   return
  q(self.v,'POST',approval,{**req13,'revision':2,'action':'return'})
  self.assertEqual(q(a,'GET',approval)['state'],'returned')
  incomplete=q(a,'GET',pa+'/payroll-reports?start=2025-03&end=2025-03')
  self.assertEqual(incomplete['totals']['payroll_count'],0)
  self.assertEqual(incomplete['excluded_open_drafts'],1)

  adj=path+'/'+str(i)+'/adjustment-estimates'
  extra={'kind':'extra','mode':'separate','start':'2025-01-01','end':'2025-03-31','eligible_days':45,'full_cents':150000,'reference':'Paga ficticia'}
  arrears={'kind':'arrears','origin_month':'2025-02','eligible_days':14,'old_cents':150000,'new_cents':160001,'reference':'Diferencia ficticia'}
  ad={'revision':0,'items':[extra,arrears]}
  q(a,'POST',adj,{**ad,'items':[extra,{**extra,'mode':'prorated'}]},422)
  q(a,'POST',adj,{**ad,'items':[{**extra,'eligible_days':91}]},422)
  q(a,'POST',adj,{**ad,'items':[{**arrears,'origin_month':'2025-03'}]},422)
  q(a,'POST',adj,{**ad,'items':[{**arrears,'old_cents':True}]},422)
  q(b,'POST',adj,ad,403)
  with ThreadPoolExecutor(max_workers=2) as pool:
   ar=list(pool.map(lambda _:a.post(adj,json=ad),range(2)))
  self.assertEqual(sorted(r.status_code for r in ar),[200,409])
  saved_adj=q(a,'GET',adj)['estimate']
  self.assertEqual(saved_adj['extra_cents'],75000)
  self.assertEqual(saved_adj['arrears_cents'],5001)
  self.assertFalse(saved_adj['included_in_payroll'])
  inc=path+'/'+str(i)+'/incident-estimates'
  episode={'kind':'temporary_incapacity','start':'2025-02-27','end':'2025-03-05','daily_base_cents':5001,
    'bands':[{'first':1,'last':3,'benefit_bp':0,'supplement_bp':0},{'first':4,'last':7,'benefit_bp':6000,'supplement_bp':2000}]}
  idata={'revision':0,'items':[episode]}
  q(a,'POST',inc,{**idata,'items':[{**episode,'bands':[episode['bands'][1]]}]},422)
  q(a,'POST',inc,{**idata,'items':[episode,episode]},422)
  q(a,'POST',inc,{**idata,'items':[{**episode,'daily_base_cents':True}]},422)
  q(a,'POST',inc,{**idata,'items':[{**episode,'diagnosis':'not accepted'}]},422)
  q(a,'POST',inc,{**idata,'items':[{**episode,'bands':[episode['bands'][0],{**episode['bands'][1],'supplement_bp':5000}]}]},422)
  q(b,'POST',inc,idata,403)
  with ThreadPoolExecutor(max_workers=2) as pool:
   ir=list(pool.map(lambda _:a.post(inc,json=idata),range(2)))
  self.assertEqual(sorted(r.status_code for r in ir),[200,409])
  saved_inc=q(a,'GET',inc)['estimate']
  self.assertEqual(saved_inc['items'][0]['month_days'],5)
  self.assertEqual(saved_inc['items'][0]['bands'][0]['month_days'],1)
  self.assertEqual(saved_inc['benefit_cents'],12002)
  self.assertEqual(saved_inc['supplement_cents'],4001)
  self.assertFalse(saved_inc['included_in_payroll'])
  self.assertEqual(q(a,'GET',calc)['calculation'],saved_calc)
  q(a,'POST',inc,{'revision':1,'items':[]})
  self.assertEqual(q(a,'GET',inc+'?revision=1')['estimate'],saved_inc)
  q(b,'GET',pb+'/payroll/'+str(i)+'/incident-estimates',status=404)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_incident_estimates')

  self.assertEqual(q(a,'GET',calc)['calculation'],saved_calc)
  self.assertFalse(q(a,'GET',calc)['outdated'])
  q(a,'POST',adj,{'revision':1,'items':[{**arrears,'old_cents':160001,'new_cents':150000}]})
  self.assertEqual(q(a,'GET',adj)['estimate']['arrears_cents'],-5001)
  self.assertEqual(q(a,'GET',adj+'?revision=1')['estimate'],saved_adj)
  q(b,'GET',pb+'/payroll/'+str(i)+'/adjustment-estimates',status=404)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_adjustment_estimates')

  q(a,'POST',wh,{**wd,'revision':1,'payment_date':'2026-01-01','rate_bp':0})
  self.assertTrue(q(a,'GET',calc)['outdated'])
  self.assertTrue(q(a,'GET',ap11)['outdated'])
  self.assertEqual(q(a,'GET',ap11+'?revision=1')['proposal'],proposal)
  q(a,'POST',calc,{**cd,'revision':1,'withholding_revision':2})
  self.assertEqual(q(a,'GET',calc+'?revision=1')['calculation'],saved_calc)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_calculations')
  self.assertEqual(q(a,'GET',wh)['simulation']['tax_year'],2026)
  self.assertEqual(q(a,'GET',wh)['simulation']['withheld_cents'],0)
  self.assertEqual(q(a,'GET',wh+'?revision=1')['simulation'],saved_wh)
  q(b,'GET',pb+'/payroll/'+str(i)+'/withholding',status=404)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_withholding_simulations')
  q(a,'PUT',inputs,{'revision':2,'items':[{'concept_id':cid,'amount_cents':160000}]})
  self.assertTrue(q(a,'GET',wh)['outdated'])
  self.assertTrue(q(a,'GET',calc)['outdated'])
  q(a,'POST',calc,{**cd,'revision':2,'input_revision':3,'withholding_revision':2},409)
  q(a,'POST',wh,{**wd,'revision':2},409)
  self.assertTrue(q(a,'GET',sim)['outdated'])
  self.assertEqual(q(a,'GET',sim+'?revision=1')['simulation'],saved)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_contribution_simulations')

  st=path+'/'+str(i)+'/settlement-estimates'
  amounts={'salary_cents':50000,'extra_cents':30000,'other_cents':2500,'vacation_days_x100':125,'vacation_daily_cents':5001,'deductions_cents':10000,'indemnity_cents':200000}
  sd9={'revision':0,'termination_ordinal':1,'inputs':amounts,'confirm_no_double_count':True}
  self.assertFalse(q(a,'GET',st)['editable'])
  q(a,'POST',st,sd9,409)
  q(a,'POST',ep+'/contracts/'+str(k)+'/lifecycle',{'ordinal':0,'kind':'termination','effective':'2025-03-31','reason':'Extinción ficticia'})
  self.assertTrue(q(a,'GET',st)['editable'])
  q(a,'POST',st,{**sd9,'termination_ordinal':0},409)
  q(a,'POST',st,{**sd9,'confirm_no_double_count':False},422)
  q(a,'POST',st,{**sd9,'inputs':{**amounts,'vacation_days_x100':36601}},422)
  q(a,'POST',st,{**sd9,'inputs':{**amounts,'salary_cents':True}},422)
  q(b,'POST',st,sd9,403)
  with ThreadPoolExecutor(max_workers=2) as pool:
   sr9=list(pool.map(lambda _:a.post(st,json=sd9),range(2)))
  self.assertEqual(sorted(r.status_code for r in sr9),[200,409])
  saved_st=q(a,'GET',st)['estimate']
  self.assertEqual(saved_st['vacation_cents'],6251)
  self.assertEqual(saved_st['settlement_gross_cents'],88751)
  self.assertEqual(saved_st['settlement_balance_cents'],78751)
  self.assertEqual(saved_st['combined_estimate_cents'],278751)
  self.assertFalse(saved_st['included_in_payroll'])
  q(a,'POST',st,{**sd9,'revision':1,'inputs':{**amounts,'deductions_cents':100000}})
  self.assertTrue(q(a,'GET',st)['estimate']['negative_settlement'])
  self.assertEqual(q(a,'GET',st+'?revision=1')['estimate'],saved_st)
  from payroll_pdf import collect,render
  from billing_pdf import DEFAULT
  import re
  with base.erp.db() as c:
   historical=collect(c,int(pa.rsplit('/',1)[1]),i,'salary',1)
   settlement=collect(c,int(pa.rsplit('/',1)[1]),i,'settlement',1)
   self.assertEqual(historical['groups'][1][2][-1],['Líquido simulado','1.312,73 EUR'])
   self.assertEqual(settlement['groups'][1][2][-1],['Estimación conjunta','2.787,51 EUR'])
  long_doc={**historical,'groups':[('Prueba de paginación',['Concepto','Importe'],[['Concepto ficticio '+str(n),'10,00 EUR'] for n in range(100)])]}
  self.assertGreater(len(re.findall(rb'/Type\s*/Page\b',render(long_doc,DEFAULT))),1)
  pdfpath=path+'/'+str(i)+'/documents'
  for kind in ('salary','settlement'):
   url=pdfpath+'/'+kind+'?revision=1'
   res=a.get(url)
   self.assertEqual(res.status_code,200)
   self.assertTrue(res.content.startswith(b'%PDF-'))
   self.assertIn(b'%%EOF',res.content[-100:])
   self.assertIn('application/pdf',res.headers['content-type'])
   self.assertEqual(res.headers['cache-control'],'no-store')
   self.assertIn('R1.pdf',res.headers['content-disposition'])
   q(b,'GET',url,status=403)
   q(b,'GET',url.replace(pa,pb,1),status=404)
   q(a,'GET',pdfpath+'/'+kind+'?revision=999',status=404)
  q(a,'GET',pdfpath+'/unknown?revision=1',status=422)
  q(a,'GET',pdfpath+'/salary?revision=0',status=422)

  q(b,'GET',pb+'/payroll/'+str(i)+'/settlement-estimates',status=404)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_settlement_estimates')
  q(b,'GET',inputs,status=403)
  q(a,'POST',period+'/reopen',{'revision':1,'reason':'Prueba'})
  q(a,'POST',adj,{'revision':2,'items':[]},409)
  self.assertTrue(q(a,'GET',adj)['outdated'])
  q(a,'POST',inc,{'revision':2,'items':[]},409)
  self.assertTrue(q(a,'GET',inc)['outdated'])
  q(a,'POST',st,{**sd9,'revision':2},409)
  self.assertTrue(q(a,'GET',st)['outdated'])
  q(a,'PUT',inputs,{'revision':3,'items':[]},409)
  q(a,'POST',sim,{**sd,'revision':1,'input_revision':3},409)
  q(a,'POST',wh,{**wd,'revision':2,'input_revision':3},409)
  self.assertFalse(q(a,'GET',inputs)['editable'])
  self.assertTrue(q(a,'GET',path+'/'+str(i))['stale'])
  self.assertEqual(q(a,'GET',path+'/'+str(i))['digest'],detail['digest'])
  uid=q(a,'POST',pa+'/users',{'email':'payroll-reader@example.org','password':base.PW,'role':'consulta'})['id']
  q(self.v,'POST','/api/login',{'email':'payroll-reader@example.org','password':base.PW})
  q(self.v,'GET',path+'?month=2025-03',status=403)
  per={x:'none' for x in base.erp.MODULES};per['nominas']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'consulta','permissions':per})
  q(self.v,'GET',path+'/'+str(i));q(self.v,'POST',path+'/'+str(i)+'/cancel',{'revision':0},403)
  q(self.v,'GET',wh);q(self.v,'POST',wh,wd,403)
  q(self.v,'GET',ap11,status=403)
  self.assertEqual(self.v.get(pdfpath+'/salary?revision=1').status_code,200)
  q(a,'POST',path+'/'+str(i)+'/cancel',{'revision':0})
  self.assertEqual(a.get(pdfpath+'/settlement?revision=1').status_code,200)
  q(a,'POST',period+'/close',{'revision':2,'zone':'UTC','reason':'Prueba'})
  j=q(a,'POST',path,{**d,'period_revision':3})['id']
  self.assertNotEqual(i,j)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM payroll_drafts')
