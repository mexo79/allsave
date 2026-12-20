import unittest, tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import app
from engine import DownloadError
class ApiTests(unittest.TestCase):
    def setUp(self):self.client=TestClient(app)
    def test_health(self):
        r=self.client.get('/api/health');self.assertEqual(r.status_code,200);self.assertEqual(r.json()['version'],'0.11.0')
    def test_detect(self):
        r=self.client.post('/api/detect',json={'url':'https://x.com/u/status/123?s=1'})
        self.assertEqual(r.json()['platform'],'twitter')
    def test_invalid_url(self):
        self.assertEqual(self.client.post('/api/detect',json={'url':'https://evil.example'}).status_code,400)
    def test_permission(self):
        self.assertEqual(self.client.post('/api/download',json={'url':'https://x.com/u/status/1'}).status_code,400)
    def test_invalid_options(self):
        self.assertEqual(self.client.post('/api/download',json={'url':'https://x.com/u/status/1','authorized':True,'mode':'all','quality':'720'}).status_code,400)
    def test_host_origin(self):
        self.assertEqual(self.client.get('/api/health',headers={'host':'evil.example'}).status_code,403)
        self.assertEqual(self.client.get('/api/health',headers={'origin':'https://evil.example'}).status_code,403)
    def test_download_cleanup_and_options(self):
        root=Path(tempfile.mkdtemp());media=root/'test.mp4';media.write_bytes(b'fake')
        with patch('main.download',return_value=(root,media,'twitter.mp4')) as mock:
            r=self.client.post('/api/download',json={'url':'https://x.com/u/status/1','authorized':True,'mode':'video','quality':'720'})
            self.assertEqual(r.status_code,200);self.assertEqual(r.content,b'fake')
            self.assertEqual(mock.call_args.kwargs['options'].quality,'720');self.assertFalse(root.exists())
    def test_failure_releases_slot(self):
        with patch('main.download',side_effect=DownloadError('test error')):
            for _ in range(2):
                self.assertEqual(self.client.post('/api/download',json={'url':'https://x.com/u/status/1','authorized':True}).status_code,422)

    def test_preview(self):
        with patch('main.inspect_post',return_value={'username':'user3131','description':'hello','via':'cr : @user3131 (tiktok user)'}) as mock:
            r=self.client.post('/api/preview',json={'url':'https://www.tiktok.com/@user3131/video/123'})
            self.assertEqual(r.status_code,200);self.assertEqual(r.json()['via'],'cr : @user3131 (tiktok user)')
            self.assertEqual(r.json()['description'],'hello')
            self.assertEqual(mock.call_args.args[0].platform,'tiktok')
    def test_preview_invalid(self):
        with patch('main.inspect_post') as mock:
            self.assertEqual(self.client.post('/api/preview',json={'url':'https://evil.example'}).status_code,400)
            mock.assert_not_called()

    def test_prepare_separate_files(self):
        root=Path(tempfile.mkdtemp())
        a=root/'a.jpg';b=root/'b.png';a.write_bytes(b'photo1');b.write_bytes(b'photo2')
        with patch('main.collect',return_value=(root,[a,b])):
            r=self.client.post('/api/prepare',json={'url':'https://instagram.com/p/ABC','authorized':True})
        self.assertEqual(r.status_code,200);data=r.json();token=data['token']
        try:
            self.assertEqual(len(data['items']),2)
            self.assertEqual(data['items'][0]['name'],'instagram_01.jpg')
            self.assertEqual(data['items'][1]['name'],'instagram_02.png')
            self.assertEqual(self.client.get(data['items'][1]['download_url']).content,b'photo2')
            thumb=self.client.get(data['items'][0]['preview_url'])
            self.assertEqual(thumb.headers['content-type'],'image/jpeg')
            self.assertEqual(self.client.get('/api/prepared/'+token+'/3').status_code,404)
            self.assertEqual(self.client.get('/api/prepared/wrong/1').status_code,404)
        finally:self.client.delete('/api/prepared/'+token)
        self.assertFalse(root.exists())
        self.assertEqual(self.client.get(data['items'][0]['download_url']).status_code,404)

    def test_prepare_needs_permission(self):
        with patch('main.collect') as mock:
            r=self.client.post('/api/prepare',json={'url':'https://instagram.com/p/ABC'})
            self.assertEqual(r.status_code,400);mock.assert_not_called()

    def test_youtube_detect_and_health(self):
        r=self.client.post('/api/detect',json={'url':'https://youtu.be/AbCdEf123_-?si=abc'})
        self.assertEqual(r.status_code,200);self.assertEqual(r.json()['platform'],'youtube')
        self.assertEqual(r.json()['url'],'https://www.youtube.com/watch?v=AbCdEf123_-')
        self.assertIn('max_mib',self.client.get('/api/health').json())

    def test_browser_attachment_and_head(self):
        root=Path(tempfile.mkdtemp());media=root/'reel.mp4';media.write_bytes(b'video-data')
        with patch('main.collect',return_value=(root,[media])):
            r=self.client.post('/api/prepare',json={'url':'https://instagram.com/reel/ABC','authorized':True})
        self.assertEqual(r.status_code,200)
        data=r.json();token=data['token'];url=data['items'][0]['download_url']
        try:
            head=self.client.head(url,headers={'origin':'null'})
            self.assertEqual(head.status_code,200)
            self.assertEqual(head.content,b'')
            self.assertEqual(head.headers['content-length'],str(len(b'video-data')))
            for headers in ({'origin':'null'},{'origin':'http://127.0.0.1:8765'},{}):
                result=self.client.get(url,headers=headers)
                self.assertEqual(result.status_code,200)
                self.assertEqual(result.content,b'video-data')
                self.assertEqual(result.headers['content-type'],'video/mp4')
                self.assertIn('attachment',result.headers['content-disposition'])
            self.assertEqual(self.client.get(url,headers={'origin':'https://evil.example'}).status_code,403)
            self.assertEqual(self.client.get('/api/health',headers={'origin':'null'}).status_code,403)
            self.assertEqual(self.client.delete('/api/prepared/'+token,headers={'origin':'null'}).status_code,403)
            media.unlink()
            self.assertEqual(self.client.get(url).status_code,404)
        finally:self.client.delete('/api/prepared/'+token)

    def test_no_permission_checkbox(self):
        page=self.client.get('/').text
        self.assertNotIn('id="permission"',page)
        self.assertNotIn("$('permission')",page)
        self.assertIn('authorized:true',page)
        self.assertIn('beyan edersin',page)

    def test_compact_ui_controls(self):
        from html.parser import HTMLParser
        import re
        page=self.client.get('/').text
        class Ids(HTMLParser):
            def __init__(self):super().__init__();self.ids=[]
            def handle_starttag(self,tag,attrs):
                for key,value in attrs:
                    if key=='id':self.ids.append(value)
        parser=Ids();parser.feed(page)
        self.assertEqual(len(parser.ids),len(set(parser.ids)))
        for name in re.findall(r"\$\('([^']+)'\)",page):
            self.assertIn(name,parser.ids)
        self.assertIn('<details id="advanced">',page)
        self.assertIn('await saveItems(data.items)',page)

    def test_auto_video_mode_mp3_disabled(self):
        page=self.client.get('/').text
        self.assertIn('<option value="mp3" disabled>',page)
        self.assertIn("data.kind==='video'",page)
        self.assertIn("?'video':'all'",page)
        self.assertIn("$('quality').value='best'",page)
