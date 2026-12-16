import json
import shutil
import subprocess
import tempfile
import unittest
import wave
import struct
import sys
from unittest.mock import patch
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from creator_api import app, make_ass, ass_time, turkish_rows, read_speech_wav, execute_reporting, name_spans, translate_preserving_names, contextual_rows

class CreatorTests(unittest.TestCase):
    def test_context_translation_keeps_timing_and_source(self):
        segment=SimpleNamespace(start=1.,end=4.,text="MrBeast knocked it out of the park.")
        with patch("creator_api.contextual_batch",return_value=[{"id":0,"text":"MrBeast harika iş çıkardı."}]) as request:
            rows=contextual_rows([segment],5,"en","tr",("MrBeast",))
            self.assertEqual(rows,[{"start":1.,"end":4.,"text":"MrBeast harika iş çıkardı.","source_text":segment.text}])
            self.assertEqual(request.call_args.args[0]["target_language"],"tr")

    def test_context_rejects_missing_name_or_cue(self):
        segment=SimpleNamespace(start=1.,end=4.,text="I met Apple.")
        for bad in [[{"id":0,"text":"Elmayla tanıştım."}],[],[{"id":1,"text":"Apple"}]]:
            with patch("creator_api.contextual_batch",return_value=bad):
                with self.assertRaises(ValueError):
                    contextual_rows([segment],5,"en","tr",("Apple",))

    def test_context_turkish_to_english(self):
        segment=SimpleNamespace(start=1.,end=3.,text="Bu iş yılan hikâyesine döndü.")
        with patch("creator_api.contextual_batch",return_value=[{"id":0,"text":"This has dragged on forever."}]) as request:
            rows=contextual_rows([segment],4,"tr","en")
            self.assertEqual(rows[0]["text"],"This has dragged on forever.")
            self.assertEqual(request.call_args.args[0]["source_language"],"tr")

    def test_proper_name_detection(self):
        text="I met John Smith in New York with MrBeast and @creator."
        names=[text[a:b] for a,b in name_spans(text)]
        self.assertEqual(names,["John Smith","New York","MrBeast","@creator."])

    def test_name_markers_restored(self):
        text="I met John Smith."
        translator=SimpleNamespace(translate=lambda value:value.replace("I met","Tanıştım"))
        self.assertEqual(translate_preserving_names(text,translator),"Tanıştım John Smith.")

    def test_manual_names_survive_marker_loss(self):
        text="I watched apple yesterday."
        translator=SimpleNamespace(translate=lambda value: "Çevrilmiş metin")
        translated=translate_preserving_names(text,translator,("Apple",),False)
        self.assertIn("apple",translated)
        self.assertNotIn("ZXQ",translated)

    def test_common_initial_not_protected(self):
        self.assertEqual(name_spans("Good morning. I am here."),[])

    def test_translation_preserves_interval(self):
        seg=SimpleNamespace(start=2.0,end=6.0,text="Hello world. Nice to see you.")
        translator=SimpleNamespace(translate=lambda text: "Merhaba dünya. Seni görmek güzel.")
        self.assertEqual(turkish_rows([seg],10,translator),
                         [{"start":2.0,"end":6.0,"text":"Merhaba dünya. Seni görmek güzel."}])

    def test_long_translation_splits_within_source_interval(self):
        seg=SimpleNamespace(start=2.0,end=9.0,text="Long sentence")
        translator=SimpleNamespace(translate=lambda text: "Bu uzun bir Türkçe altyazı örneğidir. "*6)
        rows=turkish_rows([seg],8,translator)
        self.assertGreater(len(rows),1)
        self.assertEqual(rows[0]["start"],2.0)
        self.assertEqual(rows[-1]["end"],8)
        for first, second in zip(rows,rows[1:]):
            self.assertAlmostEqual(first["end"],second["start"])
        self.assertTrue(all(len(row["text"])<=72 for row in rows))

    def test_english_to_turkish_endpoint(self):
        seg=SimpleNamespace(start=1.0,end=3.0,text="Good morning.")
        whisper=SimpleNamespace(transcribe=lambda *a,**kw: ([seg],SimpleNamespace(language="en")))
        translator=SimpleNamespace(translate=lambda text: "Günaydın.")
        with patch("creator_api.ingest",return_value=(Path("test.mp4"),4,180,320)), \
             patch("creator_api.ffmpeg"), patch("creator_api.read_speech_wav",return_value=object()), patch("creator_api.model",return_value=whisper), \
             patch("creator_api.english_turkish_model",return_value=translator), \
             patch("creator_api.suggested_position",return_value=(50,72,False)):
            response=TestClient(app).post("/api/transcribe",files={"file":("test.mp4",b"fake","video/mp4")},
                                          data={"language":"en","target":"tr"})
            self.assertEqual(response.status_code,200)
            data=response.json()
            self.assertEqual(data["subtitle_language"],"tr")
            self.assertEqual(data["segments"],[{"start":1.0,"end":3.0,"text":"Günaydın.","source_text":"Good morning."}])
            self.assertEqual(data["transcript"][0]["text"],"Good morning.")
            self.assertEqual(data["transcript_language"],"en")

    def test_auto_speech_language(self):
        seg=SimpleNamespace(start=1.0,end=3.0,text="Hello.")
        with patch("creator_api.ingest",return_value=(Path("test.mp4"),4,180,320)), \
             patch("creator_api.ffmpeg"), patch("creator_api.read_speech_wav",return_value=object()), patch("creator_api.model") as load, \
             patch("creator_api.suggested_position",return_value=(50,72,False)):
            load.return_value.transcribe.return_value=([seg],SimpleNamespace(language="en",language_probability=.96))
            response=TestClient(app).post("/api/transcribe",files={"file":("test.mp4",b"fake","video/mp4")},
                                          data={"target":"original"})
            self.assertEqual(response.status_code,200)
            self.assertIsNone(load.return_value.transcribe.call_args.kwargs["language"])
            self.assertEqual(response.json()["language"],"en")
            self.assertAlmostEqual(response.json()["language_probability"],.96)

    def test_pcm_bypasses_pyav(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/"speech.wav"
            with wave.open(str(p),"wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(16000)
                wav.writeframes(struct.pack("<hhh",-32768,0,16384))
            samples=read_speech_wav(p)
            self.assertEqual(str(samples.dtype),"float32")
            self.assertEqual(samples.tolist(),[-1.0,0.0,0.5])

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

