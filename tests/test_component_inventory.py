import tempfile
import unittest
import zipfile
from pathlib import Path
from installer.component_inventory import inventory

class ComponentInventoryTest(unittest.TestCase):
    def test_online_and_wheel_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            req=root/'requirements.txt'
            req.write_text('Example_Pkg==1.2\n',encoding='utf-8')
            online=inventory(req,'online')
            self.assertEqual(online['direct_requirements'],{'example-pkg':'1.2'})
            self.assertEqual(online['resolution'],'install-time')
            self.assertFalse(online['commercial_clearance'])
            wheels=root/'wheels';wheels.mkdir()
            runtime=root/'runtime';runtime.mkdir()
            (runtime/'LICENSE.txt').write_text('fixture',encoding='utf-8')
            def wheel(name,version):
                path=wheels/f'{name}-{version}-py3-none-any.whl'
                prefix=f'{name}-{version}.dist-info/'
                with zipfile.ZipFile(path,'w') as z:
                    z.writestr(prefix+'METADATA',f'Metadata-Version: 2.4\nName: {name}\nVersion: {version}\nLicense-Expression: MIT\nLicense-File: LICENSE\n\n')
                    z.writestr(prefix+'licenses/LICENSE','fixture')
                return path
            direct=wheel('Example_Pkg','1.2')
            wheel('dependency','2.0')
            result=inventory(req,'offline',wheels,runtime)
            self.assertEqual(len(result['wheel_components']),2)
            item=next(i for i in result['wheel_components'] if i['direct'])
            self.assertEqual(item['declared_license_expression'],'MIT')
            self.assertEqual(len(item['sha256']),64)
            self.assertEqual(len(item['notice_paths_in_wheel']),1)
            self.assertTrue(result['review_required'])
            direct.unlink()
            with self.assertRaises(ValueError):inventory(req,'portable',wheels,runtime)
            req.write_text('example>=1\n',encoding='utf-8')
            with self.assertRaises(ValueError):inventory(req,'online')

if __name__=='__main__':unittest.main()
