from datetime import datetime,timezone,timedelta
from unittest.mock import patch
import sqlite3
import test_v03 as base
import verifactu_queue as queue

class QueueTests(base.V03):
 def test_queue(self):
  q=self.req;a,b=self.a,self.b;pa,pb=self.pa,self.pb
  path=pa+'/billing/verifactu-queue'
  t=datetime(2026,1,1,tzinfo=timezone.utc)
  with patch.object(queue,'now',return_value=t):
   i=q(a,'POST',path,{'request_key':'unique-lab-request-0001'})['id']
   self.assertTrue(q(a,'POST',path,{'request_key':'unique-lab-request-0001'})['replayed'])
   q(a,'POST',path,{'request_key':'bad'},422)
   job=path+'/'+str(i);old=q(a,'GET',job)['payload_hash']
   q(b,'GET',pb+'/billing/verifactu-queue/'+str(i),status=404)
   q(b,'GET',path,status=403)
   d=q(a,'POST',job+'/simulate',{'attempts':0,'scenario':'sin_respuesta'})
   self.assertEqual(d['state'],'espera');self.assertFalse(d['transmission'])
   q(a,'POST',job+'/simulate',{'attempts':1,'scenario':'mixto'},409)
  with patch.object(queue,'now',return_value=t+timedelta(seconds=60)):
   q(a,'POST',job+'/simulate',{'attempts':0,'scenario':'mixto'},409)
   d=q(a,'POST',job+'/simulate',{'attempts':1,'scenario':'mixto'})
   self.assertEqual(d['state'],'parcial')
   self.assertEqual([x['EstadoRegistro'] for x in d['response']['records']],['Correcto','AceptadoConErrores','Incorrecto'])
   q(a,'POST',job+'/simulate',{'attempts':2,'scenario':'correcto'},409)
   x=q(a,'GET',job);self.assertEqual(x['payload_hash'],old);self.assertEqual(len(x['history']),2)
  with base.erp.db() as c:
   with self.assertRaises(sqlite3.IntegrityError):c.execute('UPDATE vf_lab_queue SET payload_hash=? WHERE id=?',('X',i))
   with self.assertRaises(sqlite3.IntegrityError):c.execute('DELETE FROM vf_lab_attempts WHERE job_id=?',(i,))
 def test_retry_limit(self):
  q=self.req;a=self.a;path=self.pa+'/billing/verifactu-queue'
  t=datetime(2026,1,1,tzinfo=timezone.utc)
  with patch.object(queue,'now',return_value=t):
   i=q(a,'POST',path,{'request_key':'unique-lab-request-0002'})['id']
  for n in range(5):
   with patch.object(queue,'now',return_value=t+timedelta(seconds=n*60)):
    d=q(a,'POST',path+'/'+str(i)+'/simulate',{'attempts':n,'scenario':'sin_respuesta'})
    self.assertEqual(d['state'],'revision_manual' if n==4 else 'espera')
