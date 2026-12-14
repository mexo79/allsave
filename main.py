from pathlib import Path
import shutil, threading
from typing import Literal
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel, Field
from platforms import detect
from metadata import inspect_post
from engine import download, DownloadError, Options, has_ffmpeg

app=FastAPI(title='AllSave local prototype',docs_url=None,redoc_url=None,openapi_url=None)
slot=threading.BoundedSemaphore(1)
preview_slot=threading.BoundedSemaphore(2)
class Link(BaseModel):
    url: str = Field(max_length=2048)
class Download(Link):
    authorized: bool = False
    mode: Literal['all','video','mp3'] = 'all'
    quality: Literal['best','1080','720','480','360'] = 'best'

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
    return {'version':'0.3','ffmpeg':has_ffmpeg(),'local_only':True}

@app.post('/api/detect')
def identify(body:Link):
    post=parse(body.url)
    return {'platform':post.platform,'kind':post.kind,'url':post.url}

@app.post('/api/preview')
def preview(body:Link):
    post=parse(body.url)
    if not preview_slot.acquire(blocking=False): raise HTTPException(429,'Ön izleme işlemleri yoğun; tekrar dene.')
    try: return inspect_post(post)
    finally: preview_slot.release()

@app.post('/api/download')
def get_media(body:Download):
    if not body.authorized: raise HTTPException(400,'İndirme iznini doğrula.')
    post=parse(body.url)
    try: options=Options(body.mode,body.quality)
    except ValueError as e: raise HTTPException(400,str(e)) from e
    if not slot.acquire(blocking=False): raise HTTPException(429,'Başka bir indirme sürüyor.')
    try:
        root,file,name=download(post,options=options)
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
