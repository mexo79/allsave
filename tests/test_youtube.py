import os, unittest
from pathlib import Path
from unittest.mock import patch
from engine import Options, command, order, env_int, MAX_BYTES
from platforms import detect
from metadata import inspect_post, normalize_yt

class YouTubeTests(unittest.TestCase):
    def test_links(self):
        for url in ['https://youtu.be/AbCdEf123_-?si=1','https://www.youtube.com/watch?v=AbCdEf123_-&list=PL123','https://youtube.com/shorts/AbCdEf123_-','https://m.youtube.com/watch?v=AbCdEf123_-','https://www.youtube.com/embed/AbCdEf123_-','https://www.youtube.com/live/AbCdEf123_-']:
            with self.subTest(url=url):
                p=detect(url)
                self.assertEqual((p.platform,p.kind,p.url),('youtube','video','https://www.youtube.com/watch?v=AbCdEf123_-'))
    def test_invalid(self):
        for url in ['https://youtube.com.evil.example/watch?v=AbCdEf123_-','https://youtube.com/playlist?list=PL123','https://youtube.com/@channel','https://youtu.be/abc','https://youtube.com/watch?v=AbCdEf123_-&v=12345678901']:
            with self.subTest(url=url):
                with self.assertRaises(ValueError):detect(url)
    def test_engine_options(self):
        p=detect('https://youtu.be/AbCdEf123_-')
        self.assertEqual(order(p),('yt_dlp',))
        args=command('yt_dlp',p,Path('out'),Options('video','2160'),True)
        self.assertEqual(args[args.index('--max-filesize')+1],str(MAX_BYTES))
        self.assertEqual(args[args.index('-f')+1],'bv[height<=2160]+ba/b[height<=2160]/bv[height<=2160]')
        self.assertIn('--match-filter',args)
    def test_config(self):
        with patch.dict(os.environ,{'ALLSAVE_TEST':'4096'}):
            self.assertEqual(env_int('ALLSAVE_TEST',2048,1,16384),4096)
        with patch.dict(os.environ,{'ALLSAVE_TEST':'invalid'}):
            self.assertEqual(env_int('ALLSAVE_TEST',2048,1,16384),2048)
    def test_metadata(self):
        p=detect('https://youtu.be/AbCdEf123_-')
        r=inspect_post(p,lambda cmd:{'uploader_id':'@example','channel_id':'UC123abc','description':'Description','thumbnail':'https://i.ytimg.com/vi/AbCdEf123_-/hqdefault.jpg'})
        self.assertEqual(r['via'],'cr : @example (youtube user)')
        self.assertEqual(r['description'],'Description')
        self.assertTrue(r['thumbnail'])
        self.assertIsNone(normalize_yt(p,{'channel_id':'UC123abc','uploader':'Example'})['username'])
