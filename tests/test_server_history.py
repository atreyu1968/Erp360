import json
import tempfile
import unittest
from pathlib import Path
from server_task import history

class ServerHistoryTest(unittest.TestCase):
    def test_bounded_summary_and_uncertain_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'logs';folder.mkdir()
            (folder/'server-20261212T100000Z-000001.log').write_bytes(b'PRIVATE_CUSTOMER\n'+b'x'*10000+b'\nERP360 salida: 0\n')
            (folder/'server-20261212T110000Z-000001.log').write_bytes(b'ERP360 salida: 1\n')
            (folder/'server-20261212T120000Z-000001.running').write_bytes(b'PRIVATE_PATH\n')
            (folder/'server-20261212T130000Z-000001.log').write_bytes(b'No final marker\n')
            (folder/'server-20269912T130000Z-000001.log').touch()
            (folder/'unrelated.log').touch()
            result=history(root,False)
            self.assertEqual(result['total_matching_logs'],4)
            self.assertEqual(result['counts']['completed'],1)
            self.assertEqual(result['counts']['failed'],1)
            self.assertEqual(result['counts']['unconfirmed_exit'],1)
            self.assertEqual(result['counts']['missing_exit_marker'],1)
            self.assertEqual(history(root,True)['counts']['open_or_interrupted'],1)
            self.assertEqual(history(root,None)['counts']['open_or_interrupted'],1)
            self.assertEqual(history(root,False,2)['examined'],2)
            for value in (tmp,'PRIVATE_CUSTOMER','PRIVATE_PATH'):
                self.assertNotIn(value,json.dumps(result))
            with self.assertRaises(ValueError):history(root,False,101)

if __name__=='__main__':unittest.main()
