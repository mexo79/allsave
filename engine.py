from pathlib import Path
import subprocess, sys, tempfile, shutil, zipfile, logging, re, os
from dataclasses import dataclass
from platforms import Post

IMAGES={'.jpg','.jpeg','.png','.webp','.gif','.avif'}
VIDEOS={'.mp4','.webm','.mkv','.mov','.m4v'}
MEDIA=IMAGES|VIDEOS|{'.mp3','.m4a','.ogg'}
def env_int(name,default,low,high):
    try: return min(high,max(low,int(os.environ.get(name,default))))
    except (TypeError,ValueError): return default

MAX_MIB=env_int('ALLSAVE_MAX_MB',2048,1,16384)
MAX_BYTES=MAX_MIB*1024*1024
TIMEOUT_SECONDS=env_int('ALLSAVE_TIMEOUT_SECONDS',1800,100,7200)
MAX_FILES=30
logger=logging.getLogger('allsave')

class DownloadError(Exception): pass

class EngineFailure(Exception):
    def __init__(self, reason):
        self.reason=reason
        super().__init__(reason)

def classify_error(message):
    s=message.casefold()
    m=re.search(r'allsave_public_ig:(access|rate_limit|unavailable|redirect|missing_media|network|size|unsupported)\b',s)
    if m:return m[1]
    if re.search(r'\b429\b',s) or any(x in s for x in ('too many requests','rate limit','rate-limit','please wait a few minutes')): return 'rate_limit'
    if any(x in s for x in ('redirect to login','accounts/login','login required','login is required','requires login','log in to','sign in to','authentication required','private account','private content','cookies required')): return 'access'
    if re.search(r'\b(?:401|403)\b',s) or any(x in s for x in ('unauthorized','forbidden','access denied')): return 'access'
    if any(x in s for x in ('proxyerror','proxy error','unable to connect to proxy','cannot connect to proxy','proxy connection failed')): return 'proxy'
    if any(x in s for x in ('connection timed out','network is unreachable','temporary failure in name resolution','getaddrinfo failed','connection refused','winerror 10061','read timed out','failed to establish a new connection')): return 'network'
    if any(x in s for x in ('no module named','unrecognized arguments','unknown option')): return 'installation'
    if 'requested format is not available' in s or 'no video formats found' in s: return 'format'
    if 'does not pass filter' in s or 'does not match filter' in s: return 'filter'
    if 'filesize is larger' in s or 'max-filesize' in s: return 'size'
    if re.search(r'\b404\b',s) or any(x in s for x in ('not found','unavailable','does not exist','deleted')): return 'unavailable'
    return 'unknown'

ERROR_MESSAGES={
    'rate_limit':'Platform geçici istek sınırı uyguluyor (429). Bir süre sonra tekrar dene.',
    'access':'Platform gönderiye anonim erişim vermiyor veya giriş istiyor. Uygulama erişim kısıtlarını aşmaz. İzinli ve erişilebilir bir gönderi dene.',
    'unavailable':'Gönderi bulunamadı veya artık erişilebilir değil.',
    'redirect':'Instagram herkese açık gönderi adresini başka bir sayfaya yönlendirdi. Erişim sağlanamadı.',
    'missing_media':'Instagram herkese açık sayfada tam medya listesini sunmadı. Albüm eksik indirilmeyecek.',
    'proxy':'AllSave ağ aracısına (proxy) bağlanamadı. Bu oturumda indirme başlamadı. Yerel videoları düzenleyebilirsin.',
    'network':'AllSave platforma bağlanamadı. Biraz sonra tekrar dene.',
    'stalled':'Aktarım ilerlemediği için işlem durduruldu. Tekrar deneyebilirsin.',
    'size':'Dosya boyutu sınırı aşıldı.',
    'format':'Gönderide kullanılabilir video akışı bulunamadı.',
    'filter':'Video süre veya canlı yayın koşullarına uymuyor.',
    'installation':'İndirme motoru eksik veya uyumsuz. update-engines.bat dosyasını çalıştır.',
}

@dataclass(frozen=True)
class Options:
    mode: str='all'
    quality: str='best'
    def __post_init__(self):
        if self.mode not in {'all','video','mp3'} or self.quality not in {'best','2160','1440','1080','720','480','360'}:
            raise ValueError('Geçersiz indirme seçeneği.')
        if self.mode!='video' and self.quality!='best':
            raise ValueError('Kalite seçimi yalnızca video modunda kullanılabilir.')

def has_ffmpeg():
    return bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))

def order(post, options=Options(), video_fallback=False):
    # Creator imports should reuse the X public media engine that powers
    # standard downloads. Only explicitly requested Best/video jobs opt in.
    if video_fallback and post.platform=='twitter' and options==Options('video','best'):
        return ('gallery_dl','yt_dlp')
    # Automatic Video / Best must retain the working public Reel fallback.
    if post.platform=='instagram' and post.kind=='video' and '/reel/' in post.url and options.mode=='video' and options.quality=='best':
        return ('yt_dlp','public_ig')
    if post.platform=='youtube' or options.mode!='all': return ('yt_dlp',)
    if post.platform=='instagram' and post.kind=='video':
        return ('yt_dlp','public_ig') if '/reel/' in post.url else ('yt_dlp','gallery_dl')
    if post.platform=='instagram' and post.kind=='short' and '/share/reel/' in post.url: return ('yt_dlp',)
    if post.kind=='video': return ('yt_dlp','gallery_dl')
    # A /p/ URL may be a mixed carousel. A video-only fallback can silently omit photos.
    if post.platform=='instagram' and post.kind=='post': return ('public_ig',)
    if post.platform=='instagram' and post.kind=='short': return ('gallery_dl',)
    if post.kind=='photo': return ('gallery_dl',)
    return ('gallery_dl','yt_dlp') if post.platform in {'instagram','twitter'} else ('yt_dlp','gallery_dl')

def gallery_options(post, preview=False):
    # Keep site lookup short. A partial media transfer can still be retried.
    args = ['--config-ignore','--retries','0','--http-timeout','5' if preview else '8']
    if not preview:
        args += ['-o','downloader.http.retries=1','-o','downloader.http.timeout=15']
    if post.platform == 'twitter':
        args += ['-o','extractor.twitter.retries-api=0','-o','extractor.twitter.ratelimit=abort']
    return args

def command(engine, post, folder, options=Options(), ffmpeg=None):
    if ffmpeg is None: ffmpeg=has_ffmpeg()
    if engine=='public_ig':
        return [sys.executable,'-m','public_ig','--directory',str(folder),'--max-bytes',str(MAX_BYTES),'--',post.url]
    if engine=='yt_dlp':
        args=[sys.executable,'-m','yt_dlp','--ignore-config','--no-playlist','--socket-timeout','10','--extractor-retries','0','--retries','1','--fragment-retries','1','--concurrent-fragments','4','--max-filesize',str(MAX_BYTES),'--no-progress','--restrict-filenames','-o',str(folder/'%(id)s_%(autonumber)s.%(ext)s')]
        if post.platform=='youtube': args+=['--match-filter','live_status != is_live & live_status != is_upcoming']
        if options.mode=='mp3':
            args+=['-f','ba/b','-x','--audio-format','mp3','--audio-quality','0']
        elif options.mode=='video':
            cap='' if options.quality=='best' else '[height<='+options.quality+']'
            # A silent clip has no combined stream or audio track.
            fmt=('bv'+cap+'+ba/' if ffmpeg else '')+'b'+cap+'/bv'+cap
            args+=['-f',fmt]
        elif not ffmpeg:
            args+=['-f','b/bv']
        return args+['--',post.media_url(options.mode=='video')]
    selected = str(post.video_index) if options.mode=='video' and post.video_index else '1-30'
    args=[sys.executable,'-m','gallery_dl',*gallery_options(post),'--directory',str(folder),'--range',selected]
    if post.platform=='twitter' and options.mode=='video':
        args+=['-o','extractor.twitter.videos=true']
    if post.platform=='instagram':
        args+=['-o','extractor.instagram.order-files=asc','-o','extractor.instagram.videos=merged','-o','extractor.instagram.max-posts=1','-f','{num:03d}_{media_id}.{extension}']
    return args+['--',post.url]

def engine_result(cmd, status, diagnostic):
    # gallery-dl can report a proxy failure as a warning with a zero status.
    gallery = cmd[2]=='gallery_dl'
    reason = classify_error(diagnostic)
    if status or (gallery and (reason in {'proxy','rate_limit'} or re.search(r'\[error\]', diagnostic, re.I))):
        if reason!='unknown':
            raise EngineFailure(reason)
        return status or 1
    return status

def run(cmd):
    # Classify the diagnostic without returning/logging raw URLs or tokens.
    with tempfile.TemporaryFile() as errors:
        status=subprocess.run(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=errors,timeout=TIMEOUT_SECONDS,check=False).returncode
        errors.seek(0,2)
        errors.seek(max(0,errors.tell()-65536))
        diagnostic=errors.read().decode('utf-8',errors='replace')
        # yt-dlp often writes nonfatal warnings to stderr even after a successful download.
        # gallery-dl can return zero on a logged extractor error.
        return engine_result(cmd,status,diagnostic)

def natural_key(path):
    return tuple((0,int(x)) if x.isdigit() else (1,x.casefold()) for x in re.split(r'(\d+)',str(path)))

def collect(post: Post, runner=run, options=Options(), video_fallback=False):
    ffmpeg=has_ffmpeg()
    if options.mode=='mp3' and not ffmpeg:
        raise DownloadError('MP3 için FFmpeg ve FFprobe kurulmalı ve PATH üzerinden erişilebilir olmalı.')
    if post.kind=='photo' and options.mode!='all':
        raise DownloadError('Bu fotoğraf gönderisi için Tüm medya seçeneğini kullan.')
    allowed=MEDIA if options.mode=='all' else (VIDEOS if options.mode=='video' else {'.mp3'})
    if post.platform=='instagram' and (post.kind=='video' or '/share/reel/' in post.url) and options.mode=='all': allowed=VIDEOS
    root=Path(tempfile.mkdtemp(prefix='allsave-'))
    try:
        timed_out=False
        failures=[]
        for engine in order(post,options,video_fallback):
            folder=root/engine; folder.mkdir()
            try: status=runner(command(engine,post,folder,options,ffmpeg))
            except subprocess.TimeoutExpired:
                timed_out=True
                logger.warning('%s timed out for %s',engine,post.platform)
                continue
            except EngineFailure as e:
                failures.append(e.reason)
                logger.info('%s returned %s for %s',engine,e.reason,post.platform)
                if e.reason in {'access','rate_limit','size','proxy','network','stalled'}: break
                continue
            except OSError:
                failures.append('installation')
                logger.warning('%s could not start',engine)
                continue
            if status:
                logger.info('%s returned %s for %s',engine,status,post.platform)
                continue
            files=sorted((p for p in folder.rglob('*') if p.is_file() and not p.is_symlink() and p.suffix.lower() in allowed and p.stat().st_size>0),key=natural_key)
            if not files: continue
            if len(files)>MAX_FILES or sum(p.stat().st_size for p in files)>MAX_BYTES:
                raise DownloadError(f'Çıktı sınırı aşıldı: {MAX_MIB} MiB veya {MAX_FILES} dosya.')
            return root,files
        for reason in ('rate_limit','access','proxy','stalled','unavailable','installation','redirect','missing_media','network','size','format','filter'):
            if reason in failures: raise DownloadError(ERROR_MESSAGES[reason])
        if timed_out:
            raise DownloadError('İndirme zaman aşımına uğradı. Daha sonra tekrar dene.')
        if post.platform=='instagram' and post.kind in {'post','short'} and options.mode=='all':
            raise DownloadError('Instagram fotoğraf/albüm motoru dosya bulamadı. update-engines.bat ile motoru güncelle ve tekrar dene. Gönderi yalnızca video ise Video modunu deneyebilirsin.')
        raise DownloadError('Medya alınamadı. Gönderi erişilemez, seçilen kalite mevcut değil, boyut sınırı aşılmış veya platform desteği değişmiş olabilir.')
    except BaseException:
        shutil.rmtree(root,ignore_errors=True)
        raise

def download(post: Post, runner=run, options=Options()):
    """Legacy API. New web UI uses collect and separate file links instead."""
    root,files=collect(post,runner,options)
    try:
        if len(files)==1:
            return root,files[0],f'{post.platform}{files[0].suffix.lower()}'
        bundle=root/'media.zip'
        with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_STORED) as z:
            for i,p in enumerate(files,1): z.write(p,f'{i:02d}{p.suffix.lower()}')
        return root,bundle,f'{post.platform}.zip'
    except BaseException:
        shutil.rmtree(root,ignore_errors=True)
        raise

