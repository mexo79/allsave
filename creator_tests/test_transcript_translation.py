"""Speech/translation separation and glossary regression tests. No models needed."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from fastapi.testclient import TestClient
from creator_api import app, classic_rows, contextual_rows, translate_preserving_names

class TranscriptTranslationTests(unittest.TestCase):
    def test_correct_palestine_translation_in_one_call(self):
        translator=Mock()
        translator.translate.return_value="Filistin hakkında konuşuyoruz."
        text=translate_preserving_names("We are talking about Palestine.",translator)
        self.assertEqual(text,"Filistin hakkında konuşuyoruz.")
        translator.translate.assert_called_once()

    def test_retained_english_geographical_name_is_localized(self):
        translator=Mock()
        translator.translate.return_value="Palestine ve Gaza hakkında konuşuyoruz."
        self.assertEqual(translate_preserving_names("We are talking about Palestine and Gaza.",translator),
                         "Filistin ve Gazze hakkında konuşuyoruz.")
        translator.translate.assert_called_once()

    def test_term_cannot_be_inserted_if_not_in_source(self):
        translator=Mock()
        translator.translate.return_value="Bugün burada konuşuyoruz."
        text=translate_preserving_names("We are talking here today.",translator)
        self.assertNotIn("Filistin",text)
        translator.translate.assert_called_once()

    def test_palestinian_and_manual_name(self):
        translator=Mock()
        translator.translate.return_value="John Smith Filistinlilerle konuştu."
        self.assertEqual(translate_preserving_names("John Smith talked to Palestinians.",translator,("John Smith",)),
                         "John Smith Filistinlilerle konuştu.")
        translator.translate.assert_called_once()

    def test_sentence_fragments_translated_together(self):
        translator=Mock()
        translator.translate.return_value="Filistin hakkında konuşmak istiyorum."
        rows=classic_rows([SimpleNamespace(start=0,end=1,text="I want to talk"),
                           SimpleNamespace(start=1.1,end=3,text="about Palestine.")],4,translator,include_source=True)
        translator.translate.assert_called_once_with("I want to talk about Palestine.")
        self.assertEqual(rows,[{"start":0,"end":3,"text":"Filistin hakkında konuşmak istiyorum.","source_text":"I want to talk about Palestine."}])

    def test_context_geographic_names(self):
        segment=SimpleNamespace(start=0,end=2,text="This is Palestine.")
        with patch("creator_api.contextual_batch",return_value=[{"id":0,"text":"Burası Palestine."}]) as batch:
            rows=contextual_rows([segment],3,"en","tr")
            self.assertEqual(rows[0]["text"],"Burası Filistin.")
            self.assertEqual(batch.call_args.args[0]["required_terms_by_cue"]["0"][0]["target"],"Filistin")

    def test_translate_existing_without_asr_or_video(self):
        translator=Mock()
        translator.translate.return_value="Filistin hakkında konuşuyor."
        with patch("creator_api.english_turkish_model",return_value=translator),patch("creator_api.model") as model,patch("creator_api.ffmpeg") as ffmpeg:
            response=TestClient(app).post("/api/translate-captions",json={
                "source":"en","target":"tr","duration":5,
                "segments":[{"start":1,"end":3,"text":"He talks about Palestine."}]
            },headers={"x-allsave-job":"a"*32})
            self.assertEqual(response.status_code,200,response.text)
            self.assertEqual(response.json()["segments"][0]["source_text"],"He talks about Palestine.")
            self.assertEqual(response.json()["segments"][0]["text"],"Filistin hakkında konuşuyor.")
            model.assert_not_called();ffmpeg.assert_not_called()
            self.assertEqual(TestClient(app).get("/api/progress/"+"a"*32).json()["percent"],100)

    def test_english_target_also_transcribes_before_translation(self):
        segment=SimpleNamespace(start=0,end=1,text="Filistin hakkında konuştuk.")
        speech=Mock()
        speech.transcribe.return_value=([segment],SimpleNamespace(language="tr",language_probability=.95))
        translator=Mock()
        translator.translate.return_value="We talked about Palestine."
        with patch("creator_api.ingest",return_value=(Path("test.mp4"),2,100,100)),patch("creator_api.ffmpeg"),patch("creator_api.read_speech_wav",return_value=object()),patch("creator_api.model",return_value=speech),patch("creator_api.local_translation_model",return_value=translator) as choose,patch("creator_api.suggested_position",return_value=(50,72,False)):
            r=TestClient(app).post("/api/transcribe",files={"file":("test.mp4",b"fake","video/mp4")},data={"language":"auto","target":"en"})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(speech.transcribe.call_args.kwargs["task"],"transcribe")
        choose.assert_called_once_with("tr","en")
        self.assertEqual(r.json()["transcript"][0]["text"],segment.text)
        self.assertEqual(r.json()["segments"][0]["text"],"We talked about Palestine.")

    def test_wrong_timeline_rejected(self):
        r=TestClient(app).post("/api/translate-captions",json={"source":"en","target":"tr","duration":2,
                    "segments":[{"start":1,"end":3,"text":"Hello."}]})
        self.assertEqual(r.status_code,400)
