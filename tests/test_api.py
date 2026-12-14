import unittest, tempfile
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import app
from engine import DownloadError
class ApiTests(unittest.TestCase):
    def setUp(self):self.client=TestClient(app)
    def test_health(self):
        r=self.client.get('/api/health');self.assertEqual(r.status_code,200);self.assertEqual(r.json()['version'],'0.3')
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
        with patch('main.inspect_post',return_value={'username':'user3131','description':'hello','via':'via : @user3131 (tiktok user)'}) as mock:
            r=self.client.post('/api/preview',json={'url':'https://www.tiktok.com/@user3131/video/123'})
            self.assertEqual(r.status_code,200);self.assertEqual(r.json()['via'],'via : @user3131 (tiktok user)')
            self.assertEqual(r.json()['description'],'hello')
            self.assertEqual(mock.call_args.args[0].platform,'tiktok')
    def test_preview_invalid(self):
        with patch('main.inspect_post') as mock:
            self.assertEqual(self.client.post('/api/preview',json={'url':'https://evil.example'}).status_code,400)
            mock.assert_not_called()
