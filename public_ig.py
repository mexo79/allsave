"""Read only media already present in a publicly accessible single-post HTML page.
No cookies, private endpoints, login redirects or access-control workarounds.
"""
import argparse
import json
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError
from platforms import detect

MAX_HTML=12*1024*1024
MAX_ITEMS=30
MIME={'image/jpeg':'.jpg','image/png':'.png','image/webp':'.webp','image/avif':'.avif','image/gif':'.gif','video/mp4':'.mp4','video/webm':'.webm'}

class PublicError(Exception): pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def cdn(url):
    if not isinstance(url,str) or len(url)>8192:return False
    try:
        u=urlsplit(url)
        h=u.hostname or ''
        return u.scheme=='https' and not u.username and not u.password and u.port in (None,443) and any(h==d or h.endswith('.'+d) for d in ('cdninstagram.com','fbcdn.net'))
    except ValueError:return False

def fetch(url,accept):
    try:
        return build_opener(ProxyHandler(),NoRedirect()).open(Request(url,headers={'User-Agent':'AllSave/0.7','Accept':accept}),timeout=8 if accept=='text/html' else 15)
    except HTTPError as e:
        code=e.code
        location=e.headers.get('Location','')
        e.close()
        if code in (401,403) or '/accounts/login' in location or '/challenge' in location:raise PublicError('access')
        if code==429:raise PublicError('rate_limit')
        if code in (404,410):raise PublicError('unavailable')
        if 300<=code<400:raise PublicError('redirect')
        raise PublicError('network')
    except (URLError,TimeoutError,OSError):raise PublicError('network')

class Scripts(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False);self.current=None;self.values=[]
    def handle_starttag(self,tag,attrs):
        if tag=='script': self.current=[]
    def handle_data(self,data):
        if self.current is not None:self.current.append(data)
    def handle_endtag(self,tag):
        if tag=='script' and self.current is not None:
            self.values.append(''.join(self.current));self.current=None

def objects(value):
    stack=[value];seen=0
    while stack and seen<200000:
        x=stack.pop();seen+=1
        if isinstance(x,dict):
            yield x;stack.extend(x.values())
        elif isinstance(x,list):stack.extend(x)
        elif isinstance(x,str) and len(x)<MAX_HTML and x.lstrip().startswith(('{','[')):
            try: stack.append(json.loads(x))
            except (ValueError,RecursionError):pass

def best(values):
    options=[]
    for item in values if isinstance(values,list) else []:
        if not isinstance(item,dict):continue
        url=item.get('url') or item.get('src')
        if not cdn(url):continue
        try:area=max(0,int(item.get('width') or item.get('config_width') or 0))*max(0,int(item.get('height') or item.get('config_height') or 0))
        except (ValueError,TypeError):area=0
        options.append((area,url))
    return max(options,key=lambda x:x[0])[1] if options else None

def as_dict(value):return value if isinstance(value,dict) else {}

def item(node):
    video=node.get('is_video') is True or node.get('media_type')==2 or node.get('__typename') in ('GraphVideo','XDTGraphVideo') or bool(node.get('video_versions') or node.get('video_url'))
    if video:
        url=best(node.get('video_versions')) or node.get('video_url')
        kind='video'
    else:
        url=best(as_dict(node.get('image_versions2')).get('candidates')) or best(node.get('display_resources')) or node.get('display_url')
        kind='image'
    if not cdn(url):raise PublicError('missing_media')
    return {'url':url,'kind':kind}

def extract_node(node):
    if node.get('is_private') is True or as_dict(node.get('owner')).get('is_private') is True or as_dict(node.get('user')).get('is_private') is True:raise PublicError('access')
    side=as_dict(node.get('edge_sidecar_to_children'))
    carousel=node.get('carousel_media')
    if carousel is None and 'edges' in side:
        edges=side['edges']
        if not isinstance(edges,list) or not all(isinstance(e,dict) for e in edges):raise PublicError('missing_media')
        carousel=[e.get('node') for e in edges]
    is_album=carousel is not None or node.get('media_type')==8 or node.get('__typename') in ('GraphSidecar','XDTGraphSidecar') or node.get('product_type')=='carousel_container'
    if is_album:
        if not isinstance(carousel,list) or not carousel or len(carousel)>MAX_ITEMS or not all(isinstance(x,dict) for x in carousel):raise PublicError('missing_media')
        count=node.get('carousel_media_count') or side.get('count')
        if isinstance(count,int) and count!=len(carousel):raise PublicError('missing_media')
        items=[item(x) for x in carousel]
    else:items=[item(node)]
    owner=as_dict(node.get('owner')) or as_dict(node.get('user'))
    caption=node.get('caption')
    if isinstance(caption,dict):caption=caption.get('text')
    if not isinstance(caption,str):
        edges=as_dict(node.get('edge_media_to_caption')).get('edges')
        caption=as_dict(as_dict(edges[0]).get('node')).get('text') if isinstance(edges,list) and edges else None
    return {'username':owner.get('username'),'caption':caption if isinstance(caption,str) else None,'items':items,'album':is_album}

def matching_nodes(html,code):
    parser=Scripts();parser.feed(html)
    matches=[]
    for s in parser.values:
        s=s.strip()
        if not s.startswith(('{','[')):continue
        try:data=json.loads(s)
        except (ValueError,RecursionError):continue
        for node in objects(data):
            if node.get('shortcode')==code or node.get('code')==code:
                matches.append(node)
    return matches

def parse_page(html,code):
    matches=matching_nodes(html,code)
    # Prefer the album object, not a cover-only representation of that post.
    albums=[n for n in matches if 'carousel_media' in n or 'edge_sidecar_to_children' in n or n.get('media_type')==8 or n.get('product_type')=='carousel_container' or n.get('__typename') in ('GraphSidecar','XDTGraphSidecar')]
    candidates=albums or matches
    for node in candidates:
        if node.get('is_private') is True or as_dict(node.get('owner')).get('is_private') is True or as_dict(node.get('user')).get('is_private') is True:raise PublicError('access')
    for node in candidates:
        try:return extract_node(node)
        except PublicError as e:
            if str(e)=='access':raise
    raise PublicError('missing_media')

def parse_metadata(html,code):
    """Read attribution only from the exact matching public post, not related posts."""
    matches=matching_nodes(html,code)
    for node in matches:
        if node.get('is_private') is True or as_dict(node.get('owner')).get('is_private') is True or as_dict(node.get('user')).get('is_private') is True:
            raise PublicError('access')
    for node in matches:
        for owner in (as_dict(node.get('owner')),as_dict(node.get('user'))):
            username=owner.get('username')
            if isinstance(username,str) and username.strip():
                return {'username':username,'display_name':owner.get('full_name')}
    raise PublicError('missing_media')

def read_metadata(url):
    p=detect(url)
    if p.platform!='instagram' or p.kind not in {'post','video'}:raise PublicError('unsupported')
    with fetch(p.url,'text/html') as r:
        if r.headers.get_content_type()!='text/html':raise PublicError('missing_media')
        raw=r.read(MAX_HTML+1)
    if len(raw)>MAX_HTML:raise PublicError('missing_media')
    return parse_metadata(raw.decode('utf-8','replace'),urlsplit(p.url).path.strip('/').split('/')[-1])

def read_post(url):
    p=detect(url)
    if p.platform!='instagram' or p.kind not in {'post','video'}:raise PublicError('unsupported')
    with fetch(p.url,'text/html') as r:
        if r.headers.get_content_type()!='text/html':raise PublicError('missing_media')
        raw=r.read(MAX_HTML+1)
    if len(raw)>MAX_HTML:raise PublicError('missing_media')
    result=parse_page(raw.decode('utf-8','replace'),urlsplit(p.url).path.strip('/').split('/')[-1])
    if p.kind=='video' and (result['album'] or len(result['items'])!=1 or result['items'][0]['kind']!='video'):raise PublicError('missing_media')
    return result

def as_gallery(post):
    result=[]
    for media in post['items']:
        result.append([3,media['url'],{'username':post['username'],'caption':post['caption'],'extension':'jpg' if media['kind']=='image' else 'mp4'}])
    return result

def save(post,folder,max_bytes):
    total=0;deadline=time.monotonic()+1800
    for i,media in enumerate(post['items'],1):
        if not cdn(media['url']):raise PublicError('missing_media')
        with fetch(media['url'],'image/*,video/*') as r:
            mime=r.headers.get_content_type();ext=MIME.get(mime)
            if not ext or not mime.startswith(media['kind']+'/'):raise PublicError('missing_media')
            size=r.headers.get('Content-Length')
            if size and size.isdigit() and int(size)>max_bytes-total:raise PublicError('size')
            p=folder/f'{i:03d}{ext}'
            with p.open('wb') as f:
                while True:
                    if time.monotonic()>deadline:raise PublicError('network')
                    chunk=r.read(128*1024)
                    if not chunk:break
                    total+=len(chunk)
                    if total>max_bytes:raise PublicError('size')
                    f.write(chunk)
            if not p.stat().st_size:raise PublicError('missing_media')

def main():
    a=argparse.ArgumentParser();a.add_argument('--directory',type=Path);a.add_argument('--max-bytes',type=int,default=2*1024**3);a.add_argument('--json',action='store_true');a.add_argument('--metadata-only',action='store_true');a.add_argument('url');args=a.parse_args()
    try:
        if args.metadata_only:
            print(json.dumps(read_metadata(args.url),ensure_ascii=True));return 0
        post=read_post(args.url)
        if args.json:print(json.dumps(as_gallery(post),ensure_ascii=True))
        elif args.directory:save(post,args.directory,args.max_bytes)
        else:raise PublicError('unsupported')
        return 0
    except PublicError as e:
        print('ALLSAVE_PUBLIC_IG:'+str(e),file=sys.stderr);return 1
    except (OSError,ValueError,RecursionError):
        print('ALLSAVE_PUBLIC_IG:network',file=sys.stderr);return 1

if __name__=='__main__':sys.exit(main())
