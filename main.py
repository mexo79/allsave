from pathlib import Path
import shutil, threading
from typing import Literal
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel, Field
from platforms import detect
from metadata import inspect_post
from engine import download, collect, DownloadError, Options, has_ffmpeg, IMAGES, MAX_MIB, TIMEOUT_SECONDS
from prepared import PreparedStore

app=FastAPI(title='AllSave local prototype',docs_url=None,redoc_url=None,openapi_url=None)
slot=threading.BoundedSemaphore(1)
preview_slot=threading.BoundedSemaphore(2)
instagram_lock=threading.Lock()
prepared=PreparedStore()
class Link(BaseModel):
    url: str = Field(max_length=2048)
class Download(Link):
    authorized: bool = False
    mode: Literal['all','video','mp3'] = 'all'
    quality: Literal['best','2160','1440','1080','720','480','360'] = 'best'

@app.middleware('http')
async def local_only(request: Request, call_next):
    from starlette.responses import JSONResponse
    if request.headers.get('host') not in {'127.0.0.1:8765','localhost:8765','testserver'}:
        return JSONResponse({'detail':'Yalnızca yerel kullanım.'},status_code=403)
    origin=request.headers.get('origin')
    if origin and origin not in {'http://127.0.0.1:8765','http://localhost:8765'}:
        return JSONResponse({'detail':'İstek kaynağı reddedildi.'},status_code=403)
    return await call_next(request)

def parse(url):
    try: return detect(url)
    except ValueError as e: raise HTTPException(400,str(e)) from e

@app.get('/')
def index(): return FileResponse(Path(__file__).parent/'static'/'index.html')

@app.get('/api/health')
def health():
    return {'version':'0.6','ffmpeg':has_ffmpeg(),'deno':bool(shutil.which('deno')),'max_mib':MAX_MIB,'timeout_seconds':TIMEOUT_SECONDS,'local_only':True}

@app.post('/api/detect')
def identify(body:Link):
    post=parse(body.url)
    return {'platform':post.platform,'kind':post.kind,'url':post.url}

@app.post('/api/preview')
def preview(body:Link):
    post=parse(body.url)
    if not preview_slot.acquire(blocking=False): raise HTTPException(429,'Ön izleme işlemleri yoğun; tekrar dene.')
    try:
        if post.platform=='instagram':
            with instagram_lock: return inspect_post(post)
        return inspect_post(post)
    finally: preview_slot.release()

@app.post('/api/prepare')
def prepare(body:Download):
    if not body.authorized: raise HTTPException(400,'İndirme iznini doğrula.')
    post=parse(body.url)
    try: options=Options(body.mode,body.quality)
    except ValueError as e: raise HTTPException(400,str(e)) from e
    if not slot.acquire(blocking=False): raise HTTPException(429,'Başka bir indirme sürüyor.')
    root=None
    try:
        if post.platform=='instagram':
            with instagram_lock: root,files=collect(post,options=options)
        else: root,files=collect(post,options=options)
        result=prepared.add(root,files,post.platform)
        root=None
        return result
    except DownloadError as e: raise HTTPException(422,str(e)) from e
    except RuntimeError as e: raise HTTPException(429,str(e)) from e
    finally:
        if root: shutil.rmtree(root,ignore_errors=True)
        slot.release()

@app.get('/api/prepared/{token}/{index}')
def prepared_file(token:str,index:int,preview:bool=False):
    item=prepared.acquire(token,index)
    if not item: raise HTTPException(404,'Dosya bulunamadı veya hazırlama süresi doldu.')
    path,name=item
    suffix=path.suffix.lower()
    if preview and suffix not in IMAGES:
        prepared.release(token)
        raise HTTPException(400,'Bu dosya için görsel ön izleme yok.')
    image_types={'.jpg':'image/jpeg','.jpeg':'image/jpeg','.png':'image/png','.webp':'image/webp','.gif':'image/gif','.avif':'image/avif'}
    return FileResponse(path,filename=name,media_type=image_types.get(suffix,'application/octet-stream') if preview else 'application/octet-stream',content_disposition_type='inline' if preview else 'attachment',headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'},background=BackgroundTask(prepared.release,token))

@app.delete('/api/prepared/{token}')
def discard_prepared(token:str):
    prepared.discard(token)
    return {'ok':True}

@app.post('/api/download')
def get_media(body:Download):
    if not body.authorized: raise HTTPException(400,'İndirme iznini doğrula.')
    post=parse(body.url)
    try: options=Options(body.mode,body.quality)
    except ValueError as e: raise HTTPException(400,str(e)) from e
    if not slot.acquire(blocking=False): raise HTTPException(429,'Başka bir indirme sürüyor.')
    try:
        if post.platform=='instagram':
            with instagram_lock: root,file,name=download(post,options=options)
        else: root,file,name=download(post,options=options)
    except DownloadError as e:
        slot.release()
        raise HTTPException(422,str(e)) from e
    except BaseException:
        slot.release()
        raise
    def cleanup():
        try: shutil.rmtree(root,ignore_errors=True)
        finally: slot.release()
    return FileResponse(file,filename=name,background=BackgroundTask(cleanup))
