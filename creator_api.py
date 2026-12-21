"""Local creator API. Never expose this development server to the internet."""
import json
import time
from contextlib import nullcontext, asynccontextmanager
from dataclasses import dataclass
import logging
import re
import math
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel, Field
from platforms import detect
from prepared import PreparedStore, ManagedFileResponse
from main import download_router, instagram_lock, prepared
from progress import check_cancelled, execute_reporting, media_lock, media_runner, report, progress_id, track_job
from engine import collect, Options, DownloadError, run as run_engine

@asynccontextmanager
async def lifespan(app):
    try:
        yield
    finally:
        editor_sources.close()
        prepared.close()

app = FastAPI(lifespan=lifespan, title="AllSave Creator PC test", docs_url=None, redoc_url=None, openapi_url=None)
logger = logging.getLogger('uvicorn.error')
PORT = 8766
MAX_BYTES = 200 * 1024 * 1024
MAX_SECONDS = 600
slot = threading.BoundedSemaphore(1)
ROOT = Path(__file__).resolve().parent
editor_sources = PreparedStore()

@app.middleware("http")
async def local_only(request: Request, call_next):
    if request.headers.get("host") not in {f"127.0.0.1:{PORT}", f"localhost:{PORT}", "testserver"}:
        return JSONResponse({"detail": "Yalnızca yerel test."}, status_code=403)
    origin = request.headers.get("origin")
    attachment_read = request.method in {"GET", "HEAD"} and re.fullmatch(
        r"/api/prepared/[A-Za-z0-9_-]{32}/[1-9][0-9]*", request.url.path)
    if origin and origin not in {f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"} and not (origin == "null" and attachment_read):
        return JSONResponse({"detail": "İstek kaynağı reddedildi."}, status_code=403)
    try:
        length = int(request.headers.get("content-length", "0"))
    except ValueError:
        return JSONResponse({"detail": "Geçersiz istek."}, status_code=400)
    if length > MAX_BYTES + 2 * 1024 * 1024:
        return JSONResponse({"detail": "Dosya en fazla 200 MB olabilir."}, status_code=413)
    return await track_job(request, call_next)

@app.get("/")
def home():
    return FileResponse(ROOT / "static" / "creator.html")

@app.get("/standard")
def standard_home():
    return FileResponse(ROOT / "static" / "index.html")

app.include_router(download_router)

def run(args, cwd, timeout=900):
    try:
        return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout).stdout
    except FileNotFoundError as exc:
        raise HTTPException(503, "FFmpeg ve FFprobe PATH üzerinde kurulu olmalı.") from exc
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "İşlem zaman aşımına uğradı.") from exc
    except subprocess.CalledProcessError as exc:
        raise HTTPException(422, "Medya işlenemedi. Dosyayı ve FFmpeg kurulumunu kontrol et.") from exc

def ingest(upload, root):
    # Accept no user-supplied path. Only preserve an MP4 hint, verified by ffprobe below.
    suffix = ".mp4" if (upload.filename or "").lower().endswith(".mp4") else ".media"
    path = root / ("source" + suffix)
    total = 0
    with path.open("wb") as dest:
        while True:
            part = upload.file.read(1024 * 1024)
            if not part:
                break
            total += len(part)
            if total > MAX_BYTES:
                raise HTTPException(413, "Dosya en fazla 200 MB olabilir.")
            dest.write(part)
    if total == 0:
        raise HTTPException(400, "Boş dosya.")
    return path

def editor_input(upload, source_token, root):
    if source_token:
        if upload is not None:
            raise HTTPException(400, "Tek bir video kaynağı seç.")
        # Hold a lease on the original, never re-encode from a compatibility preview.
        item = editor_sources.acquire(source_token, 2)
        if item is None:
            raise HTTPException(404, "Video oturumu sona erdi. Videoyu yeniden aç.")
        return item[0]
    if upload is None:
        raise HTTPException(400, "Önce bir video seç.")
    return ingest(upload, root)

@app.api_route("/api/editor-source/{token}", methods=["GET", "HEAD"])
def editor_preview(token: str):
    item = editor_sources.acquire(token, 1)
    if item is None:
        raise HTTPException(404, "Video oturumu sona erdi.")
    path, _ = item
    if not path.is_file():
        editor_sources.release(token)
        raise HTTPException(404, "Video artık mevcut değil.")
    # No attachment or filename: this is a playable editor resource, not an export.
    return ManagedFileResponse(path, media_type="video/mp4",
                        headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"},
                        background=BackgroundTask(editor_sources.release,token))

@app.delete("/api/editor-source/{token}")
def editor_discard(token: str):
    editor_sources.discard(token)
    return {"ok":True}

@dataclass(frozen=True)
class Media:
    duration: float
    width: int
    height: int
    video_codec: str
    pixel_format: str
    audio_codec: str | None
    container: str

    @property
    def compatible(self):
        return (self.video_codec == "h264" and self.pixel_format in {"yuv420p", "yuvj420p"}
                and self.audio_codec in {None, "aac"})

# Only self-contained video containers, never external playlists.
INPUT_FLAGS = ["-protocol_whitelist", "file,pipe", "-format_whitelist",
               "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpeg,mpegts,flv,asf,ogg"]

def probe(path, root):
    raw = run(["ffprobe", "-v", "error", *INPUT_FLAGS,
               "-show_streams", "-show_format", "-of", "json", str(path)], root, 30)
    info = json.loads(raw)
    stream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    try:
        duration = float(info.get("format", {}).get("duration", 0))
    except (TypeError, ValueError):
        duration = 0
    if not stream or not math.isfinite(duration) or not 0 < duration <= MAX_SECONDS:
        raise HTTPException(422, "En fazla 10 dakikalık geçerli bir video seç.")
    w, h = int(stream["width"]), int(stream["height"])
    rotation = next((int(x.get("rotation", 0)) for x in stream.get("side_data_list", []) if "rotation" in x), 0)
    if abs(rotation) % 180 == 90:
        w, h = h, w
    if not 1 <= w <= 4096 or not 1 <= h <= 4096:
        raise HTTPException(422, "Video boyutu desteklenmiyor.")
    audio = next((s for s in info["streams"] if s.get("codec_type") == "audio"), None)
    return Media(duration, w, h, stream.get("codec_name"), stream.get("pix_fmt"),
                 audio.get("codec_name", "unknown") if audio else None,
                 info.get("format", {}).get("format_name", ""))

def ffmpeg(root, path, *args, duration=None, stage="Medya işleniyor", seek=0):
    report(stage)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", *INPUT_FLAGS,
           *(["-ss", str(seek)] if seek else []), "-i", str(path), "-map_metadata", "-1", "-map_chapters", "-1", *args]
    if not duration or not progress_id.get():
        run(cmd, root)
        return
    cmd[1:1] = ["-progress", "pipe:1", "-nostats"]
    started = time.monotonic()
    def on_line(line):
        if line.startswith("out_time_us="):
            try:
                done = max(0, min(duration, int(line.split("=",1)[1])/1e6))
                if done > 0:
                    report(stage, 100*done/duration, (time.monotonic()-started)*(duration-done)/done)
            except ValueError:
                pass
    try:
        status, _ = execute_reporting(cmd, root, 900, on_line)
    except FileNotFoundError as exc:
        raise HTTPException(503, "FFmpeg kurulmalı.") from exc
    except subprocess.TimeoutExpired as exc:
        raise HTTPException(504, "Medya işleme zaman aşımı.") from exc
    if status:
        raise HTTPException(422, "Medya işlenemedi. FFmpeg kurulumunu kontrol et.")
    report(stage, 100, 0)

class ImportLink(BaseModel):
    url: str = Field(max_length=2048)
    authorized: bool = False

def creator_post(url):
    try:
        post = detect(url)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if post.platform not in {"instagram", "tiktok", "twitter", "facebook"}:
        raise HTTPException(400, "Bu platform İçerik Üretici modunda desteklenmiyor.")
    if post.kind == "photo":
        raise HTTPException(400, "Video içeren bir gönderi seç.")
    return post

def creator_runner(args):
    args = list(args)
    if args[2] == "yt_dlp":
        # Do not enable generic or other-platform extractors through redirects.
        args[3:3] = ["--use-extractors", "(?i)^(instagram|tiktok|vm\\.tiktok|twitter|facebook|facebookredirecturl)(:.*)?$",
                     "--match-filter", "live_status !=? is_live & live_status !=? is_upcoming & duration <=? 600"]
        if "--max-filesize" in args:
            args[args.index("--max-filesize")+1] = str(MAX_BYTES)
    elif args[2] == "public_ig":
        args[args.index("--max-bytes")+1] = str(MAX_BYTES)
    return media_runner(args, fallback=run_engine)

def prepare_editor(root, original):
    report("Video doğrulanıyor")
    if original.stat().st_size > MAX_BYTES:
        raise HTTPException(413, "Video en fazla 200 MB olabilir.")
    info = probe(original, root)
    preview = original
    if not info.compatible or "mp4" not in info.container or original.suffix.lower() != ".mp4":
        preview = root / "creator-preview.mp4"
        # Remux compatible streams; only transcode the incompatible ones.
        video = ["-c:v", "copy"] if info.video_codec == "h264" and info.pixel_format in {"yuv420p","yuvj420p"} else [
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p"]
        audio = ["-c:a", "copy"] if info.audio_codec == "aac" else ["-c:a", "aac", "-b:a", "192k"]
        ffmpeg(root, original, "-map", "0:V:0", "-map", "0:a:0?", *video, *audio,
               "-movflags", "+faststart", str(preview), duration=info.duration, stage="Ön izleme hazırlanıyor")
    if not preview.is_file() or not 0 < preview.stat().st_size <= MAX_BYTES:
        raise HTTPException(413, "Ön izleme boyut sınırını aştı.")
    try:
        session = editor_sources.add(root, [preview, original], "creator")
    except RuntimeError as exc:
        raise HTTPException(429, str(exc)) from exc
    report("Video düzenlemeye hazır", 100, 0)
    return {"source_token":session["token"], "preview_url":"/api/editor-source/"+session["token"],
            "duration":info.duration, "size":session["items"][0]["size"], "expires_in":session["expires_in"],
            "width":info.width, "height":info.height, "has_audio":info.audio_codec is not None}

@app.post("/api/import-file")
def import_file(file: UploadFile = File(...)):
    if not slot.acquire(False):
        raise HTTPException(429, "Başka işlem sürüyor.")
    root = None
    try:
        root = Path(tempfile.mkdtemp(prefix="allsave-local-"))
        result = prepare_editor(root, ingest(file, root))
        root = None  # owned by editor_sources
        return result
    finally:
        if root is not None:
            shutil.rmtree(root, ignore_errors=True)
        slot.release()

@app.post("/api/import-link")
def import_link(body: ImportLink):
    report('Bağlantı doğrulanıyor')
    post = creator_post(body.url)
    if not body.authorized:
        raise HTTPException(400, "İşleme hakkına sahip olduğun bir video seç.")
    if not slot.acquire(False):
        raise HTTPException(429, "Başka işlem sürüyor.")
    root = None
    keep = False
    try:
        try:
            with media_lock(instagram_lock) if post.platform == "instagram" else nullcontext():
                root, files = collect(post, runner=creator_runner, options=Options("video", "best"), video_fallback=True)
        except DownloadError as exc:
            logger.warning("Creator link import failed for %s: %s", post.platform, exc)
            raise HTTPException(422, str(exc)) from exc
        check_cancelled(seal=True)
        if len(files) != 1:
            raise HTTPException(422, "Tek video içeren bir gönderi seç veya videoyu dosya olarak yükle.")
        result = prepare_editor(root, files[0])
        keep = True
        return result
    finally:
        if root is not None and not keep:
            shutil.rmtree(root, ignore_errors=True)
        slot.release()

@app.post("/api/export")
def export(file: UploadFile | None = File(None), operation: str = Form(...),
           audio_format: str = Form("mp3"), start: float = Form(0), end: float = Form(0), source_token: str = Form("")):
    if operation not in {"audio", "cover", "trim"}:
        raise HTTPException(400, "Bilinmeyen işlem.")
    if not slot.acquire(False):
        raise HTTPException(429, "Başka işlem sürüyor.")
    root = None
    keep = leased = False
    try:
        root = Path(tempfile.mkdtemp(prefix="allsave-creator-"))
        report("Video doğrulanıyor")
        path = editor_input(file, source_token, root)
        leased = bool(source_token)
        info = probe(path, root)
        duration = info.duration
        if operation == "audio":
            if not info.audio_codec:
                raise HTTPException(422, "Bu videoda ses kanalı yok. Ses içeren bir video seç.")
            options = {"mp3": ("audio/mpeg", ["-c:a", "libmp3lame", "-q:a", "2"]),
                       "m4a": ("audio/mp4", ["-c:a", "aac", "-b:a", "192k"]),
                       "wav": ("audio/wav", ["-c:a", "pcm_s16le"])}
            if audio_format not in options:
                raise HTTPException(400, "Geçersiz ses formatı.")
            mime, args = options[audio_format]
            if audio_format == "m4a" and info.audio_codec == "aac":
                args = ["-c:a", "copy"]
            name = "allsave-audio." + audio_format
            ffmpeg(root, path, "-map", "0:a:0", "-vn", *args, name, duration=duration, stage="Ses dosyası oluşturuluyor")
        elif operation == "cover":
            if not math.isfinite(start) or not 0 <= start < duration:
                raise HTTPException(400, "Geçersiz kare zamanı.")
            name, mime = "allsave-cover.jpg", "image/jpeg"
            frame_args = ("-map", "0:V:0", "-pix_fmt", "yuvj420p", "-q:v", "2", name)
            ffmpeg(root, path, "-frames:v", "1", *frame_args, seek=start, stage="Kapak fotoğrafı hazırlanıyor")
            if not (root / name).is_file() and start > 0:
                # The requested position may follow the presentation time of the final frame.
                ffmpeg(root, path, "-update", "1", *frame_args, seek=max(0, start-1),
                       stage="Son kare alınıyor")
        elif operation == "trim":
            if not 0 <= start < end <= duration + .1:
                raise HTTPException(400, "Geçersiz başlangıç/bitiş.")
            name, mime = "allsave-trim.mp4", "video/mp4"
            end = min(end, duration)
            if start >= end:
                raise HTTPException(400, "Başlangıç videonun dışında.")
            if info.compatible and start == 0 and end >= duration - .005:
                args = ["-c", "copy"]
            else:
                args = ["-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-crf", "18",
                        "-preset", "fast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k"]
            ffmpeg(root, path, "-t", str(end-start), "-map", "0:V:0", "-map", "0:a:0?",
                   *args, "-movflags", "+faststart", name, seek=start, duration=end-start, stage="Video kırpılıyor")
            if not (root / name).is_file():
                raise HTTPException(422, "Seçilen aralıkta video karesi bulunamadı.")
            probe(root / name, root)
        else:
            raise HTTPException(400, "Bilinmeyen işlem.")
        output = root / name
        if not output.is_file() or not output.stat().st_size:
            raise HTTPException(422, "Çıktı oluşturulamadı.")
        keep = True
        return ManagedFileResponse(output, media_type=mime, headers={"Cache-Control": "no-store"},
                            background=BackgroundTask(shutil.rmtree, root, ignore_errors=True))
    finally:
        if leased:
            editor_sources.release(source_token)
        if not keep and root is not None:
            shutil.rmtree(root, ignore_errors=True)
        slot.release()

