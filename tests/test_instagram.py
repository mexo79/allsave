import shutil, unittest
from pathlib import Path
from platforms import detect
from engine import collect, command, order, Options, EngineFailure, DownloadError, classify_error

class InstagramTests(unittest.TestCase):
    def test_normalization(self):
        for link in ('https://m.instagram.com/p/ABC/?img_index=3&igsh=123','https://www.instagram.com/some.user/p/ABC/','instagram.com/p/ABC'):
            self.assertEqual(detect(link).url,'https://www.instagram.com/p/ABC/')
        self.assertEqual(detect('https://instagram.com/reels/ABC').url,'https://www.instagram.com/reel/ABC/')
    def test_album_command(self):
        p=detect('https://instagram.com/p/ABC')
        self.assertEqual(order(p),('public_ig',))
        self.assertEqual(order(p,Options('video')),('yt_dlp',))
        self.assertIn('public_ig',command('public_ig',p,Path('out')))
        args=command('gallery_dl',p,Path('out'))
        self.assertIn('extractor.instagram.order-files=asc',args)
        self.assertIn('extractor.instagram.videos=merged',args)
        self.assertEqual(args[args.index('-f')+1],'{num:03d}_{media_id}.{extension}')
    def test_carousel_order(self):
        def fake(cmd):
            folder=Path(cmd[cmd.index('--directory')+1])
            for name in ('003_100.jpg','001_999.jpg','002_500.mp4'):(folder/name).write_bytes(b'x')
            return 0
        root,files=collect(detect('https://instagram.com/p/ABC'),fake)
        try:self.assertEqual([p.name for p in files],['001_999.jpg','002_500.mp4','003_100.jpg'])
        finally:shutil.rmtree(root)
    def test_login_redirect(self):
        def fake(cmd):raise EngineFailure('access')
        with self.assertRaisesRegex(DownloadError,'anonim erişim'):collect(detect('https://instagram.com/p/ABC'),fake)
    def test_classify(self):
        self.assertEqual(classify_error('HTTP redirect to login page'),'access')
        self.assertEqual(classify_error('HTTP 429 Too Many Requests'),'rate_limit')
        self.assertEqual(classify_error('No module named gallery_dl'),'installation')
        self.assertEqual(classify_error('HTTP 404'),'unavailable')
        self.assertEqual(classify_error('HTTP 401 Unauthorized'),'access')
        self.assertEqual(classify_error('ALLSAVE_PUBLIC_IG:missing_media'),'missing_media')

    def test_reel_links(self):
        from metadata import inspect_post
        for link in ('https://www.instagram.com/reel/ABC/','https://instagram.com/some.user/reel/ABC/'):
            p=detect(link)
            self.assertEqual(p.kind,'video')
            self.assertEqual(order(p),('yt_dlp','public_ig'))
            self.assertEqual(order(p,Options('video','720')),('yt_dlp',))
            calls=[]
            def fake(cmd):
                calls.append(cmd[2])
                return {'uploader_id':'tester','description':'reel'}
            self.assertEqual(inspect_post(p,fake)['username'],'tester')
            self.assertEqual(calls,['yt_dlp'])
        p=detect('https://www.instagram.com/share/reel/ABC/')
        self.assertEqual(p.kind,'short')
        self.assertEqual(order(p),('yt_dlp',))
    def test_reel_successful_warning(self):
        import subprocess
        from unittest.mock import patch
        from engine import run
        def fake(*args,**kwargs):
            kwargs['stderr'].write(b'WARNING: HTTP Error 403 in optional request')
            return subprocess.CompletedProcess(args[0],0)
        with patch('engine.subprocess.run',side_effect=fake):
            self.assertEqual(run(['python','-m','yt_dlp']),0)
    def test_reel_fallback_and_album_separation(self):
        calls=[]
        def fake(cmd):
            calls.append(cmd[2])
            if cmd[2]=='yt_dlp': return 1
            folder=Path(cmd[cmd.index('--directory')+1])
            (folder/'001.mp4').write_bytes(b'x');return 0
        root,files=collect(detect('https://instagram.com/reel/ABC'),fake)
        try:
            self.assertEqual(calls,['yt_dlp','public_ig'])
            self.assertEqual(files[0].suffix,'.mp4')
        finally:shutil.rmtree(root)
        calls.clear()
        root,files=collect(detect('https://instagram.com/p/ABC'),fake)
        try:self.assertEqual(calls,['public_ig'])
        finally:shutil.rmtree(root)
    def test_reel_explicit_access_stops(self):
        calls=[]
        def fake(cmd):
            calls.append(cmd[2]);raise EngineFailure('access')
        with self.assertRaises(DownloadError):collect(detect('https://instagram.com/reel/ABC'),fake)
        self.assertEqual(calls,['yt_dlp'])

    def test_auto_video_best_keeps_reel_fallback(self):
        self.assertEqual(order(detect('https://instagram.com/reel/ABC'),Options('video','best')),('yt_dlp','public_ig'))
        self.assertEqual(order(detect('https://instagram.com/reel/ABC'),Options('video','720')),('yt_dlp',))
        self.assertEqual(order(detect('https://instagram.com/p/ABC')),('public_ig',))
