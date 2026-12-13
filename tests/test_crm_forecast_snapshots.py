"""Forecast arithmetic and fixed-cohort snapshot integration."""
import unittest
from datetime import date,timedelta
import sqlite3
import test_v03 as base
from crm_forecast import blank,add_open,finish,month_index,month_name

class ForecastMath(unittest.TestCase):
 def test_scenario_clamping_and_target_gap(self):
  b=blank()
  add_open(b,dict(amount_cents=10000,probability_bp=1000),2000,1500)
  add_open(b,dict(amount_cents=20000,probability_bp=9500),2000,1500)
  b.update(won_cents=3000,target_cents=25000,goal_count=1)
  r=finish(b)
  self.assertEqual((r['pessimistic_projection_cents'],r['base_projection_cents'],r['optimistic_projection_cents']),(18000,23000,25500))
  self.assertEqual(r['base_gap_cents'],-2000)
  self.assertEqual(month_name(month_index('2026-12')+1),'2027-01')

class ForecastSnapshots(base.V03):
 def test_individual_forecast_and_snapshot(self):
  q=self.req;a=self.a;pa=self.pa;today=date.today().isoformat();month=today[:7]
  owner=q(a,'GET',pa+'/users')[0]['id']
  tid=q(a,'POST',pa+'/crm/teams',dict(code='FORE',name='Equipo',center_id=None,leader_id=owner,members=[owner],active=True,reason='Alta'))['id']
  c=q(a,'POST',pa+'/contacts',dict(kind='cliente',name='Cliente previsión'))['id']
  goal=dict(month=month,team_id=tid,owner_key=0,revision=0,target_count=2,target_cents=30000,reason='Objetivo de equipo')
  q(a,'PUT',pa+'/crm/teams/goals',goal)
  q(a,'PUT',pa+'/crm/teams/goals',{**goal,'owner_key':owner,'target_cents':12000})
  ep=pa+'/crm/opportunities'
  d=dict(title='Previsión original',amount_cents=10000,probability_bp=5000,expected_close=today,stage='deteccion',reason='Alta',prospect_id=None,contact_id=c)
  o=q(a,'POST',ep,d)['id']
  q(a,'PUT',ep+'/'+str(o)+'/assignment',dict(team_id=tid,owner_id=owner,revision=0,reason='Asignación'))
  overdue=q(a,'POST',ep,{**d,'title':'Vencida','expected_close':(date.today()-timedelta(days=1)).isoformat()})['id']
  q(a,'PUT',ep+'/'+str(overdue)+'/assignment',dict(team_id=tid,owner_id=owner,revision=0,reason='Asignación'))
  url=pa+'/crm/forecast'
  params=dict(start=month,months=1,down_bp=2000,up_bp=2000,team_id=tid,owner_id=owner)
  from urllib.parse import urlencode
  r=q(a,'GET',url+'?'+urlencode(params))
  self.assertEqual(r['totals']['base_projection_cents'],5000)
  self.assertEqual(r['totals']['target_cents'],12000)
  self.assertEqual(r['overdue']['open_cents'],10000)
  self.assertEqual(q(a,'GET',url+'?'+urlencode({k:v for k,v in params.items() if k!='owner_id'}))['totals']['target_cents'],30000)
  q(a,'GET',url+'?owner_id='+str(owner),status=422)
  root=url+'/snapshots'
  payload={**params,'label':'Escenario congelado','reason':'Cierre previsto','request_key':'forecast-snapshot-case-1'}
  result=q(a,'POST',root,payload);sid=result['id']
  self.assertEqual(q(a,'POST',root,payload),dict(id=sid,repeated=True))
  q(a,'POST',root,{**payload,'label':'Otro'},status=409)
  self.assertEqual(q(a,'GET',root)['count'],1)
  new=q(a,'POST',ep,{**d,'title':'Posterior'})['id']
  edit={k:v for k,v in d.items() if k not in ('prospect_id','contact_id')}
  for oid in (o,new):
   q(a,'PUT',ep+'/'+str(oid),{**edit,'revision':1,'stage':'ganada','probability_bp':10000,'reason':'Cierre'})
  r=q(a,'GET',root+'/'+str(sid))
  self.assertEqual(r['forecast']['totals']['base_projection_cents'],5000)
  self.assertEqual(r['comparison']['actual_cents'],10000)
  self.assertEqual(r['comparison']['cohort_count'],1)
  self.assertEqual(r['comparison']['counts']['won'],1)
  self.assertIsNone(r['comparison']['monthly'][0]['deviation_cents'])
  q(self.b,'GET',root+'/'+str(sid),status=403)
  from io import BytesIO
  from openpyxl import load_workbook
  for path in (url+'/export?'+urlencode(params)+'&format=',root+'/'+str(sid)+'/export?format='):
   pdf=a.get(path+'pdf')
   self.assertEqual(pdf.status_code,200,pdf.text[:200] if pdf.status_code!=200 else '')
   self.assertTrue(pdf.content.startswith(b'%PDF'))
   excel=a.get(path+'xlsx')
   self.assertEqual(excel.status_code,200)
   wb=load_workbook(BytesIO(excel.content))
   self.assertIn('Mensual',wb.sheetnames)
   self.assertIn('Identificación',wb.sheetnames)
   if 'snapshots' in path:
    self.assertEqual(wb['Mensual']['F2'].value,50)
    self.assertEqual(wb['Comparación histórica']['C2'].value,100)
   self.assertEqual(self.b.get(path+'xlsx').status_code,403)
  q(a,'GET',url+'/export?format=csv',status=422)

  with base.erp.db() as db:
   with self.assertRaises(sqlite3.IntegrityError):
    db.execute('DELETE FROM crm_forecast_snapshots WHERE id=?',(sid,))

  from integrity_report import inspect
  from crm_forecast_snapshots import canonical,digest
  import json
  clean=inspect(base.erp.DB)
  self.assertTrue(clean['ok'],clean)
  # Simulate offline tampering on disposable DB, bypassing normal immutable triggers.
  with base.erp.db() as db:
   db.execute('DROP TRIGGER crm_forecast_snapshot_no_update')
   saved=db.execute('SELECT report_json,report_hash FROM crm_forecast_snapshots WHERE id=?',(sid,)).fetchone()
   db.execute("UPDATE crm_forecast_snapshots SET report_hash=? WHERE id=?",('0'*64,sid))
  result=inspect(base.erp.DB)
  self.assertFalse(result['ok'])
  self.assertEqual(result['checks']['crm_forecast_snapshot_integrity'][0]['snapshot_id'],sid)
  with base.erp.db() as db:
   altered=json.loads(saved['report_json'])
   altered['cohort']=[99999999]
   raw=canonical(altered)
   db.execute('UPDATE crm_forecast_snapshots SET report_json=?,report_hash=? WHERE id=?',(raw,digest(raw),sid))
  result=inspect(base.erp.DB)
  self.assertFalse(result['ok'])
  self.assertEqual(result['checks']['crm_forecast_snapshot_integrity'][0]['snapshot_id'],sid)
