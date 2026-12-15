import copy
import json
from pathlib import Path
import unittest
from check_pilot_evidence import evaluate,TEMPLATE
class EvidenceTests(unittest.TestCase):
    def setUp(self):self.data=json.loads(TEMPLATE.read_text(encoding='utf-8'))
    def test_blank(self):
        r=evaluate(self.data)
        self.assertEqual(r['passed'],0)
        self.assertEqual(len(r['pending']),r['required'])
        self.assertFalse(r['rc_authorized'])
    def test_no_claim_without_evidence(self):
        self.data['checks'][0]['status']='pass'
        with self.assertRaises(ValueError):evaluate(self.data)
    def test_wrong_identity(self):
        self.data['schema']=113
        with self.assertRaises(ValueError):evaluate(self.data)
    def test_wrong_hash_and_scope(self):
        for field,value in [('offline_sha256','0'*64),('portable_sha256','0'*64),('lock_sha256','0'*64),('distribution_scope',['online','offline','portable'])]:
            d=copy.deepcopy(self.data);d[field]=value
            with self.assertRaises(ValueError):evaluate(d)
    def test_missing_duplicate(self):
        for rows in (self.data['checks'][:-1],self.data['checks']+[self.data['checks'][0]]):
            d=copy.deepcopy(self.data);d['checks']=rows
            with self.assertRaises(ValueError):evaluate(d)
    def test_all_fields_do_not_authorize(self):
        for row in self.data['checks']:
            row.update(status='pass',date='2026-12-14',environment='Equipo ficticio',reviewer_role='Evaluador de prueba',evidence_ref='TEST-'+row['id'])
        r=evaluate(self.data)
        self.assertTrue(r['evidence_fields_complete'])
        self.assertFalse(r['commercial_ready'])
        self.assertFalse(r['rc_authorized'])
    def test_failure_needs_notes(self):
        self.data['checks'][0].update(status='fail',date='2026-12-14',environment='Equipo ficticio',reviewer_role='Prueba',evidence_ref='TEST-01')
        with self.assertRaises(ValueError):evaluate(self.data)
if __name__=='__main__':unittest.main()
