import json,sqlite3
from datetime import date
import test_v03 as base
from billing_audit import validate_snapshot

class BillingAudit(base.V03):
 def test_full_integrity_and_tampering(self):
  q=self.req;a,b=self.a,self.b;pa=self.pa;year=date.today().year
  sid=q(a,'POST',pa+'/billing/series',{'code':'F','label':'General','year':year,'kind':'ordinaria'})['id']
  wrong=q(a,'POST',pa+'/billing/series',{'code':'OLD','label':'Otro ejercicio','year':year-1,'kind':'ordinaria'})['id']
  cid=q(a,'POST',pa+'/contacts',{'kind':'cliente','name':'Cliente'})['id']
  pid=q(a,'POST',pa+'/products',{'sku':'P','name':'Producto','price':'100','tax':'7'})['id']
  src=q(a,'POST',pa+'/documents',{'kind':'factura_borrador','contact_id':cid,'lines':[{'product_id':pid,'quantity':'1'}]})['id']
  q(a,'POST',pa+'/billing/preparations',{'source_id':src,'series_id':wrong},422)
  i=q(a,'POST',pa+'/billing/preparations',{'source_id':src,'series_id':sid})['id']
  path=pa+'/billing/preparations/'+str(i)
  q(a,'PUT',path,{'revision':0,'reason':'Revisión','withholding_rate':'15','lines':[{'description':'Servicio','quantity':'2','price':'100','tax':'7','discount':'10','withholding':True}]})
  snap=q(a,'GET',path);due=snap['totals']['payable']
  q(a,'PUT',path+'/payment-plan',{'revision':1,'reason':'Plan','installments':[{'date':date.today().isoformat(),'amount':str(due/100),'method':'transferencia'}]})
  q(a,'POST',path+'/accounting',{'request_key':'audit-proposal-0001','revision':2,'accounts':['705']})
  rect=q(a,'POST',pa+'/billing/series',{'code':'R','label':'Rectificativa','year':year,'kind':'rectificativa'})['id']
  rev=q(a,'POST',path+'/reverse',{'revision':2,'series_id':rect,'reason':'Reversión'})['id']
  q(a,'POST',pa+'/billing/preparations/'+str(rev)+'/accounting',{'request_key':'audit-reversal-0001','revision':0,'accounts':[]})
  j=q(a,'POST',pa+'/billing/issuance-lab',{'request_key':'audit-b2b-issue-0001','region':'IGIC','base_cents':10000})['id']
  b2b=pa+'/billing/issuance-lab/'+str(j)+'/b2b'
  state=q(a,'GET',b2b)
  q(a,'POST',b2b,{'request_key':'audit-b2b-payment-0001','revision':0,'kind':'pago_parcial','effective_date':state['issued'],'amount_cents':100})
  d=q(a,'GET',pa+'/billing/readiness');self.assertTrue(d['internal_checks_ok'],d['checks']);self.assertFalse(d['production_ready'])
  self.assertIn('ubl',[x['id'] for x in d['blockers']])
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM invoice_draft_revisions WHERE preparation_id=?',(i,))
   # Simulate offline database corruption in disposable fixture only.
   c.execute('DROP TRIGGER b2b_lab_no_update')
   c.execute('UPDATE b2b_lab_events SET amount_cents=200 WHERE issue_id=?',(j,))
   c.execute('DROP TRIGGER accounting_proposal_no_update')
   c.execute("UPDATE accounting_proposals SET proposal_hash='INVALID' WHERE preparation_id=?",(i,))
   raw=json.loads(c.execute('SELECT snapshot FROM invoice_preparations WHERE id=?',(i,)).fetchone()[0]);raw['lines'][0]['price']+=100
   raw['payment_plan']['installments'][0]['amount']+=1
   c.execute('UPDATE invoice_preparations SET snapshot=? WHERE id=?',(json.dumps(raw),i))
  d=q(a,'GET',pa+'/billing/readiness');self.assertFalse(d['internal_checks_ok'])
  for k in ('calculo_borradores','propuestas_contables','eventos_b2b'):self.assertGreater(d['checks'][k],0,k)
  self.assertTrue(q(b,'GET',self.pb+'/billing/readiness')['internal_checks_ok'])
 def test_rounding_and_plan(self):
  s={'status':'borrador_no_fiscal','number':None,'issuer':{'region':'IGIC'},'document_date':date.today().isoformat(),
     'lines':[{'quantity':1500,'price':101,'tax':700,'base':152,'tax_amount':11}],
     'totals':{'base':152,'tax':11,'total':163}}
  from fiscal import group
  s['taxes']=group(s['lines']);validate_snapshot(s)
  s['payment_plan']={'status':'previsto','installments':[{'date':s['document_date'],'amount':162,'method':'transferencia'}]}
  with self.assertRaises(ValueError):validate_snapshot(s)
