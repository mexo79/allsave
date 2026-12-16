# AllSave Creator PC

Run `git pull` and `.\start-creator.bat` from the repository root. Open http://127.0.0.1:8766 after Uvicorn starts. No Node, Python AI models, external AI service or API key is required. FFmpeg (with libx264 and audio encoders) and FFprobe must be installed and on PATH. This local development server is intentionally bound to localhost.

## Features

Choose Standard for video and photo downloads, or Creator for video editing tools. In Creator, select a local video or paste a single permitted video link from Instagram, TikTok, X or Facebook (up to 200 MiB / 10 minutes). Preview the video, extract MP3/M4A/WAV audio, select a frame as a JPEG cover, or trim a start/end interval to MP4. CR, username and description copying are exclusive to Creator. The browser shows progress by phase, elapsed time and estimated remaining time when measurable.

Link import returns a temporary editor token, not a download attachment. The video preview uses an inline range-capable endpoint fetched into a browser Blob. Exports reuse the cached source via its token (15-minute session); replacing the source releases the old session. If the session expires, reopen the link. X video import uses the standard public gallery-dl extractor with yt-dlp fallback when appropriate. Photo-only posts cannot become editor video sources. Only explicit exports trigger browser saving.

## Removing previously installed AI tools
The former AI subtitle and translation feature has been removed from the PC and mobile roadmap. Existing downloaded models and Python packages are not automatically deleted from the operator's machine.

* Stop the AllSave server. If previously installed, run `ollama ls` and remove only unwanted models, for example `ollama rm hf.co/tencent/Hy-MT3-7B-GGUF:Q4_K_M`. If you installed the fast or Qwen model specifically for AllSave, remove it by its listed name as well. Ollama itself can be uninstalled through Windows Settings if unused by other applications. Do not delete unrelated models.
* To remove obsolete project Python dependencies, the project's `.venv` can be deleted while the server is stopped **if it is only a virtual environment**. Restarting with `.\start-creator.bat` recreates it with the now-smaller requirements. This does not delete downloaded model caches.
* Previously downloaded Whisper weights may remain in the Hugging Face cache (typically `%USERPROFILE%\.cache\huggingface\hub` on Windows). Remove only the specific faster-whisper model directories you no longer need, not the entire shared cache.

## Testing
After installing the creator requirements, install httpx with `.venv\Scripts\python.exe -m pip install httpx`, then run `.venv\Scripts\python.exe -m unittest discover -s creator_tests -v`. The tests use synthetic media and mocked public-media extractors. Optional browser-side logic tests: `node --test creator_tests/*.test.js`. Actual Windows/browser behavior and live platform link availability need real-device testing.
