"""Accept individual post URLs only; never use loose substring matching."""
from dataclasses import dataclass
import re
from urllib.parse import urlsplit, urlunsplit, parse_qs, urlencode

@dataclass(frozen=True)
class Post:
    platform: str
    url: str
    kind: str
    username: str | None = None
    video_index: int | None = None

    def media_url(self, video_only=False):
        # Keep the canonical post URL for metadata and "all", but don't drop a
        # user's explicit /video/N choice when requesting a single X video.
        if video_only and self.platform == "twitter" and self.video_index:
            return f"{self.url}/video/{self.video_index}"
        return self.url

HOSTS = {
    'youtube': {'youtube.com','www.youtube.com','m.youtube.com','music.youtube.com','youtu.be'},
    'instagram': {'instagram.com','www.instagram.com','m.instagram.com'},
    'tiktok': {'tiktok.com','www.tiktok.com','m.tiktok.com','vm.tiktok.com','vt.tiktok.com'},
    'twitter': {'x.com','www.x.com','twitter.com','www.twitter.com','mobile.twitter.com'},
    'facebook': {'facebook.com','www.facebook.com','m.facebook.com','web.facebook.com','fb.watch','fb.com','www.fb.com'},
}

def detect(raw: str) -> Post:
    raw = raw.strip()
    if not raw or len(raw) > 2048 or raw.count('://') > 1 or any(c.isspace() or ord(c)<32 for c in raw) or '\\' in raw:
        raise ValueError('Geçerli bir gönderi linki gir.')
    if '://' not in raw: raw = 'https://' + raw
    try:
        u = urlsplit(raw)
        host = (u.hostname or '').lower()
        if u.scheme not in ('https','http') or u.username is not None or u.password is not None or u.port is not None or u.netloc.lower() != host:
            raise ValueError()
    except ValueError:
        raise ValueError('Geçersiz adres.') from None
    platform = next((k for k,v in HOSTS.items() if host in v), None)
    if not platform: raise ValueError('Bu platform desteklenmiyor.')
    path = u.path.rstrip('/')
    query = parse_qs(u.query)
    kept = {}
    kind = None
    username = None
    video_index = None
    if platform == 'youtube':
        video_id=None
        if host=='youtu.be':
            video_id=path.lstrip('/')
        elif path=='/watch':
            ids=query.get('v',[])
            if len(ids)==1: video_id=ids[0]
        else:
            match=re.fullmatch(r'/(?:shorts|embed|live)/([A-Za-z0-9_-]{11})',path)
            if match: video_id=match[1]
        if video_id and re.fullmatch(r'[A-Za-z0-9_-]{11}',video_id):
            return Post('youtube',urlunsplit(('https','www.youtube.com','/watch',urlencode({'v':video_id}),'')),'video')
    elif platform == 'instagram':
        host='www.instagram.com'
        m = re.fullmatch(r'/(?:(?!share/)[A-Za-z0-9_.]+/)?(p|reel|reels|tv)/([A-Za-z0-9_-]+)', path)
        if m:
            if path.count('/') == 3:
                username = path.split('/')[1]
            kind = 'video' if m[1] != 'p' else 'post'
            path='/'+('reel' if m[1]=='reels' else m[1])+'/'+m[2]+'/'
        elif re.fullmatch(r'/share/(?:reel/|p/)?[A-Za-z0-9_-]+',path):
            kind='short';path+='/'
    elif platform == 'tiktok':
        m = re.fullmatch(r'/@[A-Za-z0-9_.-]+/(video|photo)/\d+', path)
        if m: kind = 'photo' if m[1]=='photo' else 'video'
        elif (host in {'vm.tiktok.com','vt.tiktok.com'} and re.fullmatch(r'/[A-Za-z0-9_-]+',path)) or re.fullmatch(r'/t/[A-Za-z0-9_-]+',path): kind='short'
    elif platform == 'twitter':
        if re.fullmatch(r'/(?:[A-Za-z0-9_]+/status|i/web/status|i/status)/\d+(?:/(?:photo|video)/\d+)?',path):
            selected = re.search(r'/video/(\d+)$',path)
            if selected:
                video_index=int(selected[1])
                if not 1 <= video_index <= 30:
                    raise ValueError('Geçersiz video sırası.')
            path = re.sub(r'/(?:photo|video)/\d+$','',path); kind='post'
    elif platform == 'facebook':
        if host=='fb.watch' and re.fullmatch(r'/[A-Za-z0-9_-]+',path): kind='short'
        elif re.fullmatch(r'/reels?/\d+|/(?:[A-Za-z0-9_.-]+/)?videos/\d+',path): kind='video'
        elif re.fullmatch(r'/share/(?:[rvp]/)?[A-Za-z0-9_-]+',path): kind='short'
        elif re.fullmatch(r'/(?:[A-Za-z0-9_.-]+/)?posts/[A-Za-z0-9_-]+',path) or re.fullmatch(r'/groups/[A-Za-z0-9_.-]+/posts/[A-Za-z0-9_-]+',path): kind='post'
        elif path in ('/watch','/video.php','/photo.php','/photo','/permalink.php','/story.php'):
            for key in ('v','fbid','story_fbid','id'):
                val=query.get(key, [''])[0]
                if len(query.get(key,[])) == 1 and re.fullmatch(r'[0-9]+' if key=='v' else r'[A-Za-z0-9_-]+',val): kept[key]=val
            if path in ('/watch','/video.php') and 'v' in kept: kind='video'
            elif path in ('/photo.php','/photo') and 'fbid' in kept: kind='photo'
            elif path in ('/permalink.php','/story.php') and 'story_fbid' in kept: kind='post'
    if not kind: raise ValueError('Tek bir gönderi, video veya desteklenen kısa paylaşım linki gir. Profil ve hikâye adresleri bu sürümde yok.')
    return Post(platform, urlunsplit(('https',host,path,urlencode(kept),'')),kind,username,video_index)
