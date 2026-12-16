"""Mock host inference: no model download or external API request."""
import json
import os
import unittest
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient
from creator_api import app
from local_translation import PROFILES, local_status, local_batch, LocalTranslationError, unload

BODY={"source":"en","target":"tr","duration":5,
      "segments":[{"start":1,"end":3,"text":"It's not a piece of cake in Palestine."}],
      "translation_engine":"selfhost"}

class LocalTests(unittest.TestCase):
    def test_status_requires_local_gguf(self):
        tags={"models":[{"name":PROFILES["fast"]["model"],"details":{"format":"gguf"}},
                         {"name":PROFILES["quality"]["model"],"details":{"format":"remote"}}]}
        with patch("local_translation._request",return_value=tags) as request:
            s=local_status()
            self.assertTrue(s["running"])
            self.assertEqual([p["ready"] for p in s["profiles"]],[False,True])
            request.assert_called_once_with("/api/tags")

    def test_missing_runtime_never_falls_back(self):
        with patch("local_translation._request",side_effect=LocalTranslationError("offline")),patch("creator_api.local_batch") as batch,patch("creator_api.openai_batch") as cloud,patch("creator_api.english_turkish_model") as argos:
            c=TestClient(app)
            self.assertFalse(c.get("/api/translation-engines").json()["local"]["running"])
            r=c.post("/api/translate-captions",json=BODY)
            self.assertEqual(r.status_code,503)
            self.assertIn("Ollama",r.json()["detail"])
            batch.assert_not_called();cloud.assert_not_called();argos.assert_not_called()

    def test_quality_and_fast_only_use_transcript(self):
        for profile in ("quality","fast"):
            with self.subTest(profile=profile), patch("creator_api.ensure_ready") as ready,patch("creator_api.local_batch",return_value=[{"id":0,"text":"Filistin'de bu iş çocuk oyuncağı değil."}]) as batch,patch("creator_api.unload") as release,patch("creator_api.model") as whisper,patch("creator_api.ffmpeg") as ffmpeg,patch("creator_api.openai_batch") as cloud:
                r=TestClient(app).post("/api/translate-captions",json={**BODY,"local_profile":profile})
                self.assertEqual(r.status_code,200,r.text)
                self.assertEqual(r.json()["segments"],[{"start":1.0,"end":3.0,"text":"Filistin'de bu iş çocuk oyuncağı değil.","source_text":BODY["segments"][0]["text"]}])
                payload,chosen=batch.call_args.args
                self.assertEqual(chosen,profile)
                self.assertNotIn("duration",payload)
                self.assertEqual(payload["required_terms_by_cue"]["0"][0]["target"],"Filistin")
                ready.assert_called_once_with(profile);release.assert_called_once_with(profile)
                whisper.assert_not_called();whisper.cache_clear.assert_called_once();ffmpeg.assert_not_called();cloud.assert_not_called()

    def test_failure_releases_model_and_does_not_fallback(self):
        with patch("creator_api.ensure_ready"),patch("creator_api.local_batch",return_value=[{"id":0,"text":"Bu iş kolay."}]),patch("creator_api.unload") as release,patch("creator_api.english_turkish_model") as argos:
            r=TestClient(app).post("/api/translate-captions",json=BODY)
            self.assertEqual(r.status_code,503)
            self.assertIn("orijinal metin",r.json()["detail"].lower())
            release.assert_called_once_with("quality");argos.assert_not_called()

    def test_invalid_profile(self):
        with patch("creator_api.ensure_ready") as ready:
            r=TestClient(app).post("/api/translate-captions",json={**BODY,"local_profile":"arbitrary:cloud"})
            self.assertEqual(r.status_code,400)
            ready.assert_not_called()

    def test_private_loopback_schema(self):
        payload={"source_language":"en","target_language":"tr","previous_context":[],"next_context":[],"cues":[{"id":0,"text":"Palestine"}]}
        response={"done":True,"done_reason":"stop","message":{"content":json.dumps({"cues":[{"id":0,"text":"Filistin"}]})}}
        opener=Mock()
        opener.open.return_value.__enter__=Mock(return_value=Mock(read=Mock(return_value=json.dumps(response).encode())))
        opener.open.return_value.__exit__=Mock(return_value=False)
        with patch.dict(os.environ,{"ALLSAVE_TRANSLATION_GPU":"0"}),patch("local_translation.urllib.request.build_opener",return_value=opener):
            self.assertEqual(local_batch(payload,"quality"),[{"id":0,"text":"Filistin"}])
        req=opener.open.call_args.args[0]
        self.assertEqual(req.full_url,"http://127.0.0.1:11434/api/chat")
        data=json.loads(req.data)
        self.assertEqual(data["model"],PROFILES["quality"]["model"])
        self.assertEqual(data["format"]["type"],"object")
        self.assertEqual(data["options"]["num_gpu"],0)
        self.assertEqual(data["keep_alive"],"5m")
        self.assertIn("English to Turkish",data["messages"][0]["content"])

    def test_unload_on_demand(self):
        with patch.dict(os.environ,{"ALLSAVE_TRANSLATION_KEEP_WARM":"0"}),patch("local_translation._request") as request:
            unload("quality")
            request.assert_called_once_with("/api/generate",{"model":PROFILES["quality"]["model"],"keep_alive":0},timeout=10)
