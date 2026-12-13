"""Exclusive campaign attribution and commercial estimates; not recognized income."""
from datetime import datetime
from zoneinfo import ZoneInfo
import sqlite3
import test_v03 as base

class Attribution(base.V03):
 def test_campaign_attribution(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  today=datetime.now(ZoneInfo('Atlantic/Canary')).date().isoformat()
  admin=q(a,'GET',pa+'/users')[0]['id']
  cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente atribución',email='attribute@example.org'))['id']
  other=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente distinto'))['id']
  q(a,'PUT',pa+'/crm/communications/cliente/'+str(cid)+'/email',dict(revision=0,state='documented',evidence='Referencia',reason='Alta'))
  criteria=dict(audience='clientes',q='',city='',province='',country='',source='',prospect_state='all',contact_method='email',exclude_blocked=True)
  seg=q(a,'POST',pa+'/crm/segments',dict(code='SEG-T',name='Segmento',criteria=criteria,active=True,reason='Alta'))['id']
  roots=[];recipients=[]
  for code in ('MKT-T1','MKT-T2'):
   d=dict(code=code,name=code,objective='Prueba',channel='email',start_date='2020-01-01',end_date='2099-12-31',budget_cents=50000,center_id=None,owner_id=admin,state='borrador',reason='Alta')
   i=q(a,'POST',pa+'/crm/campaigns',d)['id'];root=pa+'/crm/campaigns/'+str(i)
   q(a,'POST',root+'/recipients/import',dict(segment_id=seg,segment_revision=1,campaign_revision=1,channel='email',reason='Preparar'))
   j=q(a,'GET',root+'/recipients')['items'][0]['id']
   x={k:v for k,v in d.items() if k!='code'}
   q(a,'PUT',root,{**x,'revision':1,'state':'planificada'})
   q(a,'PUT',root,{**x,'revision':2,'state':'activa'})
   roots.append(root);recipients.append(j)
  op=pa+'/crm/opportunities'
  data=dict(title='Oportunidad atribuible',amount_cents=100000,probability_bp=5000,expected_close='2099-12-31',stage='deteccion',reason='Alta',prospect_id=None,contact_id=cid)
  o=q(a,'POST',op,data)['id'];foreign=q(a,'POST',op,{**data,'contact_id':other})['id']
  r1,r2=roots;j1,j2=recipients
  d=dict(revision=0,campaign_revision=3,opportunity_id=o,recipient_row_id=j1,reason='Interacción documentada')
  q(a,'POST',r1+'/attribution',d,status=409)
  for root,j in zip(roots,recipients):
   q(a,'POST',root+'/actions',dict(recipient_row_id=j,campaign_revision=3,request_key='attr_action_0000001',date=today,direction='saliente',outcome='contactado',note='Contacto realizado',reviewed=True))
  self.assertEqual(q(a,'GET',r1+'/attribution/options?recipient_row_id='+str(j1))['count'],1)
  q(a,'POST',r1+'/attribution',{**d,'opportunity_id':foreign},status=404)
  q(a,'POST',r1+'/attribution',d)
  q(a,'POST',r2+'/attribution',{**d,'revision':1,'recipient_row_id':j2},status=409)
  self.assertEqual(q(a,'GET',r2+'/attribution/options?recipient_row_id='+str(j2))['count'],0)
  q(a,'POST',r1+'/costs',dict(campaign_revision=3,request_key='attr_cost_00000001',date=today,category='publicidad',description='Publicidad',reference='',amount_cents=20000))
  m=q(a,'GET',r1+'/attribution')['metrics']
  self.assertEqual((m['opportunities'],m['conversion_bp'],m['open_weighted_cents'],m['cost_per_contact_cents'],m['cost_per_opportunity_cents']),(1,10000,50000,20000,20000))
  x={k:v for k,v in data.items() if k not in ('prospect_id','contact_id')}
  q(a,'PUT',op+'/'+str(o),{**x,'revision':1,'stage':'propuesta','reason':'Propuesta'})
  q(a,'PUT',op+'/'+str(o),{**x,'revision':2,'stage':'negociacion','reason':'Negociación'})
  q(a,'PUT',op+'/'+str(o),{**x,'revision':3,'stage':'ganada','probability_bp':10000,'reason':'Cierre'})
  m=q(a,'GET',r1+'/attribution')['metrics']
  self.assertEqual((m['won_estimate_cents'],m['win_bp'],m['won_estimate_to_cost_bp'],m['roi_bp']),(100000,10000,50000,None))
  q(a,'POST',r1+'/attribution/'+str(o)+'/revoke',dict(revision=1,campaign_revision=3,reason='Rectificación'))
  self.assertEqual(q(a,'GET',r1+'/attribution')['metrics']['opportunities'],0)
  q(a,'POST',r2+'/attribution',{**d,'revision':2,'recipient_row_id':j2})
  self.assertEqual(q(a,'GET',r2+'/attribution')['metrics']['won_estimate_cents'],100000)
  self.assertEqual(q(a,'GET',r1+'/attribution/history')['count'],2)
  q(b,'GET',r1+'/attribution',status=403)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_campaign_attribution WHERE opportunity_id=?',(o,))
