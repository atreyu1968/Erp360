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
  year_end.YearEnd.lock(self,y)
  path=pa+'/accounting/year-end/'+str(y);v=q(a,'POST',path+'/preview',{'next_year_id':nxt})
  q(a,'POST',path+'/close',{'next_year_id':nxt,'confirm':True,'reviewed_adjustments':True,'reason':'Ciclo completo','request_key':'cycle-close-year-0001','preview_hash':v['preview_hash']})
  old=q(a,'GET',pa+'/accounting/statements?year_id='+str(y));self.assertEqual(old['profit_loss']['result'],-132000)
  new=q(a,'GET',pa+'/accounting/statements?year_id='+str(nxt));self.assertEqual(new['balance']['equity'],68000);self.assertEqual(new['balance']['difference'],0)
  x=q(a,'GET',pa+'/accounting/audit');self.assertTrue(x['structural_ok'],x['checks']);self.assertFalse(x['production_ready'])
  self.assertTrue(inspect(base.erp.DB)['ok'])
  r=a.get(pa+'/accounting/reports?kind=cierre&format=xlsx&year_id='+str(y));self.assertEqual(r.status_code,200);self.assertIn('Apertura',load_workbook(io.BytesIO(r.content)).sheetnames)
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
