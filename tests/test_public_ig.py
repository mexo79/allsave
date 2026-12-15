import json, unittest
from public_ig import parse_page, as_gallery, PublicError, cdn

def page(*nodes):
    return '<html><script type="application/json">'+json.dumps({'require':list(nodes)})+'</script></html>'

def img(n):
    return {'media_type':1,'image_versions2':{'candidates':[{'url':f'https://a.cdninstagram.com/{n}_small.jpg','width':100,'height':100},{'url':f'https://a.cdninstagram.com/{n}.jpg','width':1000,'height':1000}]}}

class PublicInstagramTests(unittest.TestCase):
    def test_mixed_album(self):
        node={'code':'ABC','media_type':8,'carousel_media_count':3,'user':{'username':'tester'},'caption':{'text':'Hello'},'carousel_media':[img(1),{'media_type':2,'video_versions':[{'url':'https://a.fbcdn.net/2.mp4','width':100,'height':100}]},img(3)]}
        result=parse_page(page({'code':'OTHER',**img(8)},node),'ABC')
        self.assertEqual([x['kind'] for x in result['items']],['image','video','image'])
        self.assertTrue(result['items'][0]['url'].endswith('/1.jpg'))
        self.assertEqual(as_gallery(result)[0][2]['username'],'tester')
        self.assertEqual(result['caption'],'Hello')
    def test_sidecar(self):
        node={'shortcode':'ABC','edge_sidecar_to_children':{'edges':[{'node':{'display_url':'https://a.cdninstagram.com/1.jpg'}},{'node':{'display_url':'https://a.cdninstagram.com/2.jpg'}}]}}
        result=parse_page(page(node),'ABC')
        self.assertEqual(len(result['items']),2)
    def test_no_partial_album(self):
        with self.assertRaisesRegex(PublicError,'missing_media'):
            parse_page(page({'code':'ABC',**img(1)},{'code':'ABC','media_type':8,'carousel_media_count':2,'carousel_media':[img(1)]}),'ABC')
    def test_private(self):
        with self.assertRaisesRegex(PublicError,'access'):
            parse_page(page({'code':'ABC','user':{'is_private':True},**img(1)}),'ABC')
    def test_no_matching_post(self):
        with self.assertRaises(PublicError):parse_page(page({'code':'OTHER',**img(1)}),'ABC')
    def test_cdn(self):
        for url in ('http://a.cdninstagram.com/a','https://a.cdninstagram.com.evil.org/a','https://127.0.0.1/a','https://u@a.fbcdn.net/a'):
            self.assertFalse(cdn(url))

    def test_metadata_without_video_urls(self):
        from public_ig import parse_metadata
        r=parse_metadata(page({'code':'OTHER','user':{'username':'wrong'}},{'code':'ABC','owner':{'username':'correct','full_name':'Display'}}),'ABC')
        self.assertEqual(r['username'],'correct')
    def test_metadata_private(self):
        from public_ig import parse_metadata
        with self.assertRaisesRegex(PublicError,'access'):
            parse_metadata(page({'code':'ABC','user':{'username':'private','is_private':True}}),'ABC')
