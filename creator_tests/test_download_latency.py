"""Offline checks of transfer progress, aborts and fallback selection."""
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from creator_api import app
from engine import collect, command, DownloadError, engine_result, EngineFailure, Options
from main import slot
from metadata import inspect_post
from platforms import detect
from progress import FIRST_BYTES_TIMEOUT, IDLE_TIMEOUT, TransferWatch
from run_local import bind_local

URL = "https://x.com/example/status/123456789/video/2"
FAILURE = "[twitter][warning] ProxyError: Unable to connect to proxy"


class DownloadLatencyTests(unittest.TestCase):
    def test_video_selection_is_kept_only_in_video_mode(self):
        post = detect(URL)
        self.assertEqual(post.video_index, 2)
        self.assertEqual(post.url, URL.removesuffix("/video/2"))
        for mode, expected in [("video", "2"), ("all", "1-30")]:
            args = command("gallery_dl", post, Path("."), Options(mode), False)
            self.assertEqual(args[args.index("--range")+1], expected)
            self.assertEqual(args[args.index("--retries")+1], "0")
            yt = command("yt_dlp", post, Path("."), Options(mode), False)
            self.assertEqual(yt[-1], URL if mode == "video" else post.url)
        for invalid in ("0", "31"):
            with self.assertRaises(ValueError):
                detect(URL[:-1] + invalid)

    def test_no_duplicate_lookup_for_confirmed_proxy_failure(self):
        engines = []

        def runner(args):
            engines.append(args[2])
            return engine_result(args, 0, FAILURE)

        with self.assertRaisesRegex(DownloadError, "proxy"):
            collect(detect(URL), runner=runner, options=Options("video"), video_fallback=True)
        self.assertEqual(engines, ["gallery_dl"])
        with patch("metadata.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 0, b"[]", FAILURE.encode())) as lookup:
            info = inspect_post(detect(URL))
            self.assertEqual(lookup.call_count, 1)
            self.assertEqual(info["username"], "example")
            self.assertFalse(info["metadata_available"])

    def test_initial_silence_and_active_partial_files_have_separate_limits(self):
        with tempfile.TemporaryDirectory() as folder, patch("progress.time.monotonic") as clock:
            args = command("gallery_dl", detect(URL), Path(folder), ffmpeg=False)
            clock.return_value = 0
            watch = TransferWatch(args)
            clock.return_value = FIRST_BYTES_TIMEOUT
            with self.assertRaisesRegex(EngineFailure, "stalled"):
                watch.tick()
            watch = TransferWatch(args)
            part = Path(folder) / "clip.mp4.part"
            for n in range(1, 6):
                clock.return_value += FIRST_BYTES_TIMEOUT - 1
                part.write_bytes(b"A" * n)
                watch.tick()
            clock.return_value += IDLE_TIMEOUT
            with self.assertRaisesRegex(EngineFailure, "stalled"):
                watch.tick()

    def test_cancel_stops_worker_and_frees_the_next_download(self):
        job = secrets.token_hex(16)
        path = "/api/progress/" + job
        body = {"url": URL, "authorized": True, "mode": "video"}
        client = TestClient(app)
        roots = []
        with tempfile.TemporaryDirectory() as temp, ThreadPoolExecutor(max_workers=1) as pool:
            marker = Path(temp) / "ready"

            def delayed(engine, post, folder, *args):
                roots.append(folder.parent)
                return [sys.executable, "-c",
                        "import pathlib,sys,time;pathlib.Path(sys.argv[1]).touch();time.sleep(10)",
                        str(marker)]

            with patch("engine.command", side_effect=delayed):
                future = pool.submit(TestClient(app).post, "/api/prepare", json=body,
                                     headers={"X-AllSave-Job": job})
                deadline = time.monotonic() + 5
                while not marker.exists() and time.monotonic() < deadline and not future.done():
                    time.sleep(.05)
                self.assertTrue(marker.exists())
                self.assertEqual(client.delete("/api/progress/"+secrets.token_hex(16)).status_code, 404)
                self.assertTrue(client.get(path).json()["cancelable"])
                self.assertEqual(client.delete(path).status_code, 200)
                result = future.result(timeout=6)
            self.assertEqual(result.status_code, 409)
            self.assertIn("iptal edildi", result.json()["detail"])
            self.assertFalse(client.get(path).json()["cancelable"])
            self.assertEqual(client.delete(path).status_code, 409)
            self.assertEqual(len(roots), 1)
            self.assertFalse(roots[0].exists())
            self.assertTrue(slot.acquire(blocking=False))
            slot.release()

    def test_creator_can_open_a_second_local_instance(self):
        with bind_local(0) as first:
            first.listen()
            port = first.getsockname()[1]
            with bind_local(port, fallback=True) as second:
                self.assertEqual(second.getsockname()[0], "127.0.0.1")
                self.assertNotEqual(second.getsockname()[1], port)

    @unittest.skipUnless(shutil.which("ffmpeg"), "Requires FFmpeg to create an offline test clip")
    def test_real_video_round_trip_over_loopback(self):
        # Only the source URL is substituted. Run the real worker and stream
        # back the resulting file without contacting an external platform.
        with tempfile.TemporaryDirectory() as tmp:
            original = Path(tmp) / "sample.mp4"
            subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i",
                            "testsrc2=size=320x180:rate=24:duration=3", "-f", "lavfi",
                            "-i", "sine=frequency=300:duration=3", "-c:v", "libx264",
                            "-c:a", "aac", "-shortest", str(original)], check=True, timeout=15)

            class Handler(SimpleHTTPRequestHandler):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, directory=tmp, **kwargs)

                def log_message(self, *args):
                    pass

            with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
                def local_fixture(backend, post, folder, options, ffmpeg):
                    self.assertEqual(backend, "yt_dlp")
                    args = command(backend, post, folder, options, ffmpeg)
                    args[-1] = f"http://127.0.0.1:{httpd.server_port}/sample.mp4"
                    return args

                client = TestClient(app)
                job = secrets.token_hex(16)
                body = {"url": "https://www.tiktok.com/@example/video/12345678",
                        "mode": "video", "authorized": True}
                threading.Thread(target=httpd.serve_forever, daemon=True).start()
                try:
                    with patch("engine.command", side_effect=local_fixture):
                        result = client.post("/api/prepare", json=body, headers={"X-AllSave-Job": job})
                finally:
                    httpd.shutdown()
            self.assertEqual(result.status_code, 200, result.text)
            data = result.json()
            try:
                item, = data["items"]
                content = client.get(item["download_url"]).content
                self.assertEqual(item["size"], original.stat().st_size)
                self.assertTrue(original.read_bytes() == content)
                self.assertFalse(client.get("/api/progress/" + job).json()["cancelable"])
            finally:
                client.delete("/api/prepared/" + data["token"])
