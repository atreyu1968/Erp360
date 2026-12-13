import io,sqlite3
from openpyxl import load_workbook
from integrity_report import inspect
import test_v03 as base
import test_accounting_documents as documents
import test_accounting_year_end as year_end

class AccountingCycle(base.V03):
 def test_complete_cycle(self):
  q=self.req;a=self.a;pa=self.pa
  y,chart,customer,supplier,product,today=documents.ExternalDocuments.fixtures(self)
  year=int(today[:4]);jan=f'{year}-01-01';end=f'{year}-12-31'
  nxt=q(a,'POST',pa+'/accounting/years',{'label':'Siguiente','start_date':f'{year+1}-01-01','end_date':f'{year+1}-12-31'})['id']
  ep=pa+'/accounting/journal'
  def entry(n,dr,cr,amount):
   i=q(a,'POST',ep,{'request_key':'cycle-create-key-%04d'%n,'date':jan,'description':'Ciclo de prueba','lines':[{'account_id':chart[dr],'debit':amount,'credit':0},{'account_id':chart[cr],'debit':0,'credit':amount}]})['id']
   q(a,'POST',ep+'/'+str(i)+'/post',{'request_key':'cycle-post-key-%04d'%n,'revision':0})
   return q(a,'GET',ep+'/'+str(i))['lines'][0]['id']
  entry(1,'572','100',200000)
  acquisition=entry(2,'217','572',120000)
  prepaid=entry(3,'625','572',12000)
  for sale,contact in [(True,customer),(False,supplier)]:
   d=documents.ExternalDocuments.payload(self,chart,contact,product,jan,sale)
   i,h=documents.ExternalDocuments.register(self,d,'cycle-document-'+str(sale))
   q(a,'POST',pa+'/accounting/external-documents/'+str(i)+'/post',{'confirm':True,'data_hash':h,'request_key':'cycle-document-post-'+str(sale)})
   q(a,'POST',pa+'/accounting/tax-books/documents/'+str(i),{'request_key':'cycle-tax-review-'+str(sale),'revision':0,'confirm':True,'document_hash':h,'contact_name':'Tercero','operation_date':jan,'fiscal_date':jan,'received_date':None if sale else jan,'reason':'','lines':[{'treatment':'sujeta','rate_bp':700,'reason':''}]})
  asset=q(a,'POST',pa+'/accounting/assets',{'request_key':'cycle-asset-create','confirm':True,'acquisition_line_id':acquisition,'code':'EQ-CICLO','name':'Equipo','in_service':jan,'residual':0,'life_months':1,'accumulated_account_id':chart['281'],'expense_account_id':chart['681'],'loss_account_id':chart['671']})['id']
  adjustment=q(a,'POST',pa+'/accounting/adjustments',{'request_key':'cycle-adjustment-create','confirm':True,'kind':'gasto_anticipado','code':'SEG-CICLO','description':'Seguro','evidence':'Póliza de prueba','source_line_id':prepaid,'initial_date':jan,'start':jan,'end':f'{year}-02-28','offset_account_id':chart['480']})['id']
  for name,id in [('assets',asset),('adjustments',adjustment)]:
   path=pa+'/accounting/'+name+'/'+str(id)
   for n in range(1,5):
    m=q(a,'GET',path)['next']
    if not m:break
    d={'date':m['date'],'kind':m.get('kind','amortizacion')}
    v=q(a,'POST',path+'/preview',d)
    q(a,'POST',path+'/post',{**d,'confirm':True,'preview_hash':v['preview_hash'],'request_key':'cycle-'+name+'-event-'+str(n)})
   self.assertIsNone(q(a,'GET',path)['next'])
  x=q(a,'GET',pa+'/accounting/audit');self.assertTrue(x['structural_ok'],x['checks']);self.assertFalse(any(x['pending'].values()))
  d=q(a,'GET',pa+'/accounting/statements?year_id='+str(y));self.assertEqual(d['profit_loss']['result'],-132000);self.assertEqual(d['balance']['difference'],0)
  # Fiscal and management reports must survive the statutory-style closing
  # entries without treating technical regularization as operational turnover.
  tax_path=pa+'/accounting/tax-books?start='+jan+'&end='+end
  tax_before=q(a,'GET',tax_path)
  self.assertEqual(tax_before['pending'],[])
  self.assertEqual(tax_before['issues'],[])
  self.assertEqual(tax_before['reconciliation'],{'input':700,'output':700,'expected_input':700,'expected_output':700})
  self.assertFalse(tax_before['official_ready'])
  budget_path=pa+'/management/budgets'
  period=q(a,'GET',pa+'/accounting/years/'+str(y))['periods'][0]['id']
  planned=[dict(period_id=period,account_id=chart[code],center_id=None,planned_cents=amount) for code,amount in [('700',10000),('600',10000),('625',10000),('681',120000)]]
  created=q(a,'POST',budget_path,dict(year_id=y,code='CIERRE-CICLO',name='Presupuesto anual de ensayo',items=planned,reason='Control transversal'))
  uid=q(a,'POST',pa+'/users',dict(email='cycle-budget-review@example.org',password=base.PW,role='consulta'))['id']
  permissions={k:'none' for k in base.erp.MODULES}
  permissions.update(contabilidad='read',gestion='read',gestion_aprobacion='write')
  q(a,'PUT',pa+'/users/'+str(uid),dict(role='consulta',permissions=permissions))
  q(self.v,'POST','/api/login',dict(email='cycle-budget-review@example.org',password=base.PW))
  bp=budget_path+'/'+str(created['id'])
  q(self.v,'POST',bp+'/approve',dict(revision=1,digest=created['digest'],reason='Revisión independiente'))
  comparison=bp+'/comparison'
  budget_before=q(a,'GET',comparison)
  self.assertEqual(budget_before['revision'],2)
  self.assertEqual(budget_before['totals']['actual_margin_cents'],-132000)
  self.assertEqual(budget_before['totals']['planned_margin_cents'],-130000)
  self.assertEqual(budget_before['totals']['margin_variance_cents'],-2000)
  analytics=pa+'/management/analytics'
  dim=q(a,'POST',analytics+'/dimensions',dict(code='CIERRE',name='Centro de coste de ensayo'))['id']
  params='?year_id='+str(y)+'&dimension_id='+str(dim)
  analytic_before=q(a,'GET',analytics+'/report'+params)
  self.assertTrue(analytic_before['reconciled'])
  self.assertEqual(analytic_before['totals']['margin_cents'],-132000)
  year_end.YearEnd.lock(self,y)
  path=pa+'/accounting/year-end/'+str(y);v=q(a,'POST',path+'/preview',{'next_year_id':nxt})
  q(a,'POST',path+'/close',{'next_year_id':nxt,'confirm':True,'reviewed_adjustments':True,'reason':'Ciclo completo','request_key':'cycle-close-year-0001','preview_hash':v['preview_hash']})
  old=q(a,'GET',pa+'/accounting/statements?year_id='+str(y));self.assertEqual(old['profit_loss']['result'],-132000)
  new=q(a,'GET',pa+'/accounting/statements?year_id='+str(nxt));self.assertEqual(new['balance']['equity'],68000);self.assertEqual(new['balance']['difference'],0)
  self.assertTrue(old['archived_preclose'])
  self.assertEqual(new['profit_loss']['result'],0)
  self.assertEqual(q(a,'GET',tax_path),tax_before)
  budget_after=q(a,'GET',comparison)
  self.assertEqual(budget_after['totals'],budget_before['totals'])
  self.assertEqual(budget_after['rows'],budget_before['rows'])
  analytic_after=q(a,'GET',analytics+'/report'+params)
  for key in ('totals','groups','line_count','reconciled'):
   self.assertEqual(analytic_after[key],analytic_before[key],key)
  self.assertEqual(q(a,'GET',analytics+'/report?year_id='+str(nxt)+'&dimension_id='+str(dim))['totals']['margin_cents'],0)
  q(self.b,'GET',comparison,status=403)
  q(self.b,'GET',tax_path,status=403)
  q(self.b,'GET',analytics+'/report'+params,status=403)
  x=q(a,'GET',pa+'/accounting/audit');self.assertTrue(x['structural_ok'],x['checks']);self.assertFalse(x['production_ready'])
  self.assertTrue(inspect(base.erp.DB)['ok'])
  r=a.get(pa+'/accounting/reports?kind=cierre&format=xlsx&year_id='+str(y));self.assertEqual(r.status_code,200);self.assertIn('Apertura',load_workbook(io.BytesIO(r.content)).sheetnames)
  import hashlib,json,zipfile
  exported=a.get(pa+'/accounting/reports?kind=cierre&format=zip&year_id='+str(y))
  self.assertEqual(exported.status_code,200)
  with zipfile.ZipFile(io.BytesIO(exported.content)) as archive:
   manifest=json.loads(archive.read('manifest.json'))
   self.assertEqual(set(manifest['files']),{'datos.json','informes.xlsx','informe.pdf'})
   for name,meta in manifest['files'].items():self.assertEqual(hashlib.sha256(archive.read(name)).hexdigest(),meta['sha256'])
  q(self.b,'GET',pa+'/accounting/audit',status=403)
 def test_database_guards_and_audit(self):
  q=self.req;a=self.a;pa=self.pa
  y=q(a,'POST',pa+'/accounting/years',{'label':'2026','start_date':'2026-01-01','end_date':'2026-12-31'})['id']
  chart={code:q(a,'POST',pa+'/accounting/accounts',{'code':code,'name':code})['id'] for code in ('572','100')}
  ep=pa+'/accounting/journal'
  i=q(a,'POST',ep,{'request_key':'beta-db-guard-0001','date':'2026-01-01','description':'Prueba','lines':[{'account_id':chart['572'],'debit':100,'credit':0},{'account_id':chart['100'],'debit':0,'credit':100}]})['id']
  with base.erp.db() as c:
   c.execute('BEGIN IMMEDIATE')
   for n,code,debit,credit in [(1,'572',100,0),(2,'100',0,100)]:
    c.execute('INSERT INTO journal_lines(entry_id,ordinal,account_id,account_code,account_name,concept,debit,credit) VALUES(?,?,?,?,?,?,?,?)',(i,n,chart[code],code,code,'',debit,credit))
   with self.assertRaises(sqlite3.IntegrityError):
    c.execute("UPDATE journal_entries SET status='contabilizado',posted_hash=?,posted_at=CURRENT_TIMESTAMP,posted_by=created_by WHERE id=?",('A'*64,i))
   c.rollback()
  q(a,'POST',ep+'/'+str(i)+'/post',{'request_key':'beta-db-post-0001','revision':0})
  self.assertTrue(q(a,'GET',pa+'/accounting/audit')['structural_ok'])
  # Simulate offline damage in a disposable database, not in user data.
  with base.erp.db() as c:
   c.execute('DROP TRIGGER journal_entry_posted')
   c.execute('DROP TRIGGER journal_entry_validate')
   c.execute("UPDATE journal_entries SET draft='{}' WHERE id=?",(i,))
  d=q(a,'GET',pa+'/accounting/audit');self.assertFalse(d['structural_ok'])
  self.assertEqual(next(x for x in d['checks'] if x['key']=='asientos_contenido')['sample_ids'],[i])
  self.assertTrue(q(self.b,'GET',self.pb+'/accounting/audit')['structural_ok'])
