"""Synthetic test vectors and rate window regression."""
from unittest.mock import patch
import test_v03 as base
import hr_security as sec

class PortalSecurity(base.V03):
 def test_totp_and_rate(self):
  self.assertEqual(sec.totp(b'12345678901234567890',1),'287082')
  with base.erp.db() as c,patch.object(sec,'clock',return_value=120) as clock:
   for _ in range(120):
    self.assertTrue(sec.login_limit(c))
   self.assertFalse(sec.login_limit(c))
   clock.return_value=180
   self.assertTrue(sec.login_limit(c))
