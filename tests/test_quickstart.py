import tempfile
import unittest
from pathlib import Path
from installer.quickstart import generate

class QuickstartTest(unittest.TestCase):
    def test_self_contained_and_escaped(self):
        with tempfile.TemporaryDirectory() as tmp:
            image=Path(tmp)/'logo.webp';image.write_bytes(b'fixture')
            html=generate(image,'<test>')
            self.assertIn('data:image/webp;base64,Zml4dHVyZQ==',html)
            self.assertIn('&lt;test&gt;',html)
            self.assertNotIn('<test>',html)
            for section in ('install','start','network','backup','license','limits'):
                self.assertIn('id="'+section+'"',html)

if __name__=='__main__':unittest.main()
