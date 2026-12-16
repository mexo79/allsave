"""Private on-host Hy-MT3 translation worker. No cloud API or user installation."""
import json
import os
import urllib.error
import urllib.request

from cloud_translation import NoRedirect, PROMPT, SCHEMA

BASE = "http://127.0.0.1:11434"
PROFILES = {
    "quality": {"model": "hf.co/tencent/Hy-MT3-7B-GGUF:Q4_K_M", "label": "7B · Kalite", "size_gb": 5.15},
    "fast": {"model": "hf.co/tencent/Hy-MT3-1.8B-GGUF:Q4_K_M", "label": "1.8B · Hız", "size_gb": 1.35},
}
LANGUAGE_NAMES = {"en":"English", "tr":"Turkish", "de":"German", "fr":"French",
                  "es":"Spanish", "it":"Italian", "ar":"Arabic", "nl":"Dutch",
                  "ru":"Russian", "pt":"Portuguese"}
MAX_RESPONSE = 2 * 1024 * 1024


class LocalTranslationError(Exception):
    """Safe error message; never include transcript content or runtime logs."""


def _request(path, data=None, timeout=5):
    # No proxy, redirects, caller-controlled host, model or request URL.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    body = None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=body, headers={"Content-Type": "application/json"})
    try:
        with opener.open(req, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError("Response too large")
        return json.loads(raw)
    except (urllib.error.URLError, TimeoutError, OSError):
        raise LocalTranslationError("Yerel çeviri servisine erişilemedi veya işlem zaman aşımına uğradı. Ollama ve model kurulumunu kontrol et.") from None
    except (ValueError, TypeError):
        raise LocalTranslationError("Yerel çeviri servisi geçersiz yanıt verdi.") from None


def local_status():
    try:
        models = _request("/api/tags")["models"]
        names = {m["name"].casefold() for m in models if m.get("details", {}).get("format") == "gguf"}
        running = True
    except (LocalTranslationError, KeyError, TypeError, AttributeError):
        names = set()
        running = False
    return {"running": running, "profiles": [
        {"id": p, **config, "ready": config["model"].casefold() in names}
        for p, config in PROFILES.items()
    ]}


def ensure_ready(profile):
    status = local_status()
    if not status["running"]:
        raise LocalTranslationError("Yerel çeviri servisi kapalı. Sunucuda Ollama'yı başlat.")
    if not any(p["id"] == profile and p["ready"] for p in status["profiles"]):
        raise LocalTranslationError("Seçilen Hy-MT3 modeli sunucuda kurulu değil. Modeli kur ve tekrar dene.")


def _threads():
    try:
        return max(1, min(os.cpu_count() or 1, int(os.getenv("ALLSAVE_TRANSLATION_THREADS", "6"))))
    except ValueError:
        return min(os.cpu_count() or 1, 6)


def local_batch(payload, profile):
    source = LANGUAGE_NAMES.get(payload["source_language"], payload["source_language"])
    target = LANGUAGE_NAMES.get(payload["target_language"], payload["target_language"])
    # Bound neighboring context independently of requested cues.
    data = dict(payload)
    data["source_language"], data["target_language"] = source, target
    data["previous_context"] = [" ".join(data["previous_context"])[-1400:]]
    data["next_context"] = [" ".join(data["next_context"])[:1400]]
    prompt = (
        f"Translate from {source} to {target}. Follow the translation and terminology instructions. "
        "Translate only the text of the requested cues. Return the JSON object with exactly the same cue IDs.\n"
        + PROMPT + "\nInput JSON:\n" + json.dumps(data, ensure_ascii=False)
    )
    result = _request("/api/chat", {
        "model": PROFILES[profile]["model"], "stream": False, "format": SCHEMA,
        "keep_alive": "5m",
        "messages": [{"role": "user", "content": prompt}],
        "options": {
            "temperature": 0.3, "top_p": 0.6, "top_k": 20, "repeat_penalty": 1.05,
            "num_ctx": 8192, "num_predict": 2048, "num_thread": _threads(),
            # Conservative Windows/AMD test default; server operator may enable acceleration.
            **({} if os.getenv("ALLSAVE_TRANSLATION_GPU") == "1" else {"num_gpu": 0}),
        },
    }, timeout=300)
    try:
        if result.get("done_reason") == "length" or result.get("done") is not True:
            raise ValueError("Incomplete")
        return json.loads(result["message"]["content"])["cues"]
    except (ValueError, TypeError, KeyError, AttributeError):
        raise LocalTranslationError("Yerel model geçerli altyazı döndürmedi. Orijinal metin korundu; tekrar dene.") from None


def unload(profile):
    # Keep weights resident between batches, release once when the job ends.
    # Dedicated host can opt into keeping weights warm.
    if os.getenv("ALLSAVE_TRANSLATION_KEEP_WARM") == "1":
        return
    try:
        _request("/api/generate", {"model": PROFILES[profile]["model"], "keep_alive": 0}, timeout=10)
    except LocalTranslationError:
        pass
