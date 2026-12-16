"""All network calls mocked: privacy, timing, schema, errors and opt-in."""
import json
import os
import unittest
import urllib.error
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient
from creator_api import app
from cloud_translation import cloud_model, openai_batch, CloudTranslationError

SECRET = "test-key-not-real"
BODY = {"source":"en","target":"tr","duration":5,
        "segments":[{"start":1,"end":3,"text":"It's not a piece of cake in Palestine."}],
        "translation_engine":"cloud"}

class CloudTests(unittest.TestCase):
    def test_unconfigured_status_and_no_provider_call(self):
        with patch.dict(os.environ,{"ALLSAVE_OPENAI_API_KEY":""}),patch("creator_api.openai_batch") as provider:
            client=TestClient(app)
            self.assertFalse(client.get("/api/translation-engines").json()["cloud_configured"])
            r=client.post("/api/translate-captions",json={**BODY,"cloud_consent":True})
            self.assertEqual(r.status_code,503)
            provider.assert_not_called()

    def test_consent_required_and_status_never_exposes_key(self):
        with patch.dict(os.environ,{"ALLSAVE_OPENAI_API_KEY":SECRET}),patch("creator_api.openai_batch") as provider:
            client=TestClient(app)
            status=client.get("/api/translation-engines")
            self.assertTrue(status.json()["cloud_configured"])
            self.assertNotIn(SECRET,status.text)
            self.assertEqual(client.post("/api/translate-captions",json=BODY).status_code,400)
            provider.assert_not_called()

    def test_cloud_uses_transcript_only_preserves_timing_and_no_fallback(self):
        with patch.dict(os.environ,{"ALLSAVE_OPENAI_API_KEY":SECRET}),patch("creator_api.openai_batch",return_value=[{"id":0,"text":"Filistin'de bu iş çocuk oyuncağı değil."}]) as provider,patch("creator_api.model") as whisper,patch("creator_api.ffmpeg") as ffmpeg,patch("creator_api.english_turkish_model") as local:
            r=TestClient(app).post("/api/translate-captions",json={**BODY,"cloud_consent":True})
            self.assertEqual(r.status_code,200,r.text)
            self.assertEqual(r.json()["segments"],[{"start":1.0,"end":3.0,"text":"Filistin'de bu iş çocuk oyuncağı değil.","source_text":BODY["segments"][0]["text"]}])
            p=provider.call_args.args[0]
            self.assertEqual(p["cues"],[{"id":0,"text":BODY["segments"][0]["text"]}])
            self.assertNotIn("duration",p)
            self.assertEqual(p["required_terms_by_cue"]["0"][0]["target"],"Filistin")
            whisper.assert_not_called();ffmpeg.assert_not_called();local.assert_not_called()

    def test_provider_failure_never_silently_uses_argos(self):
        with patch.dict(os.environ,{"ALLSAVE_OPENAI_API_KEY":SECRET}),patch("creator_api.openai_batch",side_effect=CloudTranslationError("Kota doldu.")),patch("creator_api.english_turkish_model") as local:
            r=TestClient(app).post("/api/translate-captions",json={**BODY,"cloud_consent":True})
            self.assertEqual(r.status_code,503)
            self.assertEqual(r.json()["detail"],"Kota doldu.")
            local.assert_not_called()

    def test_wrong_ids_rejected(self):
        with patch.dict(os.environ,{"ALLSAVE_OPENAI_API_KEY":SECRET}),patch("creator_api.openai_batch",return_value=[{"id":9,"text":"Filistin."}]):
            r=TestClient(app).post("/api/translate-captions",json={**BODY,"cloud_consent":True})
            self.assertEqual(r.status_code,503)
            self.assertIn("doğrulanamadı",r.json()["detail"])

    def test_large_transcript_rejected_before_cloud_request(self):
        huge={**BODY,"segments":[{"start":1,"end":3,"text":"a"*3000} for _ in range(14)],"cloud_consent":True}
        with patch.dict(os.environ,{"ALLSAVE_OPENAI_API_KEY":SECRET}),patch("creator_api.openai_batch") as provider:
            r=TestClient(app).post("/api/translate-captions",json=huge)
            self.assertEqual(r.status_code,413)
            provider.assert_not_called()

    def test_openai_rest_payload_and_structured_response(self):
        payload={"source_language":"en","target_language":"tr","cues":[{"id":0,"text":"Palestine"}]}
        response={"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":json.dumps({"cues":[{"id":0,"text":"Filistin"}]})}]}]}
        opener=Mock()
        opener.open.return_value.__enter__=Mock(return_value=Mock(read=Mock(return_value=json.dumps(response).encode())))
        opener.open.return_value.__exit__=Mock(return_value=False)
        with patch.dict(os.environ,{"ALLSAVE_OPENAI_API_KEY":SECRET,"ALLSAVE_OPENAI_MODEL":"gpt-5.4-mini"}),patch("cloud_translation.urllib.request.build_opener",return_value=opener):
            result=openai_batch(payload)
        self.assertEqual(result,[{"id":0,"text":"Filistin"}])
        req=opener.open.call_args.args[0]
        self.assertEqual(req.full_url,"https://api.openai.com/v1/responses")
        self.assertEqual(req.get_header("Authorization"),"Bearer "+SECRET)
        data=json.loads(req.data)
        self.assertFalse(data["store"])
        self.assertEqual(data["model"],"gpt-5.4-mini")
        self.assertEqual(data["text"]["format"]["type"],"json_schema")
        self.assertEqual(json.loads(data["input"][1]["content"]),payload)
        self.assertNotIn("tools",data)
        self.assertNotIn(SECRET,json.dumps(data))

    def test_error_does_not_leak_raw_provider_details(self):
        opener=Mock()
        opener.open.side_effect=urllib.error.HTTPError("https://api.openai.com/v1/responses",401,SECRET,None,None)
        with patch.dict(os.environ,{"ALLSAVE_OPENAI_API_KEY":SECRET}),patch("cloud_translation.urllib.request.build_opener",return_value=opener):
            with self.assertRaises(CloudTranslationError) as err:
                openai_batch({"cues":[]})
        self.assertNotIn(SECRET,str(err.exception))
        self.assertIn("geçersiz",str(err.exception))
