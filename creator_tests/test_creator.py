import json
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from fastapi.testclient import TestClient
from creator_api import app, make_ass, ass_time

class CreatorTests(unittest.TestCase):
    def test_manual_position(self):
        raw=json.dumps([{"start":0,"end":1,"text":"Merhaba dünya"}])
        script=make_ass(raw,2,1080,1920,35,65,"yellow",5)
        self.assertIn(r"\pos(378,1248)",script)
        self.assertIn("Merhaba dünya",script)
        self.assertIn("&H0000DDFF",script)

    def test_ass_text_does_not_inject_tags(self):
        raw=json.dumps([{"start":0,"end":1,"text":r"{\pos(0,0)} hi"}])
        script=make_ass(raw,2,1080,1920,50,72,"white",5)
        self.assertNotIn(r"\pos(0,0)",script)
        self.assertEqual(ass_time(59.999),"0:01:00.00")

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
        try:
            path=root/"clip.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=blue:s=180x320:r=24:d=2",
                            "-c:v","libx264","-pix_fmt","yuv420p",str(path)],check=True)
            with patch("creator_api.collect",return_value=(root,[path])) as collect:
                response=TestClient(app).post("/api/import-link",json={"url":"https://www.instagram.com/reel/abc/","authorized":True})
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.headers["content-type"],"video/mp4")
                self.assertGreater(len(response.content),100)
                self.assertEqual(collect.call_args.args[0].platform,"instagram")
                self.assertEqual(collect.call_args.kwargs["options"].mode,"video")
            self.assertFalse(root.exists())
        finally:
            shutil.rmtree(root,ignore_errors=True)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg not installed")
    def test_export_synthetic_video(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"test.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","color=c=blue:s=180x320:r=24:d=2","-f","lavfi","-i","sine=frequency=440:duration=2","-c:v","libx264","-c:a","aac","-shortest",str(path)],check=True)
            client=TestClient(app)
            for operation, extra, mime in [
                ("subtitle",{"segments":json.dumps([{"start":0,"end":1,"text":"Test"}]),"x":"35","y":"65"},"video/mp4"),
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
