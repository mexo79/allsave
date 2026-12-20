"""Short-lived local file sessions, with no user-supplied filesystem paths."""
from dataclasses import dataclass
from pathlib import Path
import secrets, threading, time, shutil

from anyio import CancelScope
from fastapi.responses import FileResponse

from engine import IMAGES, VIDEOS

class ManagedFileResponse(FileResponse):
    """Release the file even on invalid Range requests and interrupted streams."""
    async def __call__(self, scope, receive, send):
        cleanup, self.background = self.background, None
        try:
            await super().__call__(scope, receive, send)
        finally:
            if cleanup:
                with CancelScope(shield=True):
                    await cleanup()


TTL=15*60
MAX_SESSIONS=3

@dataclass
class Session:
    root: Path
    files: tuple
    names: tuple
    expires: float
    active: int=0
    closing: bool=False
    timer: threading.Timer | None=None

class PreparedStore:
    def __init__(self):
        self.lock=threading.RLock()
        self.sessions={}
    def _remove(self,key):
        s=self.sessions.get(key)
        if not s: return
        s.closing=True
        if s.timer: s.timer.cancel()
        if not s.active:
            del self.sessions[key]
            shutil.rmtree(s.root,ignore_errors=True)
    def discard(self,key):
        with self.lock: self._remove(key)
    def add(self,root,files,platform):
        with self.lock:
            for key,s in list(self.sessions.items()):
                if s.expires<=time.monotonic(): self._remove(key)
            if len(self.sessions)>=MAX_SESSIONS: raise RuntimeError('Hazırlanan dosya sınırına ulaşıldı. Önce mevcut dosyaları kapat.')
            key=secrets.token_urlsafe(24)
            names=tuple(f'{platform}_{i:02d}{p.suffix.lower()}' for i,p in enumerate(files,1))
            items=[]
            for i,(p,name) in enumerate(zip(files,names),1):
                kind='image' if p.suffix.lower() in IMAGES else 'video' if p.suffix.lower() in VIDEOS else 'audio'
                items.append({'id':i,'name':name,'kind':kind,'size':p.stat().st_size,'download_url':f'/api/prepared/{key}/{i}','preview_url':f'/api/prepared/{key}/{i}?preview=true' if kind=='image' or p.suffix.lower() in {'.mp4','.mov','.webm','.m4v'} else None})
            timer=threading.Timer(TTL,self.discard,args=(key,))
            timer.daemon=True
            self.sessions[key]=Session(root,tuple(files),names,time.monotonic()+TTL,timer=timer)
            try:
                timer.start()
            except BaseException:
                del self.sessions[key]
                raise
            return {'token':key,'items':items,'expires_in':TTL}
    def acquire(self,key,index):
        with self.lock:
            s=self.sessions.get(key)
            if not s or s.closing: return None
            if s.expires<=time.monotonic():
                self._remove(key);return None
            if not 1<=index<=len(s.files): return None
            s.active+=1
            return s.files[index-1],s.names[index-1]
    def release(self,key):
        with self.lock:
            s=self.sessions.get(key)
            if s:
                s.active=max(0,s.active-1)
                if s.closing or s.expires<=time.monotonic(): self._remove(key)
    def close(self):
        with self.lock:
            for key in list(self.sessions): self._remove(key)
