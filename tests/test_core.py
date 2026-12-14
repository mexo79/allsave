import unittest, shutil, zipfile
from pathlib import Path
from platforms import detect
from engine import download, order, DownloadError
class PlatformTests(unittest.TestCase):
    def test_valid(self):
        for url,platform,kind in [('https://www.instagram.com/p/ABC/?igsh=123','instagram','post'),('instagram.com/reel/AbC','instagram','video'),('https://vm.tiktok.com/abc/','tiktok','short'),('https://www.tiktok.com/@test/photo/123','tiktok','photo'),('https://x.com/test/status/123/photo/1?s=20','twitter','post'),('https://twitter.com/i/web/status/123','twitter','post'),('https://www.facebook.com/watch/?v=123&ref=foo','facebook','video'),('https://fb.watch/ABC/','facebook','short'),('https://www.facebook.com/share/r/ABC/','facebook','short')]:
            with self.subTest(url=url):
                p=detect(url); self.assertEqual((p.platform,p.kind),(platform,kind))
    def test_invalid(self):
        for url in ['https://instagram.com.evil.net/p/abc','https://evil.net/?instagram.com','https://instagram.com@evil.net/p/abc','https://x.com:444/a/status/123','file:///etc/passwd','https://instagram.com/user','https://x.com/a','https://x.com\\@evil.com/a/status/1','https://127.0.0.1','https://www.instagram.com/stories/user/123']:
            with self.subTest(url=url):
                with self.assertRaises(ValueError): detect(url)
    def test_cleanup(self):
        self.assertEqual(detect('https://facebook.com/watch/?v=123&ref=foo').url,'https://facebook.com/watch?v=123')
        self.assertEqual(detect('https://x.com/u/status/123/photo/1?s=20').url,'https://x.com/u/status/123')
class EngineTests(unittest.TestCase):
    def test_multiple(self):
        def fake(cmd):
            folder=Path(cmd[cmd.index('--directory')+1]); (folder/'a.jpg').write_bytes(b'fake');(folder/'b.mp4').write_bytes(b'fake');return 0
        root,file,name=download(detect('https://instagram.com/p/ABC'),fake)
        try:
            self.assertEqual(name,'instagram.zip')
            with zipfile.ZipFile(file) as z: self.assertEqual(z.namelist(),['01.jpg','02.mp4'])
        finally: shutil.rmtree(root)
    def test_fallback(self):
        calls=[]
        def fake(cmd):
            calls.append(cmd[2]);
            if cmd[2]=='gallery_dl': return 1
            folder=Path(cmd[cmd.index('-o')+1]).parent;(folder/'a.mp4').write_bytes(b'fake');return 0
        root,file,name=download(detect('https://x.com/user/status/123'),fake)
        try: self.assertEqual(calls,['gallery_dl','yt_dlp']);self.assertEqual(name,'twitter.mp4')
        finally: shutil.rmtree(root)
    def test_failure(self):
        with self.assertRaises(DownloadError):download(detect('https://instagram.com/p/ABC'),lambda cmd:1)
if __name__=='__main__':unittest.main()
