import unittest
from metadata import inspect_post, normalize_gallery, normalize_yt, safe_image
from platforms import detect

class MetadataTests(unittest.TestCase):
    def test_tiktok_via_and_caption(self):
        post=detect('https://www.tiktok.com/@user3131/video/123')
        r=inspect_post(post,lambda cmd:{'uploader_id':'@user3131','description':'İlk satır\n#etiket','thumbnail':'https://p16.tiktokcdn.com/photo.jpg'} if cmd[2]=='yt_dlp' else [])
        self.assertEqual(r['via'],'via : @user3131 (tiktok user)')
        self.assertEqual(r['description'],'İlk satır\n#etiket')
        self.assertEqual(r['username_source'],'metadata')
    def test_instagram_gallery(self):
        post=detect('https://instagram.com/p/ABC')
        data=[[2,'',{'owner':{'username':'photo.user'},'caption':'Açıklama'}],[3,'https://s.cdninstagram.com/one.jpg',{'extension':'jpg'}],[3,'https://s.cdninstagram.com/two.jpg',{'extension':'jpg'}]]
        r=inspect_post(post,lambda cmd:data if cmd[2]=='gallery_dl' else None)
        self.assertEqual(r['via'],'via : @photo.user (instagram user)')
        self.assertEqual(r['description'],'Açıklama')
        self.assertEqual(len(r['images']),2)
    def test_short_link(self):
        post=detect('https://vm.tiktok.com/ABC')
        r=inspect_post(post,lambda cmd:{'uploader_id':'@resolved','description':'post','thumbnail':'https://p.tiktokcdn.com/x.jpg'})
        self.assertEqual(r['username'],'resolved')
    def test_url_fallback(self):
        r=inspect_post(detect('https://x.com/test_user/status/1'),lambda cmd:None)
        self.assertEqual(r['via'],'via : @test_user (twitter user)')
        self.assertEqual(r['username_source'],'url')
        self.assertFalse(r['metadata_available'])
        self.assertIsNone(r['description'])
    def test_no_fake_handle(self):
        r=normalize_yt(detect('https://facebook.com/watch?v=123'),{'uploader_id':'123','uploader':'Display Name'})
        self.assertIsNone(r['username'])
        self.assertEqual(r['display_name'],'Display Name')
    def test_thumbnail_allowlist(self):
        for value in ['http://cdninstagram.com/x.jpg','https://cdninstagram.com.evil.net/x.jpg','https://127.0.0.1/x.jpg','https://user@cdninstagram.com/x.jpg','javascript:alert(1)','https://cdninstagram.com:123/x.jpg']:
            self.assertIsNone(safe_image(value))
        self.assertIsNotNone(safe_image('https://pbs.twimg.com/media/x.jpg'))
