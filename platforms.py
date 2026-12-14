"""Accept individual post URLs only; never use loose substring matching."""
from dataclasses import dataclass
import re
from urllib.parse import urlsplit, urlunsplit, parse_qs, urlencode

@dataclass(frozen=True)
class Post:
    platform: str
    url: str
    kind: str

HOSTS = {
    'instagram': {'instagram.com','www.instagram.com','m.instagram.com'},
    'tiktok': {'tiktok.com','www.tiktok.com','m.tiktok.com','vm.tiktok.com','vt.tiktok.com'},
    'twitter': {'x.com','www.x.com','twitter.com','www.twitter.com','mobile.twitter.com'},
    'facebook': {'facebook.com','www.facebook.com','m.facebook.com','web.facebook.com','fb.watch','fb.com','www.fb.com'},
}

def detect(raw: str) -> Post:
    raw = raw.strip()
    if not raw or len(raw) > 2048 or any(c.isspace() or ord(c)<32 for c in raw) or '\\' in raw:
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
    if platform == 'instagram':
        m = re.fullmatch(r'/(p|reel|reels|tv)/[A-Za-z0-9_-]+', path)
        if m: kind = 'video' if m[1] != 'p' else 'post'
        elif re.fullmatch(r'/share/(?:reel/|p/)?[A-Za-z0-9_-]+',path): kind='short'
    elif platform == 'tiktok':
        m = re.fullmatch(r'/@[A-Za-z0-9_.-]+/(video|photo)/\d+', path)
        if m: kind = 'photo' if m[1]=='photo' else 'video'
        elif (host in {'vm.tiktok.com','vt.tiktok.com'} and re.fullmatch(r'/[A-Za-z0-9_-]+',path)) or re.fullmatch(r'/t/[A-Za-z0-9_-]+',path): kind='short'
    elif platform == 'twitter':
        if re.fullmatch(r'/(?:[A-Za-z0-9_]+/status|i/web/status|i/status)/\d+(?:/(?:photo|video)/\d+)?',path):
            path = re.sub(r'/(?:photo|video)/\d+$','',path); kind='post'
    elif platform == 'facebook':
        if host=='fb.watch' and re.fullmatch(r'/[A-Za-z0-9_-]+',path): kind='short'
        elif re.fullmatch(r'/reels?/\d+|/(?:[A-Za-z0-9_.-]+/)?videos/\d+',path): kind='video'
        elif re.fullmatch(r'/share/(?:[rvp]/)?[A-Za-z0-9_-]+',path): kind='short'
        elif re.fullmatch(r'/(?:[A-Za-z0-9_.-]+/)?posts/[A-Za-z0-9_-]+',path) or re.fullmatch(r'/groups/[A-Za-z0-9_.-]+/posts/[A-Za-z0-9_-]+',path): kind='post'
        elif path in ('/watch','/video.php','/photo.php','/photo','/permalink.php','/story.php'):
            for key in ('v','fbid','story_fbid','id'):
                val=query.get(key, [''])[0]
                if re.fullmatch(r'[A-Za-z0-9_-]+',val): kept[key]=val
            if path in ('/watch','/video.php') and 'v' in kept: kind='video'
            elif path in ('/photo.php','/photo') and 'fbid' in kept: kind='photo'
            elif path in ('/permalink.php','/story.php') and 'story_fbid' in kept: kind='post'
    if not kind: raise ValueError('Tek bir gönderi, video veya desteklenen kısa paylaşım linki gir. Profil ve hikâye adresleri bu sürümde yok.')
    return Post(platform, urlunsplit(('https',host,path,urlencode(kept),'')),kind)
