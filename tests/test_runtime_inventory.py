import tempfile
import unittest
from pathlib import Path
from importlib.metadata import distributions
from runtime_inventory import collect

class RuntimeInventoryTest(unittest.TestCase):
    def test_inventory_and_pin_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            req=root/'requirements.txt'
            req.write_text('example_pkg==1.2\n',encoding='utf-8')
            info=root/'example_pkg-1.2.dist-info'
            info.mkdir()
            (info/'METADATA').write_text('Metadata-Version: 2.4\nName: example-pkg\nVersion: 1.2\nLicense-Expression: MIT\nLicense-File: LICENSE\n\n',encoding='utf-8')
            (info/'licenses').mkdir()
            (info/'licenses'/'LICENSE').write_text('fixture',encoding='utf-8')
            (info/'RECORD').write_text('example_pkg-1.2.dist-info/licenses/LICENSE,,\n',encoding='utf-8')
            found=list(distributions(path=[str(root)]))
            report=collect(req,found)
            self.assertEqual(report['direct_mismatches'],[])
            item=report['packages'][0]
            self.assertTrue(item['direct'])
            self.assertEqual(item['declared_license_expression'],'MIT')
            self.assertTrue(item['notice_files'][0]['present'])
            (info/'licenses'/'LICENSE').unlink()
            self.assertFalse(collect(req,found)['packages'][0]['notice_files'][0]['present'])
            req.write_text('example-pkg==2.0\nmissing==3.0\n',encoding='utf-8')
            self.assertEqual(collect(req,found)['direct_mismatches'],[
                {'name':'example-pkg','expected':'2.0','installed':'1.2'},
                {'name':'missing','expected':'3.0','installed':None}])
            with self.assertRaises(ValueError):collect(req,found+found)

if __name__=='__main__':unittest.main()
