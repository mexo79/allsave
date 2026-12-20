"""Real, locally generated media. No accounts, posts or external services."""
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from creator_api import app, editor_sources, creator_runner
from engine import classify_error
from main import prepared
from metadata import inspect_post
from platforms import detect
from progress import media_runner, progress_id, progress_records

LINK = "https://instagram.com/sample.user/reel/ABC/"
CLIENT = TestClient(app)

def ff(*args):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *args], check=True)

def info(path):
    return json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format",
                                              "-of", "json", str(path)]))

class Reliability(unittest.TestCase):
    def test_attribution_and_link_filtering(self):
        post = detect(LINK)
        self.assertEqual(post.url, "https://www.instagram.com/reel/ABC/")
        self.assertEqual(inspect_post(post, lambda _: None)["via"], "cr : @sample.user (instagram user)")
        self.assertEqual(inspect_post(post, lambda _: {"username":"actual"})["username"], "actual")
        self.assertIsNone(inspect_post(detect("https://instagram.com/share/reel/ABC"), lambda _: None)["via"])
        for url in ["https://facebook.com/watch/?v=1&v=2", LINK+"?s=https://x.com/user/status/1"]:
            with self.assertRaises(ValueError):
                detect(url)
        self.assertEqual(classify_error("post 14142940377 connection timed out"), "network")
        self.assertEqual(classify_error("requested format is not available"), "format")
        self.assertEqual(classify_error("HTTP 429: wait"), "rate_limit")
        with patch("creator_api.run_engine",return_value=0) as run:
            creator_runner(["python","-m","yt_dlp","--","https://vm.tiktok.com/abcd"])
            self.assertRegex("vm.tiktok",run.call_args.args[0][4])

    def test_prepare_range_errors_and_retry(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree,root,ignore_errors=True)
        path = root/"clip.mp4"
        path.write_bytes(b"preview")
        key = secrets.token_hex(16)
        with patch("main.collect", return_value=(root,[path])):
            r = CLIENT.post("/api/prepare",json={"url":LINK,"authorized":True},headers={"X-AllSave-Job":key})
        self.assertEqual(r.status_code,200,r.text)
        token = r.json()["token"]
        self.addCleanup(prepared.discard,token)
        p = CLIENT.get("/api/progress/"+key).json()
        self.assertEqual(p["percent"],100)
        self.assertNotIn(LINK,str(p))
        self.assertEqual(CLIENT.post("/api/prepare",json={"url":LINK,"authorized":True},headers={"X-AllSave-Job":key}).status_code,409)
        preview = r.json()["items"][0]["preview_url"]
        self.assertEqual(CLIENT.get(preview,headers={"Range":"bytes=88-90"}).status_code,416)
        self.assertEqual(CLIENT.get(preview,headers={"Range":"bytes=0-2"}).content,b"pre")
        self.assertEqual(prepared.sessions[token].active,0)
        CLIENT.delete("/api/prepared/"+token)
        self.assertFalse(root.exists())

    def test_progress_streams(self):
        key = secrets.token_hex(16)
        progress_records[key]={}
        token = progress_id.set(key)
        def simulate(args,cwd,timeout,line):
            self.assertNotIn("--no-progress",args)
            line("ALLSAVE 100 400 NA 6")
            self.assertEqual(progress_records[key]["percent"],25)
            self.assertEqual(progress_records[key]["eta"],6)
            line("ALLSAVE 150 NA NA NA")
            self.assertIsNone(progress_records[key]["percent"])
            line("ALLSAVE_POST")
            self.assertIn("birleştiriliyor",progress_records[key]["stage"])
            return 0,""
        try:
            with patch("progress.execute_reporting",side_effect=simulate):
                self.assertEqual(media_runner(["python","-m","yt_dlp","--no-progress","--",LINK]),0)
        finally:
            del progress_records[key]
            progress_id.reset(token)

    def test_empty_source_and_failed_creation_free_slot(self):
        with patch("creator_api.tempfile.mkdtemp",side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                CLIENT.post("/api/export",data={"operation":"cover"})
        self.assertEqual(CLIENT.post("/api/import-file",files={"file":("x.mp4",b"")}).status_code,400)
        self.assertEqual(CLIENT.post("/api/export",data={"operation":"cover"}).status_code,400)

@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
class RealMedia(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def upload(self,path):
        response = CLIENT.post("/api/import-file",files={"file":(path.name,path.read_bytes())},
                               headers={"X-AllSave-Job":secrets.token_hex(16)})
        self.assertEqual(response.status_code,200,response.text)
        result = response.json()
        self.addCleanup(editor_sources.discard,result["source_token"])
        self.source = result["source_token"]
        return result

    def export(self,operation,filename,**params):
        r = CLIENT.post("/api/export",data={"operation":operation,"source_token":self.source,**params},
                        headers={"X-AllSave-Job":secrets.token_hex(16)})
        self.assertEqual(r.status_code,200,r.content[:120])
        self.assertEqual(editor_sources.sessions[self.source].active,0)
        out = self.root/filename
        out.write_bytes(r.content)
        return info(out)

    def test_audio_trim_and_last_frame(self):
        source = self.root/"türkçe.mp4"
        ff("-f","lavfi","-i","testsrc2=size=120x200:rate=25:duration=3","-f","lavfi","-i",
           "sine=frequency=880:duration=3","-c:v","libx264","-c:a","aac",str(source))
        data = self.upload(source)
        self.assertTrue(data["has_audio"])
        preview,original = editor_sources.sessions[self.source].files
        self.assertEqual(preview,original)
        self.assertEqual(preview.read_bytes(),source.read_bytes())
        self.assertEqual((data["width"],data["height"]),(120,200))
        with patch("creator_api.shutil.copyfile",side_effect=AssertionError("copied source")):
            trimmed = self.export("trim","cut.mp4",start=.56,end=1.76)
        self.assertAlmostEqual(float(trimmed["format"]["duration"]),1.2,delta=.08)
        self.assertEqual([s["codec_name"] for s in trimmed["streams"]],["h264","aac"])
        for ext,codec in [("m4a","aac"),("wav","pcm_s16le"),("mp3","mp3")]:
            audio = self.export("audio","out."+ext,audio_format=ext)
            self.assertEqual([s["codec_name"] for s in audio["streams"]],[codec])
            self.assertAlmostEqual(float(audio["format"]["duration"]),3,delta=.1)
        frame = self.export("cover","last.jpg",start=2.999)["streams"][0]
        self.assertEqual((frame["codec_name"],frame["width"],frame["height"]),("mjpeg",120,200))
        for a,b in [(2,1),(3,3.02),(-1,2)]:
            r=CLIENT.post("/api/export",data={"operation":"trim","source_token":self.source,"start":a,"end":b})
            self.assertEqual(r.status_code,400)

    def test_incompatible_preview_silent_and_expiry(self):
        source = self.root/"clip.mkv"
        ff("-f","lavfi","-i","color=blue:s=160x90:r=24:d=1","-c:v","mpeg4",str(source))
        data = self.upload(source)
        self.assertFalse(data["has_audio"])
        preview,original = editor_sources.sessions[self.source].files
        self.assertNotEqual(preview,original)
        self.assertEqual(info(preview)["streams"][0]["codec_name"],"h264")
        self.assertEqual(original.read_bytes(),source.read_bytes())
        r = CLIENT.post("/api/export",data={"source_token":self.source,"operation":"audio"})
        self.assertEqual(r.status_code,422)
        self.assertIn("ses kanalı",r.json()["detail"])
        self.assertEqual(CLIENT.get(data["preview_url"],headers={"Range":"bytes=1-5"}).status_code,206)
        self.assertEqual(CLIENT.delete(data["preview_url"]).status_code,200)
        self.assertFalse(preview.exists())
        self.assertFalse(original.exists())
        self.assertEqual(CLIENT.get(data["preview_url"]).status_code,404)
