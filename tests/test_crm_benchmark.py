"""Structural performance regression; elapsed time is reported but never a CI threshold."""
import unittest
from crm_benchmark import run

class CRMPerformance(unittest.TestCase):
 def test_synthetic_benchmark(self):
  r=run(size=250,repeats=1,users=3,requests_per_user=2,companies=2,writes=True,mixed=True)
  self.assertTrue(r['equivalent'])
  self.assertEqual(r['opportunities'],250)
  self.assertLess(r['batch_assignments']['sql_statements'][0]*5,r['individual_assignments']['sql_statements'][0])
  self.assertLessEqual(r['batch_assignments']['sql_statements'][0],50)
  load=r['concurrent_dashboard']
  self.assertEqual((load['sessions'],load['requests'],load['failed']),(3,6,0))
  self.assertEqual((load['companies'],load['total_opportunities'],load['cross_tenant_denials']),(2,500,3))
  self.assertEqual(load['expected_weighted_cents'],[1250000,1500000])
  self.assertGreater(load['peak_traced_python_bytes'],0)
  self.assertGreaterEqual(load['p95_ms'],load['median_ms'])
  writes=r['concurrent_writes']
  self.assertEqual((writes['requests'],writes['successful'],writes['failed']),(6,6,0))
  self.assertEqual(writes['statuses'],{'200':6})
  self.assertTrue(writes['verified_histories'])
  self.assertTrue(writes['verified_tenant_totals'])
  self.assertEqual((writes['mixed_reads']['requests'],writes['mixed_reads']['failed']),(12,0))
  self.assertTrue(writes['mixed_reads']['verified_snapshots'])
  print('CRM benchmark:',r)
