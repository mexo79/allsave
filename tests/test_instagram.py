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
