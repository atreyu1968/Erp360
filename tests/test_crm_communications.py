"""Communication evidence never implies delivery authorization; block and tenant tests."""
import sqlite3
import test_v03 as base

class Communications(base.V03):
 def test_channel_evidence(self):
  q=self.req;a,b,v=self.a,self.b,self.v;pa,pb=self.pa,self.pb
  c=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente comunicaciones',email='contact@example.org',phone='123'))['id']
  c2=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Duplicado',email='CONTACT@example.org',phone='456'))['id']
  p=q(a,'POST',pa+'/crm/prospects',dict(name='Prospecto bloqueado',email='blocked@example.org',phone='',source='',notes='',do_not_contact=True))['id']
  other=q(b,'POST',pb+'/contacts',dict(kind='cliente',name='Otra empresa',email='contact@example.org'))['id']
  root=pa+'/crm/communications';url=root+'/cliente/'+str(c);url2=root+'/cliente/'+str(c2)
  d=dict(revision=0,state='documented',evidence='Referencia prueba 001',reason='Registro')
  self.assertEqual(q(a,'GET',url)['channels']['email']['effective_state'],'unverified')
  q(a,'PUT',url+'/email',{**d,'evidence':''},status=409)
  q(a,'PUT',root+'/prospecto/'+str(p)+'/email',d,status=409)
  q(a,'PUT',url+'/email',d)
  self.assertEqual(q(a,'GET',url)['channels']['email']['effective_state'],'documented')
  self.assertEqual(q(a,'GET',url)['channels']['phone']['effective_state'],'unverified')
  q(a,'PUT',url+'/email',d,status=409)
  q(a,'PUT',url2+'/email',dict(revision=0,state='blocked',evidence='',reason='Oposición'))
  self.assertEqual(q(a,'GET',url)['channels']['email']['effective_state'],'blocked')
  self.assertEqual(q(b,'GET',pb+'/crm/communications/cliente/'+str(other))['channels']['email']['effective_state'],'unverified')
  q(b,'GET',url,status=403)
  q(a,'GET',root+'/cliente/'+str(other),status=404)
  q(a,'PUT',url2+'/email',dict(revision=1,state='unverified',evidence='',reason='Levantar'),status=422)
  q(a,'PUT',url2+'/email',dict(revision=1,state='unverified',evidence='Solicitud acreditada',reason='Levantar'))
  self.assertEqual(q(a,'GET',url)['channels']['email']['effective_state'],'documented')
  with base.erp.db() as db:
   db.execute("UPDATE contacts SET email='new@example.org' WHERE id=?",(c,))
  self.assertEqual(q(a,'GET',url)['channels']['email']['effective_state'],'unverified')
  self.assertEqual(len(q(a,'GET',url)['history']),1)
  x=dict(audience='clientes',q='',city='',province='',country='',source='',prospect_state='all',contact_method='any',exclude_blocked=True)
  items=q(a,'POST',pa+'/crm/segments/preview',x)['items']
  self.assertEqual(next(i for i in items if i['id']==c)['communication_channels']['email'],'unverified')
  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_communication_events WHERE recipient_id=?',(c,))
  uid=q(a,'POST',pa+'/users',{'email':'comm@example.org','password':base.PW,'role':'ventas'})['id']
  per={k:'none' for k in base.erp.MODULES};per['crm']='write';per['clientes']='read'
  q(a,'PUT',pa+'/users/'+str(uid),{'role':'ventas','permissions':per})
  q(v,'POST','/api/login',{'email':'comm@example.org','password':base.PW})
  q(v,'GET',url)
  q(v,'PUT',url+'/phone',d,status=403)
  q(a,'PUT',pa+'/crm/scope-policy',dict(mode='assigned',revision=0,reason='Seguridad'))
  q(v,'GET',url,status=403)
