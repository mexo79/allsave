"""In-memory progress snapshots for desktop jobs, without retaining source URLs."""
from contextvars import ContextVar
import math
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time

from fastapi import HTTPException
from fastapi.responses import JSONResponse

from engine import classify_error, EngineFailure, TIMEOUT_SECONDS, run as run_engine

# Each browser operation has its own random progress identifier. No URLs or media
# data are retained in progress records. Percentages are per phase, not overall.
progress_id = ContextVar("allsave_progress_id", default=None)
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

async def progress_status(key: str):
    with progress_lock:
        state = progress_records.get(key)
        if state is None:
            raise HTTPException(404, "İşlem henüz başlamadı.")
        return {k:v for k,v in state.items() if k not in {"updated","finished"}}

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


async def track_job(request, call_next):
    key = request.headers.get("x-allsave-job", "")
    if request.method != "POST" or request.url.path not in {"/api/export", "/api/import-link", "/api/prepare", "/api/import-file"} or not re.fullmatch(r"[0-9a-f]{32}", key):
        return await call_next(request)
    now = time.monotonic()
    with progress_lock:
        for old in list(progress_records):
            if progress_records[old]["finished"] and now-progress_records[old]["updated"] > 300:
                del progress_records[old]
        if key in progress_records:
            return JSONResponse({"detail": "İşlem kimliği zaten kullanılıyor."}, status_code=409)
        if len(progress_records) >= 128:
            finished = [k for k, value in progress_records.items() if value["finished"]]
            if not finished:
                return JSONResponse({"detail":"Çok fazla etkin işlem."}, status_code=429)
            del progress_records[min(finished, key=lambda k: progress_records[k]["updated"])]
        progress_records[key] = {"finished": False, "stage": "İstek alınıyor", "percent": None, "eta": None, "updated": now}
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
        with progress_lock:
            progress_records[key]["finished"] = True
        progress_id.reset(token)


def media_runner(args, fallback=run_engine):
    """Publish measurable byte progress for yt-dlp, phase labels for the other engines."""
    if not progress_id.get() or args[2] != "yt_dlp":
        report("Gönderideki medya alınıyor")
        return fallback(args)
    report("Gönderi bağlantısı analiz ediliyor")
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
    status, diagnostic = execute_reporting(args, Path(__file__).resolve().parent, TIMEOUT_SECONDS, on_line)
    if status:
        reason = classify_error(diagnostic)
        if reason != "unknown":
            raise EngineFailure(reason)
    return status
