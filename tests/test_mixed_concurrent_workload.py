"""PERF-01: bounded concurrent HTTP workload using independent synthetic sessions."""
import math
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import perf_counter
from fastapi.testclient import TestClient
from pathlib import Path
import test_v03 as base
from integrity_report import inspect

class MixedConcurrentWorkload(base.V03):
 def test_multiple_terminals_and_company_numbering(self):
  q=self.req
  contexts=[]
  for admin,path,tag in [(self.a,self.pa,'a'),(self.b,self.pb,'b')]:
   year=q(admin,'POST',path+'/accounting/years',dict(label='2026',start_date='2026-01-01',end_date='2026-12-31'))['id']
   bank=q(admin,'POST',path+'/accounting/accounts',dict(code='572',name='Banco ficticio'))['id']
   capital=q(admin,'POST',path+'/accounting/accounts',dict(code='100',name='Capital ficticio'))['id']
   for n in range(4):
    email=f'perf-{tag}-{n}@example.org'
    uid=q(admin,'POST',path+'/users',dict(email=email,password=base.PW,role='consulta'))['id']
    rights={k:'none' for k in base.erp.MODULES};rights['contabilidad']='write'
    q(admin,'PUT',path+'/users/'+str(uid),dict(role='consulta',permissions=rights))
    client=TestClient(base.erp.app,headers=base.H)
    self.addCleanup(client.close)
    q(client,'POST','/api/login',dict(email=email,password=base.PW))
    contexts.append((client,path,year,bank,capital,n))
  barrier=Barrier(len(contexts))
  def run(ctx):
   client,path,year,bank,capital,n=ctx
   journal=path+'/accounting/journal'
   latencies=[]
   def call(method,url,payload=None):
    start=perf_counter()
    result=q(client,method,url,payload)
    latencies.append((perf_counter()-start)*1000)
    return result
   def save(key,amount):
    payload=dict(request_key='perf-journal-create-'+key,date='2026-01-10',description='Ensayo concurrencia',
       lines=[dict(account_id=bank,debit=amount,credit=0),dict(account_id=capital,debit=0,credit=amount)])
    i=call('POST',journal,payload)['id']
    result=call('POST',journal+'/'+str(i)+'/post',dict(request_key='perf-journal-post-'+key,revision=0))
    return i,result['number']
   barrier.wait(timeout=20)
   # Four clients per company replay the same logical operation.
   shared=save('shared',10000)
   own=[]
   for j in range(3):
    own.append(save(f'{n}-{j}',1000))
    current=call('GET',journal+'?year_id='+str(year))
    self.assertTrue(all(x['number'] is None or x['number']>0 for x in current['entries']))
   return path,shared,own,latencies
  start=perf_counter()
  with ThreadPoolExecutor(max_workers=len(contexts)) as pool:
   results=list(pool.map(run,contexts))
  elapsed=perf_counter()-start
  for admin,path in [(self.a,self.pa),(self.b,self.pb)]:
   subset=[x for x in results if x[0]==path]
   self.assertEqual(len({x[1] for x in subset}),1)
   ids={x[1][0] for x in subset}|{i for x in subset for i,_ in x[2]}
   self.assertEqual(len(ids),13)
   year=next(x[2] for x in contexts if x[1]==path)
   entries=q(admin,'GET',path+'/accounting/journal?year_id='+str(year))['entries']
   self.assertEqual({x['id'] for x in entries},ids)
   self.assertEqual(sorted(x['number'] for x in entries),list(range(1,14)))
   self.assertEqual(sum(x['debit_total'] for x in entries),22000)
  samples=sorted(t for x in results for t in x[3])
  self.assertEqual(len(samples),88)
  print('PERF-01 synthetic HTTP workload:',{'terminals':8,'requests':len(samples),
        'seconds':round(elapsed,3),'p50_ms':round(samples[math.ceil(len(samples)*.50)-1],2),
        'p95_ms':round(samples[math.ceil(len(samples)*.95)-1],2),'max_ms':round(samples[-1],2)})
  self.assertTrue(inspect(base.erp.DB)['ok'])

 def test_busy_error_returns_503_and_transaction_can_recover(self):
  # Real external writer holds the SQLite lock; no production data is used.
  path=self.pa+'/products'
  payload=dict(sku='BUSY',name='Prueba bloqueo',price='10',tax='7')
  lock=sqlite3.connect(base.erp.DB)
  try:
   lock.execute('BEGIN IMMEDIATE')
   response=self.a.post(path,json=payload)
   self.assertEqual(response.status_code,503,response.text)
   self.assertEqual(response.headers['retry-after'],'1')
   self.assertNotIn(str(Path(self.tmp.name)),response.text)
  finally:
   lock.rollback()
   lock.close()
  self.assertEqual(self.req(self.a,'GET',path),[])
  self.req(self.a,'POST',path,payload)
  self.assertEqual(len(self.req(self.a,'GET',path)),1)
  self.assertTrue(inspect(base.erp.DB)['ok'])
