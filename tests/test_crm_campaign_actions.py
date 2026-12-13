"""Campaign execution ledger, idempotency, inbound opposition and tenant isolation."""
from datetime import datetime
from zoneinfo import ZoneInfo
import sqlite3
import test_v03 as base

class Actions(base.V03):
 def test_campaign_actions(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  today=datetime.now(ZoneInfo('Atlantic/Canary')).date().isoformat()
  admin=q(a,'GET',pa+'/users')[0]['id']
  cid=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente acciones',email='actions@example.org'))['id']
  q(a,'PUT',pa+'/crm/communications/cliente/'+str(cid)+'/email',dict(revision=0,state='documented',evidence='Referencia',reason='Alta'))
  criteria=dict(audience='clientes',q='',city='',province='',country='',source='',prospect_state='all',contact_method='email',exclude_blocked=True)
  seg=q(a,'POST',pa+'/crm/segments',dict(code='SEG-A',name='Segmento acciones',criteria=criteria,active=True,reason='Alta'))['id']
  d=dict(code='MKT-A',name='Campaña acciones',objective='Prueba',channel='email',start_date='2020-01-01',end_date='2099-12-31',budget_cents=0,center_id=None,owner_id=admin,state='borrador',reason='Alta')
  i=q(a,'POST',pa+'/crm/campaigns',d)['id'];root=pa+'/crm/campaigns/'+str(i)
  q(a,'POST',root+'/recipients/import',dict(segment_id=seg,segment_revision=1,campaign_revision=1,channel='email',reason='Preparar'))
  j=q(a,'GET',root+'/recipients')['items'][0]['id']
  x={k:v for k,v in d.items() if k!='code'}
  q(a,'PUT',root,{**x,'revision':1,'state':'planificada'})
  q(a,'PUT',root,{**x,'revision':2,'state':'activa'})
  url=root+'/actions'
  act=dict(recipient_row_id=j,campaign_revision=3,request_key='action_key_00000001',date=today,direction='saliente',outcome='contactado',note='Registro manual',reviewed=True)
  q(a,'POST',url,{**act,'reviewed':False},status=422)
  q(a,'POST',url,{**act,'date':'2099-01-01'},status=422)
  q(a,'POST',url,{**act,'campaign_revision':2},status=409)
  result=q(a,'POST',url,act);self.assertFalse(result['repeated'])
  self.assertEqual(q(a,'POST',url,act),{'id':result['id'],'repeated':True})
  q(a,'POST',url,{**act,'note':'Distinta'},status=409)
  inbound={**act,'request_key':'action_key_00000002','direction':'entrante','outcome':'oposicion','note':'Solicita no recibir comunicaciones','reviewed':False}
  q(a,'POST',url,inbound)
  self.assertEqual(q(a,'GET',root+'/recipients')['counts']['excluded'],1)
  self.assertEqual(q(a,'GET',pa+'/crm/communications/cliente/'+str(cid))['channels']['email']['effective_state'],'blocked')
  q(a,'POST',url,{**act,'request_key':'action_key_00000003'},status=409)
  d=q(a,'GET',url)
  self.assertEqual(d['totals'],dict(actions=2,contacted_rows=1,responding_rows=1))
  self.assertEqual(d['counts']['oposicion'],1)
  self.assertEqual(q(a,'GET',url+'?direction=entrante')['count'],1)
  q(b,'GET',url,status=403)
  q(b,'GET',pb+'/crm/campaigns/'+str(i)+'/actions',status=404)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_campaign_actions WHERE id=?',(result['id'],))
