"""Regression checks for the unified PC app; no external network or models."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from creator_api import app, creator_runner
from engine import collect, order, Options, EngineFailure, DownloadError
from platforms import detect

X = "https://x.com/brndxix/status/2132190046446932267/video/1"

class UnifiedTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_both_modes_on_one_server(self):
        root = self.client.get('/')
        standard = self.client.get('/standard')
        self.assertEqual(root.status_code, 200)
        self.assertEqual(standard.status_code, 200)
        self.assertIn("location.assign('/standard')", root.text)
        self.assertIn('id="download"', standard.text)
        self.assertIn('href="/"', standard.text)
        self.assertNotIn('id="copyVia"', standard.text)
        self.assertNotIn('id="copyDescription"', standard.text)
        self.assertIn('id="copyCredit"', root.text)
        self.assertIn('id="copyCaption"', root.text)
        self.assertNotIn('id="generate"', root.text)
        for tool in ('importLink','audio','cover','trim','progressPanel'):
            self.assertIn('id="'+tool+'"', root.text)
        self.assertNotIn('/api/translation-engines', root.text)
        self.assertNotIn('Hy-MT3', root.text)
        self.assertEqual(self.client.get('/api/health').status_code, 200)
        self.assertEqual(self.client.post('/api/detect', json={'url':X}).json()['platform'], 'twitter')

    def test_standard_download_on_creator_port(self):
        root = Path(tempfile.mkdtemp())
        file = root/'clip.mp4'
        file.write_bytes(b'video')
        headers = {'origin':'http://127.0.0.1:8766'}
        with patch('main.collect', return_value=(root,[file])):
            r = self.client.post('/api/prepare',json={'url':X,'authorized':True},headers=headers)
        self.assertEqual(r.status_code,200,r.text)
        data = r.json()
        try:
            download = self.client.get(data['items'][0]['download_url'],headers={'origin':'null'})
            self.assertEqual(download.content,b'video')
            self.assertIn('attachment',download.headers['content-disposition'])
        finally:
            self.client.delete('/api/prepared/'+data['token'])
        self.assertFalse(root.exists())
        self.assertEqual(self.client.get('/api/health',headers={'origin':'null'}).status_code,403)

    def test_x_video_fallback_filters_photos(self):
        post = detect(X)
        self.assertEqual(post.url,'https://x.com/brndxix/status/2132190046446932267')
        opts = Options('video','best')
        self.assertEqual(order(post,opts),('yt_dlp',))
        self.assertEqual(order(post,opts,True),('gallery_dl','yt_dlp'))
        engines=[]
        def runner(args):
            engines.append(args[2])
            if args[2]=='gallery_dl':
                self.assertIn('extractor.twitter.videos=true',args)
                (Path(args[args.index('--directory')+1])/'photo.jpg').write_bytes(b'photo')
                return 0
            (Path(args[args.index('-o')+1]).parent/'clip.mp4').write_bytes(b'video')
            return 0
        root,files = collect(post,runner=runner,options=opts,video_fallback=True)
        try:
            self.assertEqual(engines,['gallery_dl','yt_dlp'])
            self.assertEqual([f.suffix for f in files],['.mp4'])
        finally:
            shutil.rmtree(root)

    def test_access_error_stops_fallback(self):
        calls=[]
        def runner(args):
            calls.append(args[2])
            raise EngineFailure('access')
        with self.assertRaises(DownloadError):
            collect(detect(X),runner=runner,options=Options('video','best'),video_fallback=True)
        self.assertEqual(calls,['gallery_dl'])

    def test_gallery_runner_uses_existing_engine(self):
        with patch('creator_api.run_engine',return_value=0) as run:
            self.assertEqual(creator_runner(['python','-m','gallery_dl','--',X]),0)
            run.assert_called_once()

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
    def test_creator_x_import_returns_playable_inline_video(self):
        root=Path(tempfile.mkdtemp())
        video=root/'test.mp4'
        subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-f','lavfi','-i','color=c=black:s=64x64:r=24:d=1','-c:v','libx264','-pix_fmt','yuv420p',str(video)],check=True)
        with patch('creator_api.collect',return_value=(root,[video])) as mock:
            r=self.client.post('/api/import-link',json={'url':X,'authorized':True},headers={'x-allsave-job':'1'*32})
        self.assertEqual(r.status_code,200,r.text)
        entry=r.json()
        try:
            self.assertTrue(mock.call_args.kwargs['video_fallback'])
            self.assertEqual(mock.call_args.args[0].platform,'twitter')
            self.assertNotIn('content-disposition',r.headers)
            preview=self.client.get(entry['preview_url'])
            self.assertEqual(preview.status_code,200)
            self.assertEqual(preview.headers['content-type'],'video/mp4')
            self.assertNotIn('content-disposition',preview.headers)
            self.assertEqual(len(preview.content),entry['size'])
            self.assertEqual(self.client.get('/api/progress/'+'1'*32).json()['percent'],100)
        finally:
            self.client.delete(entry['preview_url'])
        self.assertFalse(root.exists())
