"""In-memory progress snapshots for desktop jobs, without retaining source URLs."""
from contextvars import ContextVar
from contextlib import contextmanager
import os
import signal
import math
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time

from fastapi import HTTPException
from fastapi.responses import JSONResponse

from engine import engine_result, EngineFailure, TIMEOUT_SECONDS, run as run_engine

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
        return {k:state[k] for k in ("stage","percent","eta","cancelable")}

async def cancel_job(key: str):
    # The browser supplies only its random job ID. It cannot address arbitrary PIDs.
    with progress_lock:
        state = progress_records.get(key)
        if not state:
            raise HTTPException(404, "İşlem bulunamadı.")
        if state["finished"] or not state["cancelable"]:
            raise HTTPException(409, "İşlem artık iptal edilemez.")
        state.update(cancel_requested=True, stage="İptal ediliyor", percent=None, eta=None)
    return {"ok":True}

def check_cancelled(*, seal=False):
    key = progress_id.get()
    if not key:
        return
    with progress_lock:
        state = progress_records.get(key)
        if not state:
            return
        if state.get("cancel_requested"):
            raise HTTPException(409, "İndirme iptal edildi.")
        if seal:
            state["cancelable"] = False

@contextmanager
def media_lock(lock):
    while not lock.acquire(timeout=.2):
        check_cancelled()
    try:
        check_cancelled()
        yield
    finally:
        lock.release()

# Separate a silent connection attempt from a large but active transfer.
FIRST_BYTES_TIMEOUT = 18
IDLE_TIMEOUT = 45

class TransferWatch:
    def __init__(self, args):
        self.folder = None
        self.engine = args[2] if len(args)>2 and args[1]=="-m" else None
        if self.engine in {"gallery_dl","public_ig"} and "--directory" in args:
            self.folder = Path(args[args.index("--directory")+1])
        elif self.engine=="yt_dlp" and "-o" in args:
            self.folder = Path(args[args.index("-o")+1]).parent
        self.last_change = time.monotonic()
        self.last_sample = None
        self.last_bytes = 0
        self.started = False

    def tick(self):
        check_cancelled()
        if self.folder is None:
            return
        now = time.monotonic()
        if self.last_sample is not None and now-self.last_sample < .5:
            return
        self.last_sample = now
        # Include .part and intermediate files. A rename may happen during sampling.
        try:
            size = sum(p.stat().st_size for p in self.folder.rglob("*")
                       if not p.is_symlink() and p.is_file())
        except OSError:
            size = self.last_bytes
        if size != self.last_bytes:
            self.started = True
            self.last_bytes = size
            self.last_change = now
            if self.engine != "yt_dlp" and size:
                report(f"Medya indiriliyor · {size/1048576:.2f} MB")
        if now-self.last_change >= (IDLE_TIMEOUT if self.started else FIRST_BYTES_TIMEOUT):
            raise EngineFailure("stalled")

def stop_worker(process):
    # Only stop the subprocess tree created for this operation (including FFmpeg).
    if process.poll() is not None:
        return
    try:
        if os.name == "nt":
            taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
            subprocess.run([str(taskkill),"/PID",str(process.pid),"/T","/F"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if process.poll() is None:
        process.kill()
    process.wait()


def execute_reporting(args, cwd, timeout, on_line):
    """Read incremental machine output while preserving stderr for classification."""
    with tempfile.TemporaryDirectory(prefix="allsave-progress-") as folder:
        outpath = Path(folder) / "stdout"
        with outpath.open("wb") as output, tempfile.TemporaryFile() as errors:
            start = time.monotonic()
            watch = TransferWatch(args)
            check_cancelled()
            with subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL,
                                  stdout=output, stderr=errors, start_new_session=os.name!="nt") as process, outpath.open("rb") as reader:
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
                        watch.tick()
                        if time.monotonic()-start > timeout:
                            raise subprocess.TimeoutExpired(args, timeout)
                        time.sleep(.2)
                finally:
                    stop_worker(process)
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
        progress_records[key] = {"finished": False, "stage": "İstek alınıyor", "percent": None,
                                 "eta": None, "updated": now, "cancel_requested": False,
                                 "cancelable": request.url.path in {"/api/prepare","/api/import-link"}}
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
            state=progress_records[key]
            state.update(finished=True,cancelable=False)
            if state["cancel_requested"]:
                state.update(stage="İndirme iptal edildi",percent=None,eta=None)
        progress_id.reset(token)


def media_runner(args, fallback=run_engine):
    """Use the runner with cancellation and transfer monitoring for browser jobs."""
    check_cancelled()
    if not progress_id.get():
        return fallback(args)
    if args[2] != "yt_dlp":
        report("Gönderiye bağlanılıyor")
        status, diagnostic = execute_reporting(args, Path(__file__).resolve().parent, TIMEOUT_SECONDS, lambda _:None)
        check_cancelled()
        return engine_result(args, status, diagnostic)
    report("Video bağlantısı kontrol ediliyor")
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
    check_cancelled()
    return engine_result(args, status, diagnostic)
