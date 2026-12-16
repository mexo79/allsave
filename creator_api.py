"""Local creator API. Never expose this development server to the internet."""
import json
import logging
import re
import time
from contextvars import ContextVar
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
from prepared import PreparedStore
from main import download_router
from engine import collect, Options, DownloadError, EngineFailure, classify_error, TIMEOUT_SECONDS, run as run_engine

app = FastAPI(title="AllSave Creator PC test", docs_url=None, redoc_url=None, openapi_url=None)
logger = logging.getLogger('uvicorn.error')
PORT = 8766
MAX_BYTES = 200 * 1024 * 1024
MAX_SECONDS = 600
slot = threading.BoundedSemaphore(1)
ROOT = Path(__file__).resolve().parent
editor_sources = PreparedStore()

# Each browser operation has its own random progress identifier. No URLs or media
# data are retained in progress records. Percentages are per phase, not overall.
progress_id = ContextVar("creator_progress_id", default=None)
progress_lock = threading.Lock()
progress_records = {}

def report(stage, percent=None, eta=None):
    key = progress_id.get()
    if key is None:
        return
    with progress_lock:
        if key not in progress_records:
            return
        progress_records[key].update(stage=stage,
            percent=None if percent is None else round(max(0, min(100, percent)), 1),
            eta=None if eta is None or not math.isfinite(eta) or eta < 0 else round(eta),
            updated=time.monotonic())

@app.get("/api/progress/{key}")
async def progress_status(key: str):
    with progress_lock:
        state = progress_records.get(key)
        if state is None:
            raise HTTPException(404, "İşlem henüz başlamadı.")
        return {k:v for k,v in state.items() if k != "updated"}

def execute_reporting(args, cwd, timeout, on_line):
    """Read incremental machine output while preserving stderr for classification."""
    with tempfile.TemporaryDirectory(prefix="allsave-progress-") as folder:
        outpath = Path(folder) / "stdout"
        with outpath.open("wb") as output, tempfile.TemporaryFile() as errors:
            start = time.monotonic()
            with subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL,
                                  stdout=output, stderr=errors) as process, outpath.open("rb") as reader:
                pending = b""
                try:
                    while True:
                        data = reader.read()
                        lines = (pending + data).split(b"\n")
                        pending = lines.pop()
                        for line in lines:
                            on_line(line.decode("utf-8", errors="replace").strip())
                        if process.poll() is not None:
                            for line in (pending + reader.read()).splitlines():
                                on_line(line.decode("utf-8", errors="replace").strip())
                            break
                        if time.monotonic()-start > timeout:
                            raise subprocess.TimeoutExpired(args, timeout)
                        time.sleep(.2)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait()
                errors.seek(0, 2)
                errors.seek(max(0, errors.tell()-65536))
                return process.returncode, errors.read().decode("utf-8", errors="replace")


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
    key = request.headers.get("x-allsave-job", "")
    if request.method != "POST" or request.url.path not in {"/api/export", "/api/import-link"} or not re.fullmatch(r"[0-9a-f]{32}", key):
        return await call_next(request)
    now = time.monotonic()
    with progress_lock:
        for old in list(progress_records):
            if now-progress_records[old]["updated"] > 7200:
                del progress_records[old]
        if key in progress_records:
            return JSONResponse({"detail": "İşlem kimliği zaten kullanılıyor."}, status_code=409)
        if len(progress_records) >= 128:
            oldest = min(progress_records, key=lambda k: progress_records[k]["updated"])
            del progress_records[oldest]
        progress_records[key] = {"stage": "İstek alınıyor", "percent": None, "eta": None, "updated": now}
    token = progress_id.set(key)
    try:
        response = await call_next(request)
        report("Sunucu işlemi tamamlandı" if response.status_code < 400 else "İşlem başarısız",
               100 if response.status_code < 400 else None)
        return response
    except Exception:
        report("İşlem başarısız")
        raise
    finally:
        progress_id.reset(token)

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
    path = root / "source.media"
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
    return probe(path, root)

def editor_input(upload, source_token, root):
    if source_token:
        if upload is not None:
            raise HTTPException(400, "Tek bir video kaynağı seç.")
        item = editor_sources.acquire(source_token, 1)
        if item is None:
            raise HTTPException(404, "Video oturumu sona erdi. Linkten videoyu yeniden aç.")
        try:
            path = root / "source.media"
            shutil.copyfile(item[0], path)
            return probe(path, root)
        finally:
            editor_sources.release(source_token)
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
    return FileResponse(path, media_type="video/mp4",
                        headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"},
                        background=BackgroundTask(editor_sources.release,token))

@app.delete("/api/editor-source/{token}")
def editor_discard(token: str):
    editor_sources.discard(token)
    return {"ok":True}

def probe(path, root):
    raw = run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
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
    return path, duration, w, h

def ffmpeg(root, path, *args, duration=None, stage="Medya işleniyor"):
    report(stage)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file,pipe",
           "-i", str(path), *args]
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
    if args[2] == "gallery_dl":
        # Use the same public X media extractor as the standard downloader.
        report("Alternatif medya motoru ile video alınıyor")
        return run_engine(args)
    if args[2] == "yt_dlp":
        # Do not enable generic or other-platform extractors through redirects.
        args[3:3] = ["--use-extractors", "(?i)^(instagram|tiktok|twitter|facebook)(:.*)?$",
                     "--match-filter", "live_status !=? is_live & live_status !=? is_upcoming & duration <=? 600"]
        if "--max-filesize" in args:
            args[args.index("--max-filesize")+1] = str(MAX_BYTES)
    elif args[2] == "public_ig":
        args[args.index("--max-bytes")+1] = str(MAX_BYTES)
    if args[2] != "yt_dlp" or not progress_id.get():
        report("Video kaynağından alınıyor")
        return run_engine(args)
    report("Video bağlantısı analiz ediliyor")
    args = [arg for arg in args if arg != "--no-progress"]
    args[3:3] = ["--newline", "--progress", "--progress-template",
                 "download:ALLSAVE %(progress.downloaded_bytes)s %(progress.total_bytes)s %(progress.total_bytes_estimate)s %(progress.eta)s",
                 "--progress-template", "postprocess:ALLSAVE_POST"]
    def on_line(line):
        if line.startswith("ALLSAVE_POST"):
            report("Video ve ses birleştiriliyor")
        elif line.startswith("ALLSAVE "):
            parts = line.split()
            if len(parts) != 5:
                return
            def numeric(s):
                try:
                    n = float(s)
                    return n if math.isfinite(n) and n >= 0 else None
                except ValueError:
                    return None
            done, total, estimate, eta = map(numeric, parts[1:])
            size = total or estimate
            report("Medya akışı indiriliyor" if total else "Medya akışı indiriliyor (tahmini boyut)",
                   100*done/size if done is not None and size else None, eta)
    status, diagnostic = execute_reporting(args, ROOT, TIMEOUT_SECONDS, on_line)
    if status:
        reason = classify_error(diagnostic)
        logger.warning("Creator yt-dlp failed: exit=%s, category=%s", status, reason)
        if reason != "unknown":
            raise EngineFailure(reason)
    return status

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
            root, files = collect(post, runner=creator_runner, options=Options("video", "best"), video_fallback=True)
        except DownloadError as exc:
            logger.warning("Creator link import failed for %s: %s", post.platform, exc)
            raise HTTPException(422, str(exc)) from exc
        if len(files) != 1:
            raise HTTPException(422, "Tek video içeren bir gönderi seç veya videoyu dosya olarak yükle.")
        path = files[0]
        if path.stat().st_size > MAX_BYTES:
            raise HTTPException(413, "Video en fazla 200 MB olabilir.")
        report('Video doğrulanıyor')
        _, duration, _, _ = probe(path, root)
        # Preserve compatible original MP4. Transcode only if browser compatibility requires it.
        info = json.loads(run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                              "-show_streams", "-of", "json", str(path)], root, 30))
        streams = info.get("streams", [])
        v = next((s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), {})
        audio = [s for s in streams if s.get("codec_type") == "audio"]
        if path.suffix.lower() != ".mp4" or v.get("codec_name") != "h264" or v.get("pix_fmt") != "yuv420p" or any(s.get("codec_name") != "aac" for s in audio):
            ffmpeg(root, path, "-map", "0:v:0", "-map", "0:a:0?", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                   "-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p",
                   "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "creator-import.mp4", duration=duration, stage="Video ön izlemeye hazırlanıyor")
            path = root / "creator-import.mp4"
        if not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
            raise HTTPException(413, "Hazırlanan video boyut sınırını aştı.")
        try:
            session = editor_sources.add(root, [path], "creator")
        except RuntimeError as exc:
            raise HTTPException(429, str(exc)) from exc
        keep = True
        report("Video düzenlemeye hazır", 100, 0)
        return {"source_token":session["token"],"preview_url":"/api/editor-source/"+session["token"],
                "duration":duration,"size":path.stat().st_size,"expires_in":session["expires_in"]}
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
    root = Path(tempfile.mkdtemp(prefix="allsave-creator-"))
    keep = False
    try:
        report("Video doğrulanıyor")
        path, duration, w, h = editor_input(file, source_token, root)
        if operation == "audio":
            options = {"mp3": ("audio/mpeg", ["-c:a", "libmp3lame", "-q:a", "2"]),
                       "m4a": ("audio/mp4", ["-c:a", "aac", "-b:a", "192k"]),
                       "wav": ("audio/wav", ["-c:a", "pcm_s16le"])}
            if audio_format not in options:
                raise HTTPException(400, "Geçersiz ses formatı.")
            mime, args = options[audio_format]
            name = "allsave-audio." + audio_format
            ffmpeg(root, path, "-map", "0:a:0", "-vn", *args, name, duration=duration, stage="Ses dosyası oluşturuluyor")
        elif operation == "cover":
            if not math.isfinite(start) or not 0 <= start < duration:
                raise HTTPException(400, "Geçersiz kare zamanı.")
            name, mime = "allsave-cover.jpg", "image/jpeg"
            ffmpeg(root, path, "-ss", str(start), "-frames:v", "1", "-q:v", "2", name, stage="Kapak fotoğrafı hazırlanıyor")
        elif operation == "trim":
            if not 0 <= start < end <= duration + .1:
                raise HTTPException(400, "Geçersiz başlangıç/bitiş.")
            name, mime = "allsave-trim.mp4", "video/mp4"
            ffmpeg(root, path, "-ss", str(start), "-t", str(end-start), "-map", "0:v:0", "-map", "0:a:0?",
                   "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                   "-c:a", "aac", "-movflags", "+faststart", name, duration=end-start, stage="Video kırpılıyor")
        else:
            raise HTTPException(400, "Bilinmeyen işlem.")
        output = root / name
        if not output.is_file() or not output.stat().st_size:
            raise HTTPException(422, "Çıktı oluşturulamadı.")
        keep = True
        return FileResponse(output, media_type=mime, headers={"Cache-Control": "no-store"},
                            background=BackgroundTask(shutil.rmtree, root, ignore_errors=True))
    finally:
        if not keep:
            shutil.rmtree(root, ignore_errors=True)
        slot.release()

