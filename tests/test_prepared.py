import tempfile, shutil, unittest
from pathlib import Path
from engine import collect
from platforms import detect
from prepared import PreparedStore

class PreparedTests(unittest.TestCase):
    def test_collect_without_zip(self):
        def fake(cmd):
            folder=Path(cmd[cmd.index('--directory')+1])
            for name in ['10.jpg','2.jpg','1.jpg']:(folder/name).write_bytes(b'photo')
            return 0
        root,files=collect(detect('https://instagram.com/p/ABC'),fake)
        try:
            self.assertEqual([p.name for p in files],['1.jpg','2.jpg','10.jpg'])
            self.assertFalse(list(root.rglob('*.zip')))
        finally:shutil.rmtree(root)
    def test_active_file_survives_discard(self):
        store=PreparedStore();root=Path(tempfile.mkdtemp());p=root/'1.jpg';p.write_bytes(b'x')
        try:
            data=store.add(root,[p],'instagram');key=data['token']
            self.assertIsNotNone(store.acquire(key,1))
            store.discard(key)
            self.assertTrue(p.exists())
            self.assertIsNone(store.acquire(key,1))
            store.release(key)
            self.assertFalse(root.exists())
        finally:store.close();shutil.rmtree(root,ignore_errors=True)
