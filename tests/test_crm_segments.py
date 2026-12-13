"""Candidate segment filters, lifecycle, tenant scope and explicit communication status."""
import test_v03 as base
import sqlite3

class Segments(base.V03):
 def test_segments(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  x=dict(audience='ambos',q='',city='',province='',country='',source='',prospect_state='all',contact_method='any',exclude_blocked=True)
  c=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente Tenerife',email='cliente@example.org',phone='123',city='Guía de Isora',province='Santa Cruz de Tenerife',country='España'))['id']
  q(a,'POST',pa+'/contacts',dict(kind='proveedor',name='Proveedor Tenerife',email='prov@example.org'))
  q(b,'POST',pb+'/contacts',dict(kind='cliente',name='Cliente ajeno',email='foreign@example.org'))
  def prospect(name,blocked,source):
   return q(a,'POST',pa+'/crm/prospects',dict(name=name,email=name.replace(' ','')+'@example.org',phone='',source=source,notes='',do_not_contact=blocked))['id']
  prospect('Prospecto abierto',False,'Feria')
  prospect('Prospecto bloqueado',True,'Feria')
  root=pa+'/crm/segments'
  d=q(a,'POST',root+'/preview',x)
  self.assertEqual(d['counts'],{'cliente':1,'prospecto':1})
  self.assertTrue(all(i['communication_status']=='unverified' for i in d['items']))
  d=q(a,'POST',root+'/preview',{**x,'exclude_blocked':False})
  self.assertEqual(d['count'],3)
  self.assertEqual([i['communication_status'] for i in d['items'] if i['blocked']],['blocked'])
  self.assertEqual(q(a,'POST',root+'/preview',{**x,'audience':'clientes','city':'Isora','contact_method':'both'})['count'],1)
  self.assertEqual(q(a,'POST',root+'/preview',{**x,'audience':'prospectos','source':'Feria','contact_method':'phone'})['count'],0)
  q(a,'POST',root+'/preview',{**x,'city':'Isora'},status=422)
  q(a,'POST',root+'/preview',{**x,'source':'Feria'},status=422)
  self.assertEqual(q(b,'POST',pb+'/crm/segments/preview',x)['count'],1)
  q(b,'POST',root+'/preview',x,status=403)
  d=dict(code='SEG-1',name='Candidatos',criteria=x,active=True,reason='Alta')
  i=q(a,'POST',root,d)['id'];url=root+'/'+str(i)
  q(a,'POST',root,{**d,'code':'seg-1'},status=409)
  self.assertEqual(q(a,'GET',url+'/preview')['count'],2)
  edit={k:v for k,v in d.items() if k!='code'}
  q(a,'PUT',url,{**edit,'criteria':{**x,'audience':'clientes'},'revision':1})
  self.assertEqual(q(a,'GET',url+'/preview')['count'],1)
  q(a,'PUT',url,{**edit,'revision':1,'active':False},status=409)
  q(a,'PUT',url,{**edit,'revision':2,'active':False})
  self.assertFalse(q(a,'GET',url+'/preview')['active'])
  self.assertEqual(len(q(a,'GET',url)['history']),3)
  q(b,'GET',pb+'/crm/segments/'+str(i),status=404)
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_segment_events WHERE segment_id=?',(i,))
