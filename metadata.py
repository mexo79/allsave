"""Best-effort metadata, without downloading the media or requesting credentials."""
import json
import re
import subprocess
import sys
from urllib.parse import urlsplit
from platforms import Post, detect
from engine import EngineFailure, classify_error, gallery_options

LABELS={'youtube':'youtube','instagram':'instagram','tiktok':'tiktok','twitter':'twitter','facebook':'facebook'}
HANDLE=re.compile(r'[A-Za-z0-9_.]{1,100}')
IMAGE_EXT={'jpg','jpeg','png','webp','avif','gif'}

def handle(value):
    if not isinstance(value,str): return None
    value=value.strip().removeprefix('@')
    if not HANDLE.fullmatch(value) or value.isdigit(): return None
    return value

def from_url(post):
    if post.platform == 'instagram' and post.username:
        return handle(post.username)
    parts=urlsplit(post.url).path.strip('/').split('/')
    if post.platform=='tiktok' and parts[0].startswith('@') and post.kind!='short':
        return handle(parts[0])
    if post.platform=='twitter' and len(parts)>=3 and parts[1]=='status' and parts[0].lower()!='i':
        return handle(parts[0])
    return None

def safe_image(value):
    if not isinstance(value,str) or len(value)>8192: return None
    try:
        u=urlsplit(value)
        host=u.hostname or ''
        # The browser requests this directly; no server-side thumbnail proxy.
        # Limit remote images to known platform CDNs, HTTPS and default port.
        suffixes=('ytimg.com','cdninstagram.com','fbcdn.net','twimg.com','tiktokcdn.com','tiktokcdn-us.com','tiktokcdn-eu.com','tiktokv.com','tiktokv.us','byteoversea.com','ibytedtos.com')
        if u.scheme=='https' and not u.username and not u.password and u.port in (None,443) and any(host==s or host.endswith('.'+s) for s in suffixes):
            return value
    except ValueError: pass
    return None

def string(*values):
    return next((v[:30000] for v in values if isinstance(v,str) and v.strip()),None)

def record(post):
    return {'platform':post.platform,'url':post.url,'kind':post.kind,'username':from_url(post),'username_source':'url' if from_url(post) else None,'display_name':None,'description':None,'thumbnail':None,'images':[],'title':None,'via':None,'metadata_available':False}

def author_dict(value): return value if isinstance(value,dict) else {}

def normalize_yt(post,data):
    if not isinstance(data,dict): return record(post)
    result=record(post)
    entries=data.get('entries')
    entry=next((x for x in entries if isinstance(x,dict)),{}) if isinstance(entries,list) else {}
    # A display name or a numeric uploader ID is not necessarily a handle.
    for item in (data,entry):
        uid=(handle(item.get('uploader_id')) if isinstance(item.get('uploader_id'),str) and item['uploader_id'].startswith('@') else None) if post.platform=='youtube' else (handle(item.get('uploader_id')) or handle(item.get('channel_id')))
        if post.platform=='instagram':
            uid=handle(item.get('username')) or handle(item.get('uploader_id')) or handle(item.get('channel_id'))
        if not uid:
            for key in ('uploader_url','channel_url'):
                value=item.get(key)
                if not isinstance(value,str): continue
                try:
                    u=urlsplit(value); p=u.path.strip('/').split('/')
                    allowed={'youtube':('youtube.com',),'instagram':('instagram.com',),'twitter':('twitter.com','x.com'),'tiktok':('tiktok.com',),'facebook':('facebook.com',)}[post.platform]
                    if any(u.hostname==h or (u.hostname or '').endswith('.'+h) for h in allowed) and len(p)==1 and p[0] not in {'profile.php','i','home','watch','accounts','explore','reels','reel','p','share','tv','stories'} and (post.platform!='youtube' or p[0].startswith('@')):
                        uid=handle(p[0])
                except ValueError: pass
                if uid: break
        if uid:
            result.update(username=uid,username_source='metadata'); break
    result['display_name']=string(data.get('uploader'),data.get('channel'),entry.get('uploader'))
    result['description']=string(data.get('description'),entry.get('description'))
    result['title']=string(data.get('title'),entry.get('title'))
    result['thumbnail']=safe_image(data.get('thumbnail')) or safe_image(entry.get('thumbnail'))
    result['metadata_available']=bool(result['description'] or result['thumbnail'] or result['title'] or result['username_source']=='metadata' or result['display_name'])
    return result

def normalize_gallery(post,data):
    result=record(post)
    if not isinstance(data,list): return result
    for message in data:
        if not isinstance(message,list) or not message or message[0] not in (2,3): continue
        # gallery-dl JSON represents Directory/Url messages as [type, ..., metadata].
        info=message[-1] if isinstance(message[-1],dict) else {}
        author=author_dict(info.get('author')); user=author_dict(info.get('user')); owner=author_dict(info.get('owner'))
        candidates=(author.get('username'),author.get('screen_name'),author.get('unique_id'),author.get('uniqueId'),author.get('name') if post.platform=='twitter' and author.get('nick') else None,owner.get('username'),info.get('username'),info.get('screen_name'),user.get('username'),user.get('screen_name'),user.get('unique_id'),user.get('uniqueId'))
        if result['username_source']!='metadata':
            uid=next((h for v in candidates if (h:=handle(v))),None)
            if uid: result.update(username=uid,username_source='metadata')
        result['display_name']=result['display_name'] or string(author.get('nick'),author.get('display_name'),author.get('nickname'),owner.get('full_name'),user.get('full_name'),user.get('name'),info.get('uploader'))
        result['description']=result['description'] or string(info.get('description'),info.get('caption'),info.get('content'),info.get('text'),info.get('desc'),author_dict(info.get('caption')).get('text'))
        result['title']=result['title'] or string(info.get('title'))
        result['thumbnail']=result['thumbnail'] or safe_image(info.get('display_url')) or safe_image(info.get('thumbnail')) or safe_image(info.get('cover'))
        media_url=message[1] if len(message)>2 else None
        extension=str(info.get('extension','')).lower().lstrip('.')
        img=safe_image(media_url) if message[0]==3 and extension in IMAGE_EXT else None
        if img and img not in result['images'] and len(result['images'])<30: result['images'].append(img)
    if not result['thumbnail'] and result['images']: result['thumbnail']=result['images'][0]
    result['metadata_available']=bool(result['description'] or result['thumbnail'] or result['title'] or result['username_source']=='metadata' or result['display_name'])
    return result

def fetch_json(cmd):
    try:
        proc=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=7,check=False)
        reason=classify_error(proc.stderr[-65536:].decode('utf-8',errors='replace'))
        if reason in {'proxy','rate_limit','access','network'} and (proc.returncode or cmd[2]=='gallery_dl'):
            raise EngineFailure(reason)
        if proc.returncode or len(proc.stdout)>8*1024*1024: return None
        return json.loads(proc.stdout.decode('utf-8-sig'))
    except (OSError, subprocess.TimeoutExpired, ValueError): return None

def inspect_post(post:Post, runner=fetch_json):
    result=record(post)
    yt=[sys.executable,'-m','yt_dlp','--ignore-config','--skip-download','--dump-single-json','--no-playlist','--socket-timeout','5','--extractor-retries','0','--retries','0','--',post.url]
    gal=[sys.executable,'-m','gallery_dl',*gallery_options(post,preview=True),'-j','--range','1-30','--',post.url]
    engines=[(gal,normalize_gallery),(yt,normalize_yt)] if post.platform in {'instagram','twitter'} or post.kind=='photo' else [(yt,normalize_yt),(gal,normalize_gallery)]
    if post.platform=='youtube': engines=[(yt,normalize_yt)]
    if post.platform=='instagram' and post.kind in {'post','short'}:
        gal=gal[:-2]+['-o','extractor.instagram.order-files=asc','-o','extractor.instagram.videos=merged','-o','extractor.instagram.max-posts=1']+gal[-2:]
        engines=[(gal,normalize_gallery)]
    if post.platform=='instagram' and post.kind=='post':
        engines=[([sys.executable,'-m','public_ig','--json','--',post.url],normalize_gallery)]
    if post.platform=='instagram' and post.kind=='video': engines=[(yt,normalize_yt)]
    if post.platform=='instagram' and post.kind=='short' and '/share/reel/' in post.url: engines=[(yt,normalize_yt)]
    resolved=post
    stopped=False
    for cmd,normalize in engines:
        try:
            data=runner(cmd)
        except EngineFailure:
            stopped=True
            break
        if post.platform=='instagram' and post.kind=='short' and isinstance(data,dict):
            try:
                candidate=detect(data.get('webpage_url') or '')
                if candidate.platform=='instagram' and candidate.kind=='video':resolved=candidate
            except (ValueError,TypeError,AttributeError):pass
        parsed=normalize(post,data)
        for key in ('display_name','description','thumbnail','title'):
            if not result[key] and parsed[key]:result[key]=parsed[key]
        if parsed['images']: result['images']=parsed['images']
        if result['username_source']!='metadata' and parsed['username_source']=='metadata':
            result.update(username=parsed['username'],username_source='metadata')
        result['metadata_available'] |= parsed['metadata_available']
        if result['username_source']=='metadata' and result['description'] and result['thumbnail']:break
    # A successful video preview may contain only a display name. Read the
    # matching public post's attribution without fetching media again.
    if not stopped and post.platform=='instagram' and resolved.kind=='video' and result['metadata_available'] and result['username_source']!='metadata':
        try:
            extra=runner([sys.executable,'-m','public_ig','--metadata-only','--',resolved.url])
        except EngineFailure:
            extra=None
        if isinstance(extra,dict):
            uid=handle(extra.get('username'))
            if uid:
                result.update(username=uid,username_source='metadata')
                result['display_name']=result['display_name'] or string(extra.get('display_name'))
    if result['username']:
        result['via']='cr : @'+result['username']+' ('+LABELS[post.platform]+' user)'
    return result
