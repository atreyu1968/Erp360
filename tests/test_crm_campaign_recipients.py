"""Recipient snapshots, deduplication, exclusion and current communication evidence."""
import sqlite3
import test_v03 as base

class Recipients(base.V03):
 def test_prepare_recipient_snapshot(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  admin=q(a,'GET',pa+'/users')[0]['id']
  clients=[]
  for name,email in [('Primero','same@example.org'),('Duplicado','SAME@example.org'),('No verificado','unknown@example.org'),('Bloqueado','blocked@example.org')]:
   clients.append(q(a,'POST',pa+'/contacts',dict(kind='cliente',name=name,email=email))['id'])
  for i,state in zip(clients,('documented','documented','unverified','blocked')):
   if state=='unverified':continue
   q(a,'PUT',pa+'/crm/communications/cliente/'+str(i)+'/email',dict(revision=0,state=state,evidence='Referencia',reason='Prueba'))
  criteria=dict(audience='clientes',q='',city='',province='',country='',source='',prospect_state='all',contact_method='email',exclude_blocked=True)
  seg=q(a,'POST',pa+'/crm/segments',dict(code='SEG-R',name='Segmento',criteria=criteria,active=True,reason='Alta'))['id']
  camp=q(a,'POST',pa+'/crm/campaigns',dict(code='MKT-R',name='Campaña',objective='Prueba',channel='email',start_date='2026-12-01',end_date='2027-01-31',budget_cents=0,center_id=None,owner_id=admin,state='borrador',reason='Alta'))['id']
  url=pa+'/crm/campaigns/'+str(camp)+'/recipients'
  d=dict(segment_id=seg,segment_revision=1,campaign_revision=1,channel='email')
  q(a,'POST',url+'/preview',{**d,'segment_revision':2},status=409)
  q(a,'POST',url+'/preview',{**d,'channel':'phone'},status=409)
  p=q(a,'POST',url+'/preview',d)
  self.assertEqual(p['counts'],dict(eligible=1,duplicate=1,blocked=1,unverified=1,missing=0,inactive=0))
  self.assertEqual(q(a,'POST',url+'/import',{**d,'reason':'Preparar'})['added'],1)
  self.assertEqual(q(a,'POST',url+'/import',{**d,'reason':'Repetir'})['added'],0)
  row=q(a,'GET',url)['items'][0];self.assertEqual(row['effective_state'],'reviewable')
  self.assertEqual(row['recipient_id'],clients[0])
  q(a,'PUT',pa+'/crm/communications/cliente/'+str(clients[1])+'/email',dict(revision=1,state='blocked',evidence='',reason='Oposición'))
  self.assertEqual(q(a,'GET',url)['items'][0]['effective_state'],'blocked')
  q(a,'POST',url+'/'+str(row['id'])+'/exclude',dict(reason='Excluir'))
  self.assertEqual(q(a,'GET',url)['counts']['excluded'],1)
  q(a,'POST',url+'/'+str(row['id'])+'/exclude',dict(reason='Repetir'),status=409)
  q(b,'GET',url,status=403)
  q(b,'GET',pb+'/crm/campaigns/'+str(camp)+'/recipients',status=404)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_campaign_recipients WHERE id=?',(row['id'],))
