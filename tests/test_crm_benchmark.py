"""Structural performance regression; elapsed time is reported but never a CI threshold."""
import unittest
from crm_benchmark import run

class CRMPerformance(unittest.TestCase):
 def test_synthetic_benchmark(self):
  r=run(size=250,repeats=1,users=3,requests_per_user=2)
  self.assertTrue(r['equivalent'])
  self.assertEqual(r['opportunities'],250)
  self.assertLess(r['batch_assignments']['sql_statements'][0]*5,r['individual_assignments']['sql_statements'][0])
  self.assertLessEqual(r['batch_assignments']['sql_statements'][0],50)
  load=r['concurrent_dashboard']
  self.assertEqual((load['sessions'],load['requests'],load['failed']),(3,6,0))
  self.assertGreater(load['peak_traced_python_bytes'],0)
  self.assertGreaterEqual(load['p95_ms'],load['median_ms'])
  print('CRM benchmark:',r)
