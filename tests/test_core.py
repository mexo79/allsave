import unittest, shutil, zipfile
from pathlib import Path
from platforms import detect
from engine import download, order, DownloadError, command, Options
from unittest.mock import patch
import subprocess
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
class OptionTests(unittest.TestCase):
    def test_more_share_links(self):
        self.assertEqual(detect('https://www.instagram.com/share/reel/ABC').kind,'short')
        self.assertEqual(detect('https://www.facebook.com/groups/123/posts/456/').kind,'post')
    def test_quality(self):
        post=detect('https://www.instagram.com/reel/ABC')
        args=command('yt_dlp',post,Path('out'),Options('video','720'),True)
        self.assertEqual(args[args.index('-f')+1],'bv[height<=720]+ba/b[height<=720]/bv[height<=720]')
        args=command('yt_dlp',post,Path('out'),Options('video','720'),False)
        self.assertEqual(args[args.index('-f')+1],'b[height<=720]/bv[height<=720]')
    def test_mp3(self):
        args=command('yt_dlp',detect('https://x.com/u/status/1'),Path('out'),Options('mp3'),True)
        self.assertIn('-x',args);self.assertIn('mp3',args)
        with patch('engine.has_ffmpeg',return_value=False):
            with self.assertRaisesRegex(DownloadError,'FFmpeg'):download(detect('https://x.com/u/status/1'),options=Options('mp3'))
    def test_invalid_options(self):
        for args in [('all','720'),('video','999'),('bad','best')]:
            with self.assertRaises(ValueError):Options(*args)
    def test_video_does_not_accept_photo(self):
        def fake(cmd):
            folder=Path(cmd[cmd.index('-o')+1]).parent
            (folder/'x.jpg').write_bytes(b'fake');return 0
        with self.assertRaises(DownloadError):download(detect('https://x.com/u/status/1'),fake,Options('video'))
    def test_timeout(self):
        def fake(cmd):raise subprocess.TimeoutExpired(cmd,100)
        with self.assertRaisesRegex(DownloadError,'zaman aşımı'):download(detect('https://x.com/u/status/1'),fake)
if __name__=='__main__':unittest.main()
