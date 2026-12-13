"""Pure rule tests for the CRM marketing integrity auditor."""
import unittest
from crm_marketing_integrity import valid_transition,valid_reversal,valid_evidence
from crm_campaigns import FIELDS

class MarketingIntegrityRules(unittest.TestCase):
 def test_campaign_transition(self):
  base={k:'example' for k in FIELDS};base.update(state='borrador',name='Campaña')
  self.assertTrue(valid_transition(None,base))
  self.assertFalse(valid_transition(None,{**base,'state':'activa'}))
  self.assertTrue(valid_transition(base,{**base,'state':'planificada'}))
  self.assertFalse(valid_transition(base,{**base,'state':'finalizada'}))
  active={**base,'state':'activa'}
  self.assertTrue(valid_transition(active,{**active,'state':'finalizada'}))
  self.assertFalse(valid_transition(active,{**active,'state':'finalizada','name':'Otra'}))
 def test_exact_cost_reversal(self):
  original=dict(reversal_of=None,amount_cents=20000,category='publicidad',reference='F-1',cost_date='2026-01-01')
  entry={**original,'amount_cents':-20000,'cost_date':'2026-01-02'}
  self.assertTrue(valid_reversal(original,entry))
  self.assertFalse(valid_reversal(original,{**entry,'amount_cents':-10000}))
  self.assertFalse(valid_reversal(original,{**entry,'reference':'F-2'}))
 def test_communication_evidence(self):
  blocked=dict(state='blocked',reason='Oposición',evidence='',destination='test@example.org')
  self.assertTrue(valid_evidence(None,blocked))
  self.assertFalse(valid_evidence(blocked,{**blocked,'state':'unverified'}))
  self.assertTrue(valid_evidence(blocked,{**blocked,'state':'unverified','evidence':'Solicitud registrada'}))
  self.assertFalse(valid_evidence(None,{**blocked,'state':'documented'}))
