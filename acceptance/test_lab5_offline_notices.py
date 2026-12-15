"""Tests for notice selection: no installer, wheel execution or real data."""
import tempfile,unittest
from pathlib import Path
from lab5_offline_notices import select_notices,digest,notice

class NoticeSelectionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
    def item(self,path,data):
        p=self.root/path
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(data)
        return {'path':path,'bytes':len(data),'sha256':digest(data)}
    def test_select_text_and_skip_changed_bytecode(self):
        lic=self.item('pkg/licenses/LICENSE.txt',b'Original notice')
        pyc=self.item('pkg/licenses/__pycache__/__init__.cpython-314.pyc',b'Old bytecode')
        (self.root/pyc['path']).write_bytes(b'New bytecode')
        selected,excluded=select_notices(self.root,[lic,pyc],'venv')
        self.assertEqual(selected,[(lic['path'],b'Original notice')])
        self.assertEqual(excluded,[{'scope':'venv','path':pyc['path'],'reason':'not-a-notice'}])
    def test_missing_non_notice_does_not_block(self):
        item={'path':'licenses/__pycache__/missing.pyc','bytes':0,'sha256':'0'*64}
        selected,excluded=select_notices(self.root,[item],'venv')
        self.assertFalse(selected)
        self.assertEqual(len(excluded),1)
    def test_changed_notice_still_fails(self):
        item=self.item('LICENSE.txt',b'original')
        (self.root/item['path']).write_bytes(b'changed!')
        with self.assertRaisesRegex(ValueError,'File differs'):select_notices(self.root,[item],'runtime')
    def test_missing_notice_still_fails(self):
        item=self.item('licenses/COPYING',b'original')
        (self.root/item['path']).unlink()
        with self.assertRaisesRegex(ValueError,'Invalid file path'):select_notices(self.root,[item],'runtime')
    def test_no_font_or_code_selected(self):
        for name in ('licenses/__init__.py','licenses/font.ttf','licenses/font.sfd','licenses/tool.exe','licenses/thing.pyd'):
            self.assertFalse(notice(name))
        for name in ('LICENSE.txt','licenses/MIT','COPYING','tcl/license.terms'):
            self.assertTrue(notice(name))
    def test_selected_path_cannot_escape(self):
        with self.assertRaisesRegex(ValueError,'Invalid file path'):
            select_notices(self.root,[{'path':'../LICENSE.txt','bytes':0,'sha256':'0'*64}],'runtime')
if __name__=='__main__':unittest.main()
