from pathlib import Path
import subprocess, sys, tempfile, shutil, zipfile
from platforms import Post

MEDIA={'.jpg','.jpeg','.png','.webp','.gif','.avif','.mp4','.webm','.mkv','.mov','.m4v','.mp3','.m4a','.ogg'}
MAX_BYTES=200*1024*1024
MAX_FILES=30
class DownloadError(Exception): pass

def order(post):
    if post.kind=='video': return ('yt_dlp',)
    if post.kind=='photo': return ('gallery_dl',)
    return ('gallery_dl','yt_dlp') if post.platform in {'instagram','twitter'} else ('yt_dlp','gallery_dl')

def command(engine, post, folder):
    if engine=='yt_dlp':
        return [sys.executable,'-m','yt_dlp','--ignore-config','--no-playlist','--socket-timeout','15','--retries','1','--max-filesize','200M','--no-progress','--restrict-filenames','-o',str(folder/'%(id)s_%(autonumber)s.%(ext)s'),'--',post.url]
    return [sys.executable,'-m','gallery_dl','--config-ignore','--directory',str(folder),'--range','1-30','--',post.url]

def run(cmd):
    return subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=100, check=False).returncode

def download(post: Post, runner=run):
    root=Path(tempfile.mkdtemp(prefix='allsave-'))
    try:
        for engine in order(post):
            folder=root/engine; folder.mkdir()
            try: status=runner(command(engine,post,folder))
            except (subprocess.TimeoutExpired,OSError): continue
            if status: continue
            files=sorted(p for p in folder.rglob('*') if p.is_file() and not p.is_symlink() and p.suffix.lower() in MEDIA)
            if not files: continue
            if len(files)>MAX_FILES or sum(p.stat().st_size for p in files)>MAX_BYTES:
                raise DownloadError('Dosya boyutu veya adet sınırı aşıldı.')
            if len(files)==1:
                return root,files[0],f'{post.platform}{files[0].suffix.lower()}'
            bundle=root/'media.zip'
            with zipfile.ZipFile(bundle,'w',compression=zipfile.ZIP_STORED) as z:
                for i,p in enumerate(files,1): z.write(p,f'{i:02d}{p.suffix.lower()}')
            return root,bundle,f'{post.platform}.zip'
        raise DownloadError('Medya alınamadı. Gönderi erişilemez, izin gerektiriyor veya platformun indirme desteği değişmiş olabilir.')
    except BaseException:
        shutil.rmtree(root,ignore_errors=True)
        raise
