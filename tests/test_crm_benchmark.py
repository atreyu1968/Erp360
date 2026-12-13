"""Structural performance regression; elapsed time is reported but never a CI threshold."""
import unittest
from crm_benchmark import run

class CRMPerformance(unittest.TestCase):
 def test_synthetic_benchmark(self):
  r=run(size=250,repeats=1)
  self.assertTrue(r['equivalent'])
  self.assertEqual(r['opportunities'],250)
  self.assertLess(r['batch_assignments']['sql_statements'][0]*5,r['individual_assignments']['sql_statements'][0])
  self.assertLessEqual(r['batch_assignments']['sql_statements'][0],50)
  print('CRM benchmark:',r)
