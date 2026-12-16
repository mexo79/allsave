"""Creator media regression tests; no inference models or network."""
import shutil
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from creator_api import app, execute_reporting

class CreatorTests(unittest.TestCase):
    def test_reporting_process_output(self):
        with tempfile.TemporaryDirectory() as folder:
            lines=[]
            status,_=execute_reporting([sys.executable,"-c","print('first',flush=True); print('second',flush=True)"],
                                       folder,10,lines.append)
            self.assertEqual(status,0)
            self.assertEqual(lines,["first","second"])

    def test_progress_error_record(self):
        client=TestClient(app)
        job="f"*32
        r=client.post("/api/import-link",json={"url":"https://youtu.be/abcdefghijk","authorized":True},
                      headers={"X-AllSave-Job":job})
        self.assertEqual(r.status_code,400)
        p=client.get("/api/progress/"+job)
        self.assertEqual(p.status_code,200)
        self.assertEqual(p.json()["stage"],"İşlem başarısız")
        self.assertIsNone(p.json()["percent"])

    def test_removed_subtitle_endpoints_and_export(self):
        client=TestClient(app)
        for route in ("/api/transcribe", "/api/translate-captions", "/api/translation-engines"):
            self.assertEqual(client.get(route).status_code,404)
            self.assertEqual(client.post(route).status_code,404)
        with patch("creator_api.editor_input") as editor:
            self.assertEqual(client.post("/api/export", data={"operation":"subtitle"}).status_code,400)
            editor.assert_not_called()

    def test_host_rejected(self):
        client=TestClient(app)
        self.assertEqual(client.get("/",headers={"host":"external.example"}).status_code,403)

    def test_link_platform_allowlist(self):
        client=TestClient(app)
        with patch("creator_api.collect") as collect:
            for url in ["https://youtu.be/abcdefghijk", "https://example.com/video", "https://www.tiktok.com/@user/photo/123"]:
                response=client.post("/api/import-link",json={"url":url,"authorized":True})
                self.assertEqual(response.status_code,400)
            response=client.post("/api/import-link",json={"url":"https://www.instagram.com/reel/abc/","authorized":False})
            self.assertEqual(response.status_code,400)
            collect.assert_not_called()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg not installed")
    def test_import_link_synthetic_video(self):
        root=Path(tempfile.mkdtemp())
        token=None
        client=TestClient(app)
        try:
            path=root/"clip.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=blue:s=180x320:r=24:d=2",
                            "-c:v","libx264","-pix_fmt","yuv420p",str(path)],check=True)
            with patch("creator_api.collect",return_value=(root,[path])) as collect:
                response=client.post("/api/import-link",json={"url":"https://www.instagram.com/reel/abc/","authorized":True})
                self.assertEqual(response.status_code,200)
                self.assertTrue(response.headers["content-type"].startswith("application/json"))
                self.assertNotIn("content-disposition",response.headers)
                token=response.json()["source_token"]
                preview=client.get(response.json()["preview_url"])
                self.assertEqual(preview.status_code,200)
                self.assertEqual(preview.headers["content-type"],"video/mp4")
                self.assertNotIn("content-disposition",preview.headers)
                self.assertGreater(len(preview.content),100)
                partial=client.get(response.json()["preview_url"],headers={"Range":"bytes=0-99"})
                self.assertEqual(partial.status_code,206)
                self.assertEqual(len(partial.content),100)
                exported=client.post("/api/export",data={"source_token":token,"operation":"cover","start":"0.5"})
                self.assertEqual(exported.status_code,200)
                self.assertTrue(exported.headers["content-type"].startswith("image/jpeg"))
                self.assertEqual(collect.call_count,1)
            self.assertTrue(root.exists())
            client.delete("/api/editor-source/"+token)
            self.assertFalse(root.exists())
            self.assertEqual(client.get("/api/editor-source/"+token).status_code,404)
        finally:
            if token:
                client.delete("/api/editor-source/"+token)
            shutil.rmtree(root,ignore_errors=True)

    def test_missing_editor_source(self):
        response=TestClient(app).post("/api/export",data={"source_token":"nonexistent","operation":"cover"})
        self.assertEqual(response.status_code,404)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg not installed")
    def test_export_synthetic_video(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"test.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=blue:s=180x320:r=24:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","libx264","-c:a","aac","-shortest",str(path)],check=True)
            client=TestClient(app)
            for operation, extra, mime in [

                ("audio",{"audio_format":"mp3"},"audio/mpeg"),
                ("cover",{"start":"0.5"},"image/jpeg"),
                ("trim",{"start":"0.2","end":"1.2"},"video/mp4"),
            ]:
                with self.subTest(operation=operation):
                    response=client.post("/api/export",files={"file":("test.mp4",path.read_bytes(),"video/mp4")},data={"operation":operation,**extra})
                    self.assertEqual(response.status_code,200,response.text[:300] if response.status_code!=200 else "")
                    self.assertTrue(response.headers["content-type"].startswith(mime))
                    self.assertGreater(len(response.content),100)

if __name__=="__main__":
    unittest.main()

