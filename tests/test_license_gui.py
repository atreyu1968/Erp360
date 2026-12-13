import datetime as dt
import unittest
from licensing_issuer.gui import license_state

class LicensingConsoleTest(unittest.TestCase):
    def test_calendar_states(self):
        item={'not_before':'2026-01-01','expires_on':'2026-12-31'}
        for day,state in [(dt.date(2025,12,31),'Futura'),(dt.date(2026,1,1),'Vigente en fecha'),(dt.date(2026,12,31),'Vigente en fecha'),(dt.date(2027,1,1),'Caducada')]:
            self.assertEqual(license_state(item,day),state)
        self.assertEqual(license_state({**item,'expires_on':None},dt.date(2050,1,1)),'Vigente en fecha')

if __name__=='__main__':unittest.main()
