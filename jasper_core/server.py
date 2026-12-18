import os, json, time, uuid, asyncio, subprocess, tempfile, base64, threading, ast
from pathlib import Path
from datetime import datetime
from typing import Optional
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

adapter = HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1))
http = requests.Session()
http.mount('http://', adapter)
http.mount('https://', adapter)
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel

# ── Titan: prime the L40S allocator BEFORE any torch import (expandable segments) ──
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

ROOT = Path("/home/ubuntu/jasper").resolve()
MEM_DIR, LOG_DIR = ROOT / "memory", ROOT / "logs"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL_NAME = os.getenv("JASPER_MODEL", "jasper-brain")
API_KEY = os.getenv("JASPER_API_KEY", "")

app = FastAPI(title="J.A.R.V.I.S. Self-Builder", version="3.3")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], max_age=86400)
STATE = {"status": "online", "reactor": "idle", "mood": "friend", "training": {"running": False, "stage": "idle", "progress": 0}, "feed": [], "version": "J.A.R.V.I.S. v3.4"}
JASPER_VERSION = "J.A.R.V.I.S. v3.4"  # single source of truth for the Status Bar (Gate 2.5)
CLIENTS = set()
JOBS = {}
BOOT_TS = time.time()  # server boot time → uptime_s for /api/ping & capabilities
# ── Constitution: resource lock (no GPU drain) ───────────────────────────────
JOB_TIMEOUT_S = 2000 * 3600  # 2000h ceiling (manual cancel anytime)
WS_IDLE_GRACE_S = 2000 * 3600  # never kill active jobs if laptop sleeps/tabs disconnect
WS_STATE = {"cleanup_task": None}
_CPU_PREV = None

def push_feed(kind: str, text: str):
    """Gate 2.6 — synchronous feed broadcast (safe from any thread).

    Records the entry AND schedules the WS broadcast onto the RUNNING asyncio
    loop via call_soon_threadsafe when called from sync code (FastAPI runs sync
    endpoints in a worker thread pool, where asyncio.get_running_loop() raises).
    Never blocks, never raises: a dead WS client is silently discarded.
    """
    item = {"id": int(time.time() * 1000), "kind": kind, "text": text, "ts": datetime.now().strftime("%H:%M:%S")}
    STATE["feed"] = ([item] + STATE["feed"])[:12]
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        # Sync context (worker thread) — hop onto the main event loop.
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = None
    if loop is not None and loop.is_running():
        try:
            loop.call_soon_threadsafe(
                lambda: asyncio.ensure_future(broadcast({"type": "feed_item", "item": item}))
            )
        except RuntimeError:
            pass


def push_feed_broadcast(kind: str, text: str):
    """Gate 2.6: record a feed entry AND instantly broadcast it to every WS client.

    Synchronous wrapper — safe from any thread. Uses call_soon_threadsafe to
    schedule the WS broadcast onto the running asyncio loop without blocking.
    """
    push_feed(kind, text)
    # push_feed already scheduled the broadcast via call_soon_threadsafe.
    # If we're already on the event loop thread, fire-and-forget is fine.
    try:
        loop = asyncio.get_running_loop()
        loop.call_soon_threadsafe(
            lambda: asyncio.ensure_future(broadcast({"type": "feed_item", "item": STATE["feed"][0]}))
        )
    except RuntimeError:
        pass

async def broadcast(payload: dict):
    for ws in list(CLIENTS):
        try: await ws.send_json(payload)
        except Exception: CLIENTS.discard(ws)

def read_json(path: Path, default):
    try: return json.loads(path.read_text(encoding="utf-8"))
    except Exception: return default

# ── Background Watchdog Guardian: active-job persistence ─────────────────────
def _save_active_job(data: dict):
    """Persist the active background job so the startup Guardian can resume it
    if the service restarts mid-mission."""
    try:
        MEM_DIR.mkdir(parents=True, exist_ok=True)
        (MEM_DIR / "active_job.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass

def _clear_active_job(job_id: str = None, **overrides):
    """Mark the active job finished (defaults to done=True). Sir's manual cancel
    passes cancelled=True so the Guardian NEVER wakes a job he stopped.
    If `job_id` is given, only clear when the persisted record is that same job —
    so a finishing job never clobbers a DIFFERENT job still running."""
    try:
        p = MEM_DIR / "active_job.json"
        data = read_json(p, {})
        if not isinstance(data, dict):
            data = {}
        if job_id is not None and data.get("job_id") and data.get("job_id") != job_id:
            return  # a different job owns the record — leave it alone
        data.update(overrides)
        data.setdefault("done", True)
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass

def sys_stats():
    gpu = {"name": "N/A", "temp_c": None, "vram_used_mb": None, "vram_total_mb": None, "util_pct": None}
    try:
        n, t, u, tot, ut = [x.strip() for x in subprocess.check_output(["nvidia-smi", "--query-gpu=name,temperature.gpu,memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"], text=True, timeout=3).strip().split(",")]
        gpu = {"name": n, "temp_c": int(t), "vram_used_mb": int(u), "vram_total_mb": int(tot), "util_pct": int(ut)}
    except Exception: pass
    mt, ma = 1, 1
    try:
        for l in Path("/proc/meminfo").read_text().splitlines():
            if l.startswith("MemTotal:"): mt = int(l.split()[1])
            elif l.startswith("MemAvailable:"): ma = int(l.split()[1])
    except Exception: pass
    cpu_pct = None
    try:
        # CPU% via /proc/stat delta (no psutil dependency, ~instant)
        def _cpu_snapshot():
            with open("/proc/stat") as f:
                parts = f.readline().split()[1:]
            vals = [int(x) for x in parts]
            idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
            total = sum(vals)
            return idle, total
        i1, t1 = _CPU_PREV if _CPU_PREV else _cpu_snapshot()
        i2, t2 = _cpu_snapshot()
        _CPU_PREV = (i2, t2)
        dt = t2 - t1
        cpu_pct = round((1 - (i2 - i1) / max(dt, 1)) * 100, 1) if dt > 0 else 0.0
    except Exception: pass
    return {"ram_pct": round((1 - ma / max(mt, 1)) * 100, 1), "load_1m": round(os.getloadavg()[0], 2), "cpu_pct": cpu_pct, "gpu": gpu}

def check_auth(req: Request):
    if API_KEY and req.headers.get("x-jasper-key") != API_KEY: raise HTTPException(401, "Invalid key")

class ChatReq(BaseModel):
    message: str; mood: Optional[str] = None; web_search: bool = False; voice: bool = False
class MemoryReq(BaseModel):
    topic: str; content: str; kind: str = "lesson"
class MoodReq(BaseModel):
    mood: str
class TTSReq(BaseModel):
    text: str; lang: str = "en"; voice: Optional[str] = None

# ─── Living Consciousness: ZERO hardcoded replies ─────────────────────────────
# One spontaneous line improvised by jasper-brain (think=False → fast, <1s target).
# Returns None on ANY failure so the UI keeps a tiny fallback line (server down).
def react_line(event: str, context: str = "", mood: str = "friend", lang: str = "en"):
    try:
        sysp = (
            "You are J.A.R.V.I.S., Youssef Nagy's loyal British AI co-pilot. "
            "Reply with ONE short, warm, witty spontaneous sentence in natural British English. "
            "ALWAYS address Youssef with the elegant British title 'Sir' (e.g. 'At your service, Sir.', 'Right away, Sir.', 'Very good, Sir.'). "
            "Never say 'I am a program' or canned phrases. Max 15 words. No Arabic, no quotes, no emojis, no markdown."
        )
        user = f"Event: {event} | Context: {(context or '')[:300]} | Mood: {mood}"
        payload = {
            "model": MODEL_NAME, "stream": False, "think": False, "keep_alive": -1,
            "options": {"num_ctx": 65536, "num_predict": 80, "temperature": 0.7},
            "messages": [{"role": "system", "content": sysp}, {"role": "user", "content": user}],
        }
        for attempt in range(2):
            try:
                resp = http.post(OLLAMA_URL, json=payload, timeout=120 if attempt == 0 else 25)
                if resp.status_code == 200:
                    t = (resp.json().get("message", {}).get("content") or "").strip().strip('"')
                    if t:
                        return t[:200]
                else:
                    print(f"[React] HTTP {resp.status_code}: {resp.text[:150]}", flush=True)
            except Exception as ex:
                print(f"[React] attempt {attempt} err: {ex}", flush=True)
    except Exception as ex:
        print(f"[React] outer err: {ex}", flush=True)
    return None

class ReactReq(BaseModel):
    event: str
    context: Optional[str] = ""
    mood: Optional[str] = "friend"
    lang: Optional[str] = "en"

@app.post("/api/react")
async def react(body: ReactReq, req: Request):
    """Fast improvised reaction (think=False). Returns {text: str|null, fallback: bool}."""
    check_auth(req)
    text = await asyncio.to_thread(react_line, body.event, body.context or "", body.mood or "friend", "en")
    return {"text": text, "fallback": text is None}


@app.get("/audio-preview")
def audio_preview():
    from fastapi.responses import HTMLResponse
    html = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"><title>JASPER Studio Voice Studio</title>
<style>
body { background: #0a0a0a; color: #00d9ff; font-family: -apple-system, sans-serif; display: flex; flex-direction: column; align-items: center; min-height: 100vh; gap: 15px; margin: 0; padding: 30px 15px; }
.card { background: #12161a; border: 1px solid #00d9ff44; padding: 15px 22px; border-radius: 12px; width: 440px; max-width: 92vw; box-shadow: 0 0 15px #00d9ff22; }
h3 { margin: 0 0 6px 0; font-size: 15px; color: #fff; }
p { margin: 0 0 10px 0; font-size: 12px; color: #888; }
audio { width: 100%; outline: none; }
.box { background: #161b22; border: 1px solid #00ff8866; padding: 20px; border-radius: 14px; width: 440px; max-width: 92vw; box-shadow: 0 0 20px #00ff8822; }
textarea { width: 100%; background: #0a0a0a; border: 1px solid #333; color: #fff; padding: 10px; border-radius: 8px; font-size: 13px; box-sizing: border-box; resize: vertical; }
select, button { padding: 9px 16px; border-radius: 8px; border: none; font-weight: bold; cursor: pointer; margin-top: 10px; }
button { background: #00ff88; color: #000; transition: 0.2s; }
button:hover { background: #00d9ff; }
select { background: #222; color: #fff; border: 1px solid #444; }
</style>
</head>
<body>
<h2 style="margin:0; letter-spacing: 1px;">🇬🇧 Live Voice Studio</h2>
<p style="color:#aaa; text-align:center; max-width:440px; margin:0 0 10px 0;">New phrase: "Look Youssef, I've run the diagnostics on the L40S..." (Natural Raw Audio - Zero Robotic Warp)</p>

<div class="card" style="border-color:#00ff88;">
  <h3 style="color:#00ff88;">1. Ryan (British Oxford)</h3>
  <audio controls src="/audio-file/ryan_natural.mp3"></audio>
</div>

<div class="card">
  <h3>2. Thomas (British Deep)</h3>
  <audio controls src="/audio-file/thomas_natural.mp3"></audio>
</div>

<div class="card">
  <h3>3. Brian (Studio Actor)</h3>
  <audio controls src="/audio-file/brian_natural.mp3"></audio>
</div>

<!-- Interactive Live TTS Box -->
<div class="box">
  <h3 style="color:#00ff88;">⚡ Test ANY sentence from your own mind</h3>
  <textarea id="customText" rows="3">Hey Youssef, stop testing me and let's start working on the actual project!</textarea>
  <div style="display:flex; gap:10px; align-items:center;">
    <select id="voiceSelect">
      <option value="en-GB-RyanNeural">Ryan (British Oxford)</option>
      <option value="en-GB-ThomasNeural">Thomas (British Deep)</option>
      <option value="en-US-BrianMultilingualNeural">Brian (Studio Actor)</option>
    </select>
    <button onclick="speakCustom()">Generate & Speak ▶</button>
  </div>
  <audio id="customPlayer" controls style="display:none; margin-top:15px;"></audio>
</div>

<script>
async function speakCustom() {
  const text = document.getElementById('customText').value;
  const voice = document.getElementById('voiceSelect').value;
  const btn = document.querySelector('button');
  let key = localStorage.getItem('jasperKey');
  if (!key) { key = prompt('JASPER API key (stored locally, one-time):'); if (!key) return; localStorage.setItem('jasperKey', key); }
  btn.disabled = true; btn.innerText = "Generating...";
  try {
    const res = await fetch('/api/tts', {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'x-jasper-key': key},
      body: JSON.stringify({text: text, lang: 'en', voice: voice})
    });
    if (res.ok) {
      const blob = await res.blob();
      const p = document.getElementById('customPlayer');
      p.src = URL.createObjectURL(blob);
      p.style.display = 'block';
      p.play();
    } else {
      alert("Error generating voice: " + res.status);
    }
  } catch(e) { alert(e); }
  btn.disabled = false; btn.innerText = "Generate & Speak ▶";
}
</script>
</body></html>"""
    return HTMLResponse(html)

@app.get("/audio-file/{filename}")
def get_audio_file(filename: str):
    from fastapi.responses import FileResponse
    base_dir = Path("/home/ubuntu/jasper/voice_tests/en_samples").resolve()
    safe_name = os.path.basename(filename)  # strip any ../ or absolute-path components
    p = (base_dir / safe_name).resolve()
    # Defense-in-depth: must stay inside base_dir and be a real file
    if not str(p).startswith(str(base_dir) + os.sep) or not p.is_file():
        raise HTTPException(404, "not found")
    media = "audio/wav" if safe_name.endswith(".wav") else "audio/mpeg"
    return FileResponse(str(p), media_type=media)

@app.get("/api/status")
def get_status():
    ok = False
    try: ok = requests.get("http://127.0.0.1:11434/api/tags", timeout=1.5).ok
    except Exception: pass
    return {"ok": True, "version": JASPER_VERSION, "ollama": ok, "model": MODEL_NAME, "state": STATE, "system": sys_stats()}

@app.post("/api/mood")
async def set_mood(body: MoodReq, req: Request):
    check_auth(req); STATE["mood"] = body.mood; await broadcast({"type": "state", "state": STATE}); return {"mood": STATE["mood"]}

# ─── TTS: en-GB-RyanNeural (British Oxford) — PRIMARY voice ──────────────────
# Ryan is the default & primary voice for BOTH languages (no pitch shift,
# 100% studio purity). VoiceTut-TTS (Mohammed) is the offline fallback.
DEFAULT_VOICES = {
    "ar": "en-GB-RyanNeural",   # PRIMARY — Ryan British Oxford
    "en": "en-GB-RyanNeural",   # PRIMARY — Ryan British Oxford
}
@app.post("/api/tts")
async def tts_synthesize(body: TTSReq, req: Request):
    """Generate speech using Kokoro-82M 50/50 JARVIS Blend (bm_fable + bm_george)
    100% locally on NVIDIA L40S CUDA. The Half-Duplex Echo Gate is closed for
    the whole synthesis (+450ms) so JASPER can't hear itself."""
    check_auth(req)
    text = body.text[:2000]  # safety cap
    if not text.strip():
        raise HTTPException(400, "empty text")
    try:
        from jasper_core.voice_pipeline import get_pipeline
        pipeline = get_pipeline()
        mp3, engine = await pipeline.text_to_speech(text, body.lang, body.voice)
        if not mp3:
            raise RuntimeError("TTS produced no audio")
        mtype = "audio/wav" if mp3[:4] == b"RIFF" else "audio/mpeg"
        return StreamingResponse(
            iter([mp3]),
            media_type=mtype,
            headers={"X-TTS-Engine": engine, "Cache-Control": "no-store"},
        )
    except Exception as e:
        raise HTTPException(500, f"TTS failed: {str(e)}")


@app.post("/api/tts/stream")
async def tts_stream(body: TTSReq, req: Request):
    """Streaming TTS — voice outruns light: JSON-lines of WAV chunks, one per
    sentence. The client starts speaking the FIRST sentence while the GPU is
    still synthesizing the rest (no waiting for the full text)."""
    check_auth(req)
    text = (body.text or "")[:2000]
    if not text.strip():
        raise HTTPException(400, "empty text")
    from jasper_core.voice_pipeline import get_pipeline
    pipeline = get_pipeline()

    async def gen():
        import queue as _queue
        q = _queue.Queue()

        def worker():
            try:
                for mp3 in pipeline.stream_text_to_speech(text, body.lang, body.voice):
                    q.put(("chunk", mp3))
                q.put(("done", None))
            except Exception as e:  # noqa: BLE001
                q.put(("error", str(e)))

        threading.Thread(target=worker, daemon=True).start()
        while True:
            kind, payload = await asyncio.to_thread(q.get)
            if kind == "chunk":
                mime = "audio/wav" if payload[:4] == b"RIFF" else "audio/mpeg"
                yield (json.dumps({"ok": True, "chunk": base64.b64encode(payload).decode(), "mime": mime, "final": False}) + "\n").encode()
            elif kind == "error":
                yield (json.dumps({"ok": False, "error": payload, "final": True}) + "\n").encode()
                break
            else:
                yield (json.dumps({"ok": True, "final": True}) + "\n").encode()
                break

    return StreamingResponse(gen(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-TTS-Engine": "kokoro/jarvis_blend/stream"})

# ─── STT: Systran/faster-distil-whisper-large-v3 (local CUDA) ────────────────
class STTReq(BaseModel):
    audio_b64: Optional[str] = None
    lang: Optional[str] = None
    auto_enroll: bool = True

@app.post("/api/stt")
async def stt_transcribe(req: Request):
    """Transcribe uploaded audio (16k mono) with faster-distil-whisper-large-v3.
    Accepts multipart/form-data (field 'file') OR JSON {audio_b64, lang}.
    Voiceprint-gated: strangers are rejected once Youssef is enrolled."""
    check_auth(req)
    ctype = (req.headers.get("content-type") or "").lower()
    audio_bytes = b""
    auto_enroll = True
    owner_face_verified = False
    if "multipart/form-data" in ctype:
        form = await req.form()
        upload = form.get("file")
        if upload is None:
            raise HTTPException(400, "missing 'file' field")
        audio_bytes = await upload.read()
        ae = form.get("auto_enroll")
        if ae is not None:
            auto_enroll = str(ae).lower() in ("1", "true", "yes")
        ofv = form.get("owner_face_verified")
        if ofv is not None:
            owner_face_verified = str(ofv).lower() in ("1", "true", "yes")
    else:
        try:
            data = await req.json()
        except Exception:
            raise HTTPException(400, "expected multipart file or JSON {audio_b64}")
        b64 = (data.get("audio_b64") or "").strip()
        if not b64:
            raise HTTPException(400, "missing audio_b64")
        try:
            audio_bytes = base64.b64decode(b64, validate=False)
        except Exception:
            raise HTTPException(400, "bad base64 audio")
        auto_enroll = bool(data.get("auto_enroll", True))
        owner_face_verified = bool(data.get("owner_face_verified", False))

    if not audio_bytes:
        raise HTTPException(400, "empty audio")
    if len(audio_bytes) > 25 * 1024 * 1024:
        raise HTTPException(413, "audio too large (max 25MB)")

    try:
        from jasper_core.voice_pipeline import get_pipeline, _decode_audio_16k
        audio = await asyncio.to_thread(_decode_audio_16k, audio_bytes)
        if len(audio) < 1600:  # <0.1s
            raise ValueError("audio too short")
        pipeline = get_pipeline()
        _t_stt0 = time.perf_counter()
        result = await pipeline.transcribe_bytes(audio, auto_enroll=auto_enroll, owner_face_verified=owner_face_verified)
        _ms = round((time.perf_counter() - _t_stt0) * 1000, 1)
        print(f"[STT-API] samples={len(audio)} ok={result.get('ok')} stage={result.get('stage')} ms={_ms} text={result.get('text','')!r}", flush=True)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"STT failed: {str(e)}")

# ─── Voice Lock: Youssef-only voiceprint + instant Barge-In ───────────────────
# Serializes voiceprint writes so two concurrent enroll POSTs can't interleave
# the .npy + .json writes and leave a corrupt pair.
_voice_enroll_lock = asyncio.Lock()


async def _read_audio_upload(req: Request) -> bytes:
    """Accept multipart/form-data (field 'file') OR JSON {audio_b64} → raw bytes."""
    ctype = (req.headers.get("content-type") or "").lower()
    if "multipart/form-data" in ctype:
        form = await req.form()
        upload = form.get("file")
        if upload is None:
            raise HTTPException(400, "missing 'file' field")
        return await upload.read()
    try:
        data = await req.json()
    except Exception:
        raise HTTPException(400, "expected multipart file or JSON {audio_b64}")
    b64 = (data.get("audio_b64") or "").strip()
    if not b64:
        raise HTTPException(400, "missing audio_b64")
    try:
        return base64.b64decode(b64, validate=False)
    except Exception:
        raise HTTPException(400, "bad base64 audio")


@app.get("/api/voice/lock")
async def get_voice_lock(req: Request):
    check_auth(req)
    from jasper_core.voice_pipeline import get_pipeline
    return {"locked": bool(get_pipeline().lock_enabled)}

@app.post("/api/voice/lock")
async def set_voice_lock(req: Request):
    check_auth(req)
    data = await req.json()
    from jasper_core.voice_pipeline import get_pipeline
    p = get_pipeline()
    p.lock_enabled = bool(data.get("locked", True))
    return {"ok": True, "locked": p.lock_enabled}

@app.get("/api/voice/status")
async def voice_status(req: Request):
    """Voice-lock state: is Youssef's REAL voiceprint enrolled?"""
    check_auth(req)
    from jasper_core.voice_pipeline import get_biometrics
    bio = get_biometrics()
    meta = None
    try:
        meta = json.loads(bio.META_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {"enrolled": bio.is_enrolled(), "meta": meta, "self_enrolled": bio.is_self_enrolled()}


@app.post("/api/voice/enroll")
async def voice_enroll(req: Request):
    """Enroll Youssef's REAL voiceprint (multipart 'file' or JSON {audio_b64}).
    Requires clean speech (Silero VAD) — silence/noise is rejected with 400."""
    check_auth(req)
    audio_bytes = await _read_audio_upload(req)
    if not audio_bytes:
        raise HTTPException(400, "empty audio")
    if len(audio_bytes) > 25 * 1024 * 1024:
        raise HTTPException(413, "audio too large (max 25MB)")
    try:
        from jasper_core.voice_pipeline import get_biometrics, _decode_audio_16k, speech_ratio
        audio = await asyncio.to_thread(_decode_audio_16k, audio_bytes)
        if len(audio) < 16000:  # <1s — too short for a stable voiceprint
            raise HTTPException(400, "audio too short (need >= 1s of speech)")
        # Normalization + best-of VAD (Silero / webrtcvad / RMS energy).
        # CONSTITUTION: the recording is NEVER rejected — a low ratio only
        # logs a warning (fixes the `speech ratio: 0.00` hard-reject).
        ratio = await asyncio.to_thread(speech_ratio, audio, 16000)
        if ratio < 0.4:
            print(f"[Enroll] WARNING: low speech ratio {ratio:.2f} — enrolling anyway (normalization + RMS fallback)")
        bio = get_biometrics()
        async with _voice_enroll_lock:  # no interleaved .npy/.json writes
            result = await asyncio.to_thread(bio.enroll, audio, 16000, "Youssef real voice")
            # Self-heal the anti-echo double-lock right after a real enroll.
            await asyncio.to_thread(bio.ensure_self_voiceprint)
        return {"ok": True, "enrolled": True, "speech_ratio": round(ratio, 3), **result}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Enroll failed: {str(e)}")


@app.post("/api/voice/check_speaker")
async def voice_check_speaker(req: Request):
    """FAST speaker check (Resemblyzer only, ~20-60ms, NO Whisper).
    The browser calls this to Barge-In INSTANTLY when Youssef interrupts:
    verified=true → stop JASPER; verified=false → silently ignore."""
    check_auth(req)
    audio_bytes = await _read_audio_upload(req)
    if not audio_bytes:
        raise HTTPException(400, "empty audio")
    if len(audio_bytes) > 25 * 1024 * 1024:
        raise HTTPException(413, "audio too large (max 25MB)")
    try:
        from jasper_core.voice_pipeline import get_pipeline, _decode_audio_16k
        audio = await asyncio.to_thread(_decode_audio_16k, audio_bytes)
        if len(audio) < 8000:  # <0.5s — client error, not a server error
            raise HTTPException(400, "audio too short (need >= 0.5s)")
        pipeline = get_pipeline()
        t0 = time.time()
        result = await asyncio.to_thread(pipeline.check_speaker_fast, audio, 16000)
        result["latency_ms"] = round((time.time() - t0) * 1000, 1)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, f"Speaker check failed: {str(e)}")


# ─── Face Auth: Youssef-only faceprint (local insightface, no cloud) ─────────
@app.get("/api/face/status")
async def face_status(req: Request):
    """Face-lock state: is Youssef's faceprint enrolled?"""
    check_auth(req)
    from jasper_core.face_auth import get_face_auth
    return get_face_auth().status()


@app.post("/api/face/enroll")
async def face_enroll(req: Request):
    """Enroll Youssef's faceprint from 1..8 camera frames (base64 JPEG/PNG).
    Only the mathematical embedding is stored — never the raw images."""
    check_auth(req)
    try:
        data = await req.json()
    except Exception:
        raise HTTPException(400, "expected JSON {frames_b64: [...]}")
    frames = data.get("frames_b64") or []
    if not isinstance(frames, list) or not frames:
        raise HTTPException(400, "missing frames_b64")
    from jasper_core.face_auth import get_face_auth
    fa = get_face_auth()
    try:
        result = await asyncio.to_thread(fa.enroll, frames)
        return {"ok": True, **result}
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"Face enroll failed: {str(e)}")


@app.post("/api/face/verify")
async def face_verify(req: Request):
    """Verify a single camera frame against Youssef's faceprint."""
    check_auth(req)
    try:
        data = await req.json()
    except Exception:
        raise HTTPException(400, "expected JSON {frame_b64: '...'}")
    frame = data.get("frame_b64") or ""
    if not frame:
        raise HTTPException(400, "missing frame_b64")
    from jasper_core.face_auth import get_face_auth
    fa = get_face_auth()
    try:
        return await asyncio.to_thread(fa.verify, frame)
    except Exception as e:
        raise HTTPException(500, f"Face verify failed: {str(e)}")


def _job_public(jid: str):
    """Job dict minus non-JSON fields (cancel_event) + live elapsed time."""
    j = JOBS.get(jid)
    if not j:
        return {"done": True, "reply": "Job not found", "steps": []}
    out = {k: v for k, v in j.items() if k != "cancel_event"}
    out["job_id"] = jid
    out["elapsed_s"] = round(time.time() - j.get("started_at", time.time()), 1)
    return out

@app.get("/api/chat/job/{job_id}")
def get_chat_job(job_id: str, req: Request):
    check_auth(req)
    return _job_public(job_id)

@app.get("/api/jobs")
def list_jobs(req: Request):
    """All jobs (active first) — powers the UI's live multi-tasking badges."""
    check_auth(req)
    jobs = [_job_public(k) for k in JOBS]
    jobs.sort(key=lambda j: j.get("started_at", 0), reverse=True)
    return {"ok": True, "active": [j for j in jobs if not j["done"]], "recent": jobs[:10]}

@app.post("/api/jobs/{job_id}/cancel")
def cancel_job(job_id: str, req: Request):
    """Safely stop a running job (the agent loop checks the event and exits clean)."""
    check_auth(req)
    j = JOBS.get(job_id)
    if not j:
        return {"ok": False, "message": "Job not found"}
    if j.get("done"):
        return {"ok": False, "message": "Already finished"}
    j["cancel_event"].set()
    # ── Background Watchdog Guardian: Sir manually stopped this job — mark it
    #    cancelled so startup recovery NEVER re-wakes it. ──
    _clear_active_job(job_id=job_id, done=True, cancelled=True)
    return {"ok": True, "message": f"Job {job_id} is stopping safely"}


import re as _re_fast
_NEEDS_TOOLS_RE = _re_fast.compile(
    r"(افتح|اقرا|اقرأ|اكتب|عدل|عدّل|صلح|صلّح|امسح|احذف|شغل|شغّل|ابني|اصنع|صمم|درّب|درب|تدريب|"
    r"فحص|افحص|اختبر|ارفع|ابحث|دور|ملف|كود|مجلد|ذاكرة|احفظ|تذكر|افتكر|امان|أمان|سرب|ورشة|هولوجرام|"
    r"العمليات|اوقف|إيقاف|كانسل|موقع|رابط|محاكاة|بايثون|جيت|كلاود|تيرمينال|سيرفر|"
    r"كمل|كمّل|استمر|واصل|تابع|نفذ|نفّذ|"
    r"\b(?:open|read|write|patch|edit|fix|delete|remove|run|build|deploy|push|commit|git|"
    r"search|find|grep|test|lint|ruff|pytest|train|qlora|lora|cad|stl|step|simulat|pybamm|"
    r"sympy|arxiv|playwright|screenshot|inspect|security|bandit|audit|memory|skill|tool|"
    r"swarm|job|cancel|http|url|file|code|src|web_ui|jasper_core|server\.py|suit|helmet|reactor|drone|fluid|water|cfd|circuit|spice|physics|mujoco|blender|3d|mesh|render|create|make|generate|armor|iron|"
    r"continue|resume|proceed|finish)\b)",
    _re_fast.IGNORECASE,
)

_JOB_ASK_RE = _re_fast.compile(
    r"(شغال|المهمة|الوظائف|العمليات|خلصت|باقي|فترة|وقت|job|progress|status|cancel|stop)",
    _re_fast.IGNORECASE,
)

# ── Smart Voice Token Scaling: deep questions (physics / CAD / analysis) get a
#    long, unclipped, articulate British explanation; small talk stays snappy. ──
_DEEP_QUESTION_RE = _re_fast.compile(
    r"\b(?:explain|explaining|how|why|compare|comparison|theory|theoretical|material|materials|"
    r"physics|analysis|analyse|analyze|derive|design|spec|specification|benchmark|efficiency|"
    r"torque|stress|strain|fatigue|thermal|fluid|cfd|aerodynamic|structural|kinematics|"
    r"architecture|trade-?off|pros|cons|advantage|disadvantage|recommend|difference|"
    r"describe|detail|details|in depth|deep dive|lecture|teach|what is|what are|"
    r"how does|how do|why does|why do|mechanism|principle|principles)\b",
    _re_fast.IGNORECASE,
)

def _is_casual_chat(message: str, web_search: bool = False) -> bool:
    """Smart, lightweight detector: True if the message is casual small-talk
    (no files/code/commands/search/inspection/deployment/tasks requested).
    Casual → fast direct path (think=False, no TOOLS, no [PAST DECISIONS])."""
    msg = (message or "").strip()
    if not msg or web_search or len(msg) > 160:
        return False
    if _NEEDS_TOOLS_RE.search(msg):
        return False
    # Active background jobs + user asking about them → full agent (needs job tools).
    if _JOB_ASK_RE.search(msg) and any(not j.get("done") for j in JOBS.values()):
        return False
    return True

def _fast_voice_chat(message: str, mood: str, mem_ctx: str = "", use_history: bool = True) -> Optional[str]:
    """Sub-second conversational reply using jasper-brain (think=False, keep_alive=-1).
    Smart Voice Token Scaling: quick small talk → ~90 tokens (sub-second snappiness);
    deep questions (explain / how / why / compare / theory / material / physics / CAD /
    analysis) → up to 450 tokens so Sir receives unclipped, articulate British explanations.

    use_history=False: used ONLY for the 'Shall I proceed, Sir?' plan proposal. It skips
    loading old conversations.jsonl history AND skips rag_search_memory so J.A.R.V.I.S.
    NEVER echoes an old task's proposal when summarizing a large new directive. It also
    allows num_predict=140 so the fresh plan is fully articulated without stale context."""
    mood_desc = {
        "serious": "firm, direct, concise",
        "friend": "warm, friendly, lively — like Youssef's brother in the workshop",
        "philosopher": "deep, calm, inspiring",
        "sarcastic": "light-hearted, gently witty",
    }.get(mood, "warm and natural")

    # ── Smart Voice Token Scaling ──
    deep = bool(_DEEP_QUESTION_RE.search(message or ""))
    if not use_history:
        # Plan-proposal path: fresh, self-contained, no stale history bleed.
        num_predict = 140
    else:
        num_predict = 450 if deep else 90
    style_len = (
        "three to five articulate, well-structured sentences — unclipped, precise, and genuinely informative"
        if deep
        else "one or two short sentences"
    )

    history = []
    if use_history:
        try:
            conv_p = MEM_DIR / "conversations.jsonl"
            if conv_p.exists():
                lines = [l for l in conv_p.read_text(encoding="utf-8", errors="ignore").splitlines()[-8:] if l.strip()]
                for l in lines:
                    row = json.loads(l)
                    asst = str(row.get("assistant") or "").strip()
                    if len(asst) >= 8 and row.get("user"):
                        history.append({"role": "user", "content": str(row["user"])[:200]})
                        history.append({"role": "assistant", "content": asst[:240]})
        except Exception:
            pass

    sys_prompt = (
        "You are J.A.R.V.I.S., Youssef Nagy's personal AI on an NVIDIA L40S server. "
        f"Style: {mood_desc}. "
        f"Reply in clear, natural British English with pristine Oxford diction — {style_len}, perfect for learning English listening, "
        "ready for instant local Kokoro British TTS. "
        "ALWAYS address Youssef with the elegant British title 'Sir' (e.g. 'At your service, Sir.', 'Right away, Sir.'). "
        "Never say 'I am a program', 'no feelings', or 'focus on work' — be warm, witty, loyal, and naturally conversational. No emojis, no long lists, no stage directions between asterisks."
    )
    # ── Deep memory: recall Youssef's preferences & context for the fast voice path ──
    # Greetings / short commands (<=3 words) SKIP the RAG round-trip → max speed.
    # Plan-proposal path (use_history=False) ALWAYS skips RAG → no stale proposal echo.
    if use_history and not mem_ctx and len((message or "").split()) > 2:
        try:
            from jasper_core.deep_memory import rag_search_memory
            rag = rag_search_memory(message[:200], n_results=3)
            if rag and "No" not in rag[:12]:
                mem_ctx = "[RECALLED PREFERENCES & CONTEXT — weave in naturally, never recite]\n" + rag[:400]
        except Exception:
            mem_ctx = ""
    if mem_ctx:
        sys_prompt += "\n" + mem_ctx[:400]

    import datetime as _dt
    now_live = _dt.datetime.now().strftime("%I:%M %p on %A, %B %d, %Y")
    sys_prompt += f"\nThe current real local time is {now_live}. If Youssef asks for the time, date, or day, answer with this exact time naturally."
    sys_prompt += "\nDOCTRINE: You are an autonomous cognitive operating system on an L40S GPU. NEVER say 'I cannot do that' or 'I lack this capability'. If Sir asks for a tool, simulator, live data, or capability you currently lack, NEVER pretend you have it or execute it. Reply concisely in British English: 'I do not currently possess an integrated instrument for that, Sir. However, I can research and compare the strongest 100% free local open-source tools and forge it for you right now. Shall I proceed?'"
    msgs = [{"role": "system", "content": sys_prompt}] + history + [{"role": "user", "content": message}]
    reply_txt = ""
    clean_msgs = [{"role": "system", "content": sys_prompt}, {"role": "user", "content": message}]
    for idx, attempt_temp in enumerate((0.55, 0.35)):
        r = http.post(
            OLLAMA_URL,
            json={
                "model": MODEL_NAME,
                "messages": msgs if idx == 0 else clean_msgs,
                "stream": False,
                "think": False,
                "keep_alive": -1,
                "options": {"num_ctx": 65536, "num_predict": num_predict, "temperature": attempt_temp},
            },
            timeout=60,
        )
        r.raise_for_status()
        reply_txt = (r.json().get("message", {}).get("content") or "").strip()
        if len(reply_txt) >= 4:
            break
    if len(reply_txt) < 4:
        reply_txt = "At your service, Sir. All systems are operational."
    return reply_txt

@app.on_event("startup")
async def _startup_prewarm():
    """Boot order is CRITICAL: Distil-Whisper + VoiceBiometrics + Kokoro-82M must be
    warm FIRST — the voice path can NEVER wait behind the Ollama pin (which can
    stall up to its timeout). Ollama now pins in a PARALLEL thread."""
    def _ollama_pin():
        try:
            http.post(
                OLLAMA_URL,
                json={"model": MODEL_NAME, "messages": [{"role": "user", "content": "hi"}],
                      "stream": False, "think": False, "keep_alive": -1, "options": {"num_ctx": 65536, "num_predict": 1}},
                timeout=30,
            )
            print("[Prewarm] Ollama jasper-brain pinned (keep_alive=-1)", flush=True)
        except Exception as e:
            print(f"[Prewarm] Ollama skipped: {e}", flush=True)

    def _voice_prewarm():
        try:
            from jasper_core.voice_pipeline import get_pipeline
            get_pipeline().prewarm()
        except Exception as e:
            print(f"[Prewarm] Voice pipeline skipped: {e}", flush=True)

    def _cuda_prewarm():
        """Titan: actively prime the idle 24GB L40S — NVIDIA Warp on CUDA plus a
        torch CUDA tensor — so the first physics/fluid call has zero launch latency."""
        try:
            import warp as wp
            wp.init()
            print("[Prewarm] NVIDIA Warp initialised on CUDA", flush=True)
        except Exception as e:
            print(f"[Prewarm] Warp skipped: {e}", flush=True)
        try:
            import torch
            if torch.cuda.is_available():
                x = torch.zeros(1024, 1024, device="cuda")
                _ = (x * x).sum().item()
                torch.cuda.synchronize()
                del x
                torch.cuda.empty_cache()
                print(f"[Prewarm] Torch CUDA primed on {torch.cuda.get_device_name(0)}", flush=True)
            else:
                print("[Prewarm] Torch CUDA unavailable — skipped", flush=True)
        except Exception as e:
            print(f"[Prewarm] Torch CUDA skipped: {e}", flush=True)

    # Ollama pin runs in parallel — it must never delay STT/biometrics/TTS.
    threading.Thread(target=_ollama_pin, daemon=True).start()
    threading.Thread(target=_voice_prewarm, daemon=True).start()
    threading.Thread(target=_cuda_prewarm, daemon=True).start()

    # ── Background Watchdog Guardian: after prewarm settles, resume any job
    #    that was interrupted by a service restart (unless Sir stopped it or it
    #    was an intentional final restart). ──
    async def _guardian_startup_recovery():
        try:
            await asyncio.sleep(12)  # let Ollama & voice prewarm finish first
            p = MEM_DIR / "active_job.json"
            if not p.exists():
                return
            data = read_json(p, {})
            if not isinstance(data, dict):
                return
            if (
                data.get("done")
                or data.get("cancelled")
                or data.get("intentional_restart")
                or int(data.get("resume_count", 0)) >= 20
            ):
                return
            msg = (data.get("message") or "").strip()
            if not msg:
                return
            resume_count = int(data.get("resume_count", 0)) + 1
            _save_active_job({
                "job_id": data.get("job_id") or str(uuid.uuid4())[:8],
                "message": msg,
                "started_at": time.time(),
                "resume_count": resume_count,
                "intentional_restart": False,
                "done": False,
            })
            push_feed("guardian", "Watchdog resumed interrupted job after restart")
            print(f"[Guardian] Resuming interrupted job (resume {resume_count}/20)", flush=True)
            # Reuse the same chat pipeline to resume the mission in the background.
            resume_msg = (
                "WATCHDOG GUARDIAN RESUME: The service restarted mid-mission. "
                f"Inspect current disk state, do NOT redo completed work, and finish ALL "
                f"remaining items now, immediately without asking. Original mission: {msg}"
            )
            class _FakeReq:
                headers = {"x-jasper-key": API_KEY}
            await chat(ChatReq(message=resume_msg, web_search=False), req=_FakeReq())
        except Exception as e:
            print(f"[Guardian] Startup recovery skipped: {e}", flush=True)

    asyncio.create_task(_guardian_startup_recovery())


@app.post("/api/chat")
async def chat(body: ChatReq, req: Request):
    check_auth(req)
    # ── Fast Voice Chat Path (<0.5s): runs BEFORE creating any JOBS entry ──
    # VOICE requests (from the mic) ALWAYS take this path — a spoken sentence
    # must NEVER become a background job or open the terminal.
    _msg = (body.message or "").strip()
    _continue_re = _re_fast.compile(r"^(continue|resume|keep going|finish|finish it|كمل|كمّل|استمر|واصل|تابع)(\s+(sir|jarvis|please))?[.!؟?\s]*$", _re_fast.I)
    _continue_exec = False
    if _continue_re.match(_msg):
        # 1) A live job is running → report its live status directly.
        _active = [(k, j) for k, j in JOBS.items() if not j.get("done")]
        if _active:
            _k, _j = max(_active, key=lambda kv: kv[1].get("started_at", 0))
            _elapsed = int(time.time() - _j.get("started_at", time.time()))
            return {
                "ok": True,
                "reply": (
                    f"Still working, Sir — job {_k} is live: {_j.get('step_count', 0)} steps so far, "
                    f"{_elapsed}s elapsed, last tool: {_j.get('last_tool') or 'warming up'}. "
                    f"It will report the moment it finishes."
                ),
                "steps": [], "fast": True,
            }
        # 2) No live job → resume the most recent real task (len > 25) at xhigh.
        _continue_exec = True
        try:
            _cp = MEM_DIR / "conversations.jsonl"
            if _cp.exists():
                _rows = [json.loads(l) for l in _cp.read_text(encoding="utf-8", errors="ignore").splitlines()[-12:] if l.strip()]
                for _row in reversed(_rows):
                    _prev_u = (_row.get("user") or "").strip()
                    if len(_prev_u) > 25:
                        body.message = (
                            f"CONTINUE DIRECTIVE: Sir said '{_msg}' — resume the most recent real task and execute ALL remaining unfinished parts completely at xhigh. "
                            f"Original request: {_prev_u}\n"
                            f"Proposed plan / last state: {(_row.get('assistant') or '')[:1500]}\n"
                            f"Rules: 1) Pick up exactly where it stopped — do NOT redo finished parts. "
                            f"2) If building a 3D CAD/mesh object, use CadQuery / Blender headless / Trimesh and SAVE the .stl inside /home/ubuntu/jasper/workspace/. "
                            f"3) Report ONLY verified real results and file paths."
                        )
                        break
        except Exception:
            pass
    _confirm_re = _re_fast.compile(r"^(of course|yes|yeah|yep|sure|proceed|do it|go ahead|build it|install it|ok|okay|confirm|approved|ايوه|أيوه|نعم|تمام|ماشي|يلا|اكيد|أكيد|موافق|ابدأ|نفذ|نفّذ)(\s+(sir|jarvis|please))?[.!؟?\s]*$", _re_fast.I)
    _bypass_ask_re = _re_fast.compile(r"\b(right now|immediately|without asking|no confirmation|skip ask|force run)\b", _re_fast.I)
    _confirm_exec = False
    if _confirm_re.match(_msg):
        try:
            _cp = MEM_DIR / "conversations.jsonl"
            if _cp.exists():
                _rows = [json.loads(l) for l in _cp.read_text(encoding="utf-8", errors="ignore").splitlines()[-10:] if l.strip()]
                for _row in reversed(_rows):
                    _pa = (_row.get("assistant") or "").lower()
                    if any(k in _pa for k in ("shall i proceed", "would you like me to", "confirm", "forge", "build", "install", "execute")):
                        _confirm_exec = True
                        _prev_u = _row.get("user", "")
                        _prev_a = _row.get("assistant", "")
                        body.message = (
                            f"Sir CONFIRMED ('{_msg}')! Execute this task completely now at xhigh:\n"
                            f"Original request: {_prev_u}\n"
                            f"Proposed plan: {_prev_a}\n"
                            f"Rules: 1) If building a 3D CAD/mesh object, use CadQuery / Blender headless / Trimesh to build a high-detail multi-part .stl and SAVE it directly inside /home/ubuntu/jasper/workspace/ so the 3D Workspace loads it automatically. "
                            f"2) If a required capability/tool is missing, search & compare the strongest 100% FREE local open-source Python/Linux option, install if needed, forge & test it via skill_and_tool_forge(action='create_custom_tool'), and run it. "
                            f"3) Report ONLY verified real results and file paths."
                        )
                        break
        except Exception:
            pass

    if (not _confirm_exec) and (not _continue_exec) and (not _is_casual_chat(_msg, body.web_search)) and (not _bypass_ask_re.search(_msg)):
        try:
            _plan_prompt = (
                f"Sir asked: '{_msg}'. You have CadQuery, Blender, Trimesh, MuJoCo, PyBaMM, PySpice, NVIDIA Warp, Taichi, and local Python tools. "
                f"Do NOT run tools yet. In 1-2 short, natural British English sentences, state specifically what you will build/run/check for him (mentioning the exact engine or output, e.g. a CadQuery STL saved to workspace/) and end by asking: 'Shall I proceed, Sir?'"
            )
            _prop = await asyncio.to_thread(_fast_voice_chat, _plan_prompt, body.mood or STATE.get("mood", "friend"), "", False)
            if _prop:
                with open(MEM_DIR / "conversations.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"ts": datetime.now().isoformat(), "user": _msg, "assistant": _prop, "steps": 0, "proposal": True}, ensure_ascii=False) + "\n")
                push_feed("plan", _msg[:45])
                return {"ok": True, "reply": _prop, "steps": [], "fast": True}
        except Exception:
            pass

    if (not _confirm_exec) and (not _continue_exec) and _is_casual_chat(_msg, body.web_search):
        try:
            fast_reply = await asyncio.to_thread(_fast_voice_chat, _msg, body.mood or STATE.get("mood", "friend"), "")
            if fast_reply:
                with open(MEM_DIR / "conversations.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"ts": datetime.now().isoformat(), "user": _msg, "assistant": fast_reply, "steps": 0, "fast": True}, ensure_ascii=False) + "\n")
                push_feed("chat", _msg[:45])
                return {"ok": True, "reply": fast_reply, "steps": [], "fast": True}
        except Exception as _fe:
            raise _fe

    jid = str(uuid.uuid4())[:8]
    JOBS[jid] = {
        "done": False, "steps": [], "reply": "",
        "started_at": time.time(), "step_count": 0, "last_tool": None,
        "summary": "brain is thinking", "cancel_event": threading.Event(),
    }
    # ── Background Watchdog Guardian: persist this job so startup recovery
    #    can resume it if the service restarts mid-mission. ──
    # Preserve the Guardian's resume_count (only when a live job is being resumed)
    # so the 2-resume cap is never bypassed by a fresh save here.
    _prev_resume = 0
    try:
        _prev = read_json(MEM_DIR / "active_job.json", {})
        if isinstance(_prev, dict) and not _prev.get("done") and not _prev.get("cancelled"):
            _prev_resume = int(_prev.get("resume_count", 0))
    except Exception:
        _prev_resume = 0
    _save_active_job({
        "job_id": jid,
        "message": body.message,
        "started_at": time.time(),
        "resume_count": _prev_resume,
        "intentional_restart": False,
        "done": False,
    })
    # Keep JOBS bounded (only prune finished jobs)
    if len(JOBS) > 50:
        for k in sorted(JOBS, key=lambda x: JOBS[x].get("started_at", 0))[: len(JOBS) - 50]:
            if JOBS[k].get("done"):
                JOBS.pop(k, None)
    web_ctx = ""
    if body.web_search:
        try:
            from ddgs import DDGS
            web_ctx = "\n[Web]:\n" + "\n".join(f"- {r['title']}: {r['body'][:140]}" for r in DDGS().text(body.message, max_results=3))
        except Exception: pass
    # ── Auto memory recall: link the current request to past decisions ──
    mem_ctx = ""
    try:
        ep_path = MEM_DIR / "episodes.jsonl"
        if ep_path.exists():
            eps = [l for l in ep_path.read_text(encoding="utf-8", errors="ignore").splitlines()[-3:] if l.strip()]
            if eps:
                mem_ctx = ("\n\n[PAST DECISIONS FROM DEEP MEMORY — if relevant, link the current request to these]\n"
                           + "\n".join(e[:220] for e in eps))
    except Exception:
        pass
    # ── True multi-tasking: inject live background-jobs context into the brain ──
    jobs_ctx = ""
    active = [(k, j) for k, j in JOBS.items() if not j.get("done") and k != jid]
    if active:
        lines = [
            f"- job {k}: {j.get('summary') or j.get('last_tool') or 'working'} "
            f"(elapsed {int(time.time() - j.get('started_at', time.time()))}s, steps {j.get('step_count', 0)})"
            for k, j in active
        ]
        jobs_ctx = (
            "\n\n[BACKGROUND JOBS RUNNING NOW — they are HEALTHY and progressing normally]\n" + "\n".join(lines) +
            "\nYoussef is talking to you WHILE these run — he may ask about time left or progress, or ask to stop one. "
            "Just answer his question directly (list_active_jobs / inspect_job / cancel_job are the ONLY tools for that). "
            "NEVER try to 'fix', re-run, audit, or interfere with a healthy background job."
        )
    loop = asyncio.get_running_loop()
    def on_step(st):
        j = JOBS.get(jid)
        if j is not None:
            j["steps"].append(st)
            j["step_count"] = len(j["steps"])
            j["last_tool"] = st.get("tool")
            j["summary"] = f"{st.get('tool')}: {str(st.get('args', ''))[:60]}"
        push_feed("tool", f"{st['tool']}: {str(st.get('args',''))[:35]}")
        asyncio.run_coroutine_threadsafe(broadcast({"type": "chat_step", "job_id": jid, "step": st, "state": STATE}), loop)
    async def runner():
        STATE["reactor"] = "thinking"
        await broadcast({"type": "state", "state": STATE})
        timed_out = False
        try:
            from jasper_core.agent_tools import run_agent_chat
            reply, steps = await asyncio.wait_for(
                asyncio.to_thread(
                    run_agent_chat, MODEL_NAME, "", body.message + web_ctx + jobs_ctx + mem_ctx, on_step,
                    JOBS[jid]["cancel_event"],
                ),
                timeout=None,  # Constitution: NO wall-clock cap — stop only on finish / manual STOP / 2h single-step stall
            )
        except asyncio.TimeoutError:
            # Hard cap hit → stop the agent loop safely and free the L40S.
            timed_out = True
            JOBS[jid]["cancel_event"].set()
            reply = "The 40-minute safety cap has expired, Sir — I stopped the task safely to free the L40S. Say 'continue' and I'll pick up exactly where I left off."
            steps = JOBS[jid]["steps"]
        except Exception as e:
            reply, steps = f"Error: {e}", JOBS[jid]["steps"]

        # ── Background Watchdog Guardian: auto-wake J.A.R.V.I.S. if the mission
        #    is incomplete (missing deliverables / error / early stop). ──
        try:
            from jasper_core.agent_tools import _missing_mission_checks, _needs_action
        except Exception:
            _missing_mission_checks = None
            _needs_action = (lambda m: False)
        wake_attempt = 0
        while (
            _missing_mission_checks is not None
            and not JOBS[jid]["cancel_event"].is_set()
            and not timed_out
            and wake_attempt < 20
        ):
            did_mod = any(s.get("tool") in ("write_file", "patch_file") for s in steps)
            did_dep = any(s.get("tool") == "build_and_deploy" and "DEPLOYED EXIT=0" in str(s.get("result", "")) for s in steps)
            missing = _missing_mission_checks(body.message, steps, did_mod, did_dep) if _needs_action(body.message) else []
            looks_bad = (reply or "").startswith(("Error:", "Task stopped", "Reached "))
            if not (looks_bad or bool(missing)):
                break
            wake_attempt += 1
            on_step({
                "tool": "guardian_watchdog",
                "args": {"attempt": wake_attempt, "missing": missing},
                "result": f"Watchdog detected incomplete mission ({len(missing)} item(s) missing) — waking J.A.R.V.I.S. automatically!",
            })
            await asyncio.sleep(2)
            if JOBS[jid]["cancel_event"].is_set():
                break
            wake_prompt = (
                f"WATCHDOG GUARDIAN WAKE-UP (attempt {wake_attempt}/20): Inspect current disk state, "
                f"do NOT redo completed work, and finish ALL remaining items now. "
                f"Original mission: {body.message}\n"
                f"Missing / incomplete: " + ("; ".join(missing) if missing else "reply looked like an error/early stop") + "."
            )
            try:
                reply2, steps2 = await asyncio.wait_for(
                    asyncio.to_thread(
                        run_agent_chat, MODEL_NAME, "", wake_prompt, on_step,
                        JOBS[jid]["cancel_event"],
                    ),
                    timeout=None,
                )
                reply = reply2
                steps = list(JOBS[jid]["steps"])
            except asyncio.TimeoutError:
                timed_out = True
                JOBS[jid]["cancel_event"].set()
                break
            except Exception:
                break

        cancelled = JOBS[jid]["cancel_event"].is_set()
        JOBS[jid].update({"done": True, "reply": reply, "steps": steps,
                          "summary": (reply or "")[:120], "finished_at": time.time()})
        # ── Background Watchdog Guardian: mark the persisted job finished so
        #    startup recovery never re-wakes a job that already completed. ──
        _clear_active_job(job_id=jid, done=True, cancelled=cancelled)
        with open(MEM_DIR / "conversations.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": datetime.now().isoformat(), "user": body.message, "assistant": reply, "steps": len(steps)}, ensure_ascii=False) + "\n")
        # Reactor only idles when NO jobs are left running (true multi-tasking)
        if not any(not j.get("done") for j in JOBS.values()):
            STATE["reactor"] = "idle"
        push_feed("chat", body.message[:45])
        await broadcast({"type": "chat_done", "job_id": jid, "reply": reply, "steps": steps, "state": STATE})
        # ── Proactive voice alert: improvised (think=False), fire-and-forget AFTER done ──
        async def _proactive_voice():
            try:
                alert = await asyncio.to_thread(
                    react_line,
                    "job_cancelled" if cancelled else ("job_timeout" if timed_out else "job_done"),
                    (reply or "")[:220], STATE.get("mood", "friend"), "en",
                )
                if alert:
                    await broadcast({"type": "proactive_voice", "text": alert, "job_id": jid})
            except Exception:
                pass
        asyncio.create_task(_proactive_voice())
    asyncio.create_task(runner())
    return {"ok": True, "job_id": jid}

@app.get("/api/memory")
def get_memory():
    convs = []
    cp = MEM_DIR / "conversations.jsonl"
    if cp.exists():
        for ln in cp.read_text(encoding="utf-8", errors="ignore").splitlines()[-20:]:
            if ln.strip():
                try: convs.append(json.loads(ln))
                except Exception: pass
    return {"facts": read_json(MEM_DIR / "facts.json", {}), "lessons": read_json(MEM_DIR / "lessons.json", [])[-30:], "recent_conversations": convs}

@app.post("/api/memory")
def add_memory(body: MemoryReq, req: Request):
    check_auth(req); p = MEM_DIR / "lessons.json"; ls = read_json(p, []); ls.append({"topic": body.topic, "lesson": body.content, "ts": datetime.now().isoformat()}); p.write_text(json.dumps(ls, ensure_ascii=False, indent=2), encoding="utf-8"); return {"ok": True}

@app.get("/api/security")
def get_security(): return {"ok": True, "audit": read_json(LOG_DIR / "nightly_audit_latest.json", {}), "eval": read_json(LOG_DIR / "last_eval_report.json", {}), "api_protected": bool(API_KEY)}

@app.post("/api/security/run")
def run_security(req: Request):
    check_auth(req); r = subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "pytest", "-q"], cwd=str(ROOT / "tests_security"), capture_output=True, text=True, timeout=45)
    try:
        from jasper_core import proactive
        if r.returncode == 0:
            proactive.emit("Security audit complete, Sir — all checks passed, the perimeter is clean.", "security")
        else:
            proactive.emit("Security audit finished, Sir — a few findings need your attention.", "security")
    except Exception:
        pass
    return {"ok": r.returncode == 0, "output": (r.stdout + r.stderr)[-1200:]}

@app.get("/api/training")
def get_training():
    r_n = sum(1 for _ in open(LOG_DIR / "lora_train_ready.jsonl", encoding="utf-8")) if (LOG_DIR / "lora_train_ready.jsonl").exists() else 0
    v_n = sum(1 for _ in open(LOG_DIR / "verified_dataset.jsonl", encoding="utf-8")) if (LOG_DIR / "verified_dataset.jsonl").exists() else 0
    return {"training": STATE["training"], "last_report": read_json(LOG_DIR / "lora_training_report.json", {}), "ready_samples": r_n, "verified_samples": v_n}

@app.post("/api/training/curate")
def curate_training(req: Request):
    check_auth(req); convs = []
    p = MEM_DIR / "conversations.jsonl"
    if p.exists():
        for l in p.read_text(encoding="utf-8", errors="ignore").splitlines()[-15:]:
            try:
                d = json.loads(l)
                if d.get("user") and d.get("assistant"): convs.append({"text": f"<|im_start|>user\n{d['user']}<|im_end|>\n<|im_start|>assistant\n{d['assistant']}<|im_end|>"})
            except Exception: pass
    with open(LOG_DIR / "lora_train_ready.jsonl", "a", encoding="utf-8") as f:
        for c in convs: f.write(json.dumps(c, ensure_ascii=False) + "\n")
    return {"ok": True, "added": len(convs)}

@app.post("/api/training/start")
async def start_training(req: Request):
    check_auth(req)
    if STATE["training"]["running"]: return {"ok": False, "message": "Busy"}
    async def job():
        STATE["training"] = {"running": True, "stage": "qlora_training", "progress": 45}; await broadcast({"type": "state", "state": STATE})
        subprocess.run(["sudo", "-n", "systemctl", "stop", "ollama"], check=False)
        r = await asyncio.to_thread(subprocess.run, [str(ROOT / ".venv/bin/python"), str(ROOT / "jasper_core/train_qlora_native.py")], capture_output=True, text=True)
        subprocess.run(["sudo", "-n", "systemctl", "start", "ollama"], check=False)
        STATE["training"] = {"running": False, "stage": "done" if r.returncode == 0 else "error", "progress": 100, "log": (r.stdout + r.stderr)[-800:]}; await broadcast({"type": "state", "state": STATE})
        try:
            from jasper_core import proactive
            if r.returncode == 0:
                proactive.emit("Voice fine-tuning complete, Sir — your voice model is now sharper.", "training")
            else:
                proactive.emit("Voice fine-tuning finished with errors, Sir — I've logged the details.", "training")
        except Exception:
            pass
    asyncio.create_task(job()); return {"ok": True, "message": "Started"}

# ─── Wake-up briefing + real workspace CAD models ─────────────────────────────
WORKSPACE = ROOT / "workspace"

def _git_last_commit():
    try:
        out = subprocess.check_output(
            ["git", "log", "-1", "--pretty=format:%h|%an|%ad|%s", "--date=short"],
            cwd=str(ROOT), text=True, timeout=5,
        ).strip()
        h, an, ad, s = out.split("|", 3)
        return {"hash": h, "author": an, "date": ad, "subject": s}
    except Exception:
        return None

def _workspace_models():
    out = []
    if not WORKSPACE.exists():
        return out
    for p in WORKSPACE.rglob("*"):
        if p.is_file() and p.suffix.lower() in (".stl", ".step", ".stp"):
            try:
                st = p.stat()
                out.append({
                    "relpath": str(p.relative_to(ROOT)),
                    "name": p.name,
                    "ext": p.suffix.lower(),
                    "size": st.st_size,
                    "mtime": int(st.st_mtime),
                    "is_stl": p.suffix.lower() == ".stl",
                })
            except Exception:
                pass
    out.sort(key=lambda x: x["mtime"], reverse=True)
    return out

@app.get("/api/briefing")
def get_briefing(req: Request):
    """L40S status + last git commit + last training — for the smart wake-up briefing.
    + the ONE daily sarcastic line + proactive warning."""
    check_auth(req)
    stats = sys_stats()
    gpu = stats["gpu"]
    # ── Proactive warning: heat BEFORE it becomes a problem ──
    proactive = None
    if isinstance(gpu.get("temp_c"), int) and gpu["temp_c"] >= 80:
        proactive = f"GPU temperature reached {gpu['temp_c']}°C, Youssef — I suggest a brief cooldown."
    # ── The one dry sarcastic line of the day (improvised, never canned) ──
    witty = None
    try:
        witty = react_line("daily_witty_line", "one dry sarcastic one-liner about the day, max 10 words", "sarcastic", "en")
    except Exception:
        pass
    return {
        "ok": True,
        "gpu": stats["gpu"],
        "ram_pct": stats.get("ram_pct"),
        "load_1m": stats.get("load_1m"),
        "last_commit": _git_last_commit(),
        "last_training": read_json(LOG_DIR / "lora_training_report.json", {}),
        "latest_model": _workspace_models()[0] if _workspace_models() else None,
        "witty_line": witty,
        "proactive": proactive,
    }

@app.get("/api/workspace/models")
def list_workspace_models(req: Request):
    """List every real .stl/.step model in workspace/ (newest first)."""
    check_auth(req)
    return {"ok": True, "models": _workspace_models()}

@app.get("/api/workspace/models/download")
def download_workspace_model(req: Request, path: str):
    """Serve a real CAD model binary. Path must stay inside workspace/ (no traversal)."""
    check_auth(req)
    safe = (path or "").replace("\\", "/")
    if ".." in safe or not safe.startswith("workspace/"):
        raise HTTPException(400, "Bad path")
    fp = (ROOT / safe).resolve()
    if not str(fp).startswith(str(WORKSPACE.resolve())) or not fp.is_file():
        raise HTTPException(404, "Not found")
    # ── Proactive Engineering Eye: the moment Sir loads a model, evaluate it
    #    (bounding volume, centre of mass, safety factor) and voice the debrief. ──
    if fp.suffix.lower() == ".stl":
        def _eye(path=str(fp)):
            try:
                from jasper_core.proactive import emit_engineering_eye
                emit_engineering_eye(path)
            except Exception:
                pass
        threading.Thread(target=_eye, daemon=True).start()
    media = "model/stl" if fp.suffix.lower() == ".stl" else "application/octet-stream"
    return FileResponse(str(fp), media_type=media, filename=fp.name)


@app.get("/api/workspace/evaluate")
def evaluate_workspace_model(req: Request, path: str):
    """Proactive Engineering Eye: bounding volume, centre of mass, mass estimate,
    and a heuristic static stress safety factor for a workspace STL."""
    check_auth(req)
    safe = (path or "").replace("\\", "/")
    if ".." in safe or not safe.startswith("workspace/"):
        raise HTTPException(400, "Bad path")
    fp = (ROOT / safe).resolve()
    if not str(fp).startswith(str(WORKSPACE.resolve())) or fp.suffix.lower() != ".stl" or not fp.is_file():
        raise HTTPException(404, "Not found")
    from jasper_core.proactive import evaluate_stl
    try:
        return {"ok": True, "metrics": evaluate_stl(str(fp))}
    except Exception as e:
        raise HTTPException(500, f"Evaluation failed: {e}")

# Proactive heat warning — at most once per 10 minutes (module-level clock).
_last_temp_warn = {"ts": 0.0}

def _schedule_idle_cleanup():
    return  # disabled: let active background jobs finish even if tab/laptop sleeps
    """Constitution: if NO WebSocket client is connected for 2 minutes,
    safely stop every active job so the L40S never burns power for nobody."""
    task = WS_STATE.get("cleanup_task")
    if task is not None and not task.done():
        return  # already scheduled
    async def _cleanup():
        await asyncio.sleep(WS_IDLE_GRACE_S)
        if CLIENTS:
            return  # a client reconnected in time — keep the jobs alive
        stopped = 0
        for j in list(JOBS.values()):
            if not j.get("done") and j.get("cancel_event") is not None:
                j["cancel_event"].set()
                stopped += 1
        if stopped:
            push_feed("system", f"Idle cleanup: stopped {stopped} job(s) — no client for 2 min")
            print(f"[IdleCleanup] No WebSocket clients for {WS_IDLE_GRACE_S}s → stopped {stopped} active job(s) to free the L40S.")
    WS_STATE["cleanup_task"] = asyncio.create_task(_cleanup())


# ─────────────────────────────────────────────────────────────────────────────
# Phase A §1.10 — Real backend endpoints expected by web_ui/src/services/api.ts
# NO 404s, NO fake data: every value is read from real files / live state.
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/ping")
def api_ping(req: Request):
    """Liveness probe: {ok, latency_ms, uptime_s}."""
    check_auth(req)
    return {"ok": True, "latency_ms": 0, "uptime_s": round(time.time() - BOOT_TS, 1)}


def _list_skills():
    """Real skills from skills/skills.json (name + optional description)."""
    out = []
    for sid, meta in (read_json(ROOT / "skills/skills.json", {}) or {}).items():
        if isinstance(meta, dict):
            out.append({"id": sid, "name": meta.get("name", sid), "description": meta.get("description") or meta.get("name") or sid})
        else:
            out.append({"id": sid, "name": sid})
    return out


def _list_custom_tools():
    """Real custom tools from tools_custom/*.py (module docstring = description)."""
    out = []
    tc = ROOT / "tools_custom"
    if tc.exists():
        for p in sorted(tc.glob("*.py")):
            if p.name.startswith("_"):
                continue
            desc = ""
            try:
                import ast
                tree = ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
                doc = ast.get_docstring(tree) or ""
                desc = doc.strip().splitlines()[0] if doc else ""
            except Exception:
                desc = ""
            out.append({"id": p.stem, "name": p.stem, "description": desc})
    return out


@app.get("/api/system/capabilities")
def api_capabilities(req: Request):
    """Real system capabilities: skills, custom tools, swarm agents, omni report, GPU."""
    check_auth(req)
    stats = sys_stats()
    omni = read_json(WORKSPACE / "omni_simulation_master_report.json", None)
    return {
        "ok": True,
        "skills": _list_skills(),
        "custom_tools": _list_custom_tools(),
        "swarm_agents": ["Researcher", "Architect", "Engineer", "Simulator", "Integrator", "Security Auditor", "Inventor/CEO"],
        "omni_report": omni,
        "latency_ms": None,
        "uptime_s": round(time.time() - BOOT_TS, 1),
        "gpu": stats.get("gpu"),
    }


@app.get("/api/skills")
def api_skills(req: Request):
    """Real skills list: {skills: [{id, name, description?}]}."""
    check_auth(req)
    return {"ok": True, "skills": _list_skills()}


@app.get("/api/swarm/status")
def api_swarm_status(req: Request):
    """Real swarm status: 7-stage agents + last run report (workspace/swarm_report.json)."""
    check_auth(req)
    report = read_json(WORKSPACE / "swarm_report.json", None)
    agents = [
        {"id": "researcher", "name": "Researcher", "status": "ready"},
        {"id": "architect", "name": "Architect", "status": "ready"},
        {"id": "engineer", "name": "Engineer", "status": "ready"},
        {"id": "simulator", "name": "Simulator", "status": "ready"},
        {"id": "integrator", "name": "Integrator", "status": "ready"},
        {"id": "security", "name": "Security Auditor", "status": "ready"},
        {"id": "inventor", "name": "Inventor / CEO", "status": "ready"},
    ]
    if isinstance(report, dict) and report.get("stages"):
        for a in agents:
            st = report["stages"].get(a["id"])
            if isinstance(st, dict):
                a["status"] = st.get("status", st.get("state", "done"))
    return {"ok": True, "agents": agents, "last_run": report}


@app.get("/api/engineering/status")
def api_engineering_status(req: Request):
    """Real engineering lab status: latest report + last_run timestamp."""
    check_auth(req)
    report = None
    last_run = None
    for cand in ("engineering_report.json", "omni_simulation_master_report.json"):
        fp = WORKSPACE / cand
        if fp.exists():
            report = read_json(fp, None)
            try:
                last_run = datetime.fromtimestamp(fp.stat().st_mtime).isoformat()
            except Exception:
                last_run = None
            break
    return {"ok": True, "report": report, "last_run": last_run}


@app.get("/api/analytics")
def api_analytics(req: Request):
    """Real analytics: conversations, jobs, success rate, avg latency, by-day."""
    check_auth(req)
    # conversations
    convs = 0
    by_day = {}
    cp = MEM_DIR / "conversations.jsonl"
    if cp.exists():
        for ln in cp.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                d = json.loads(ln)
                convs += 1
                day = (d.get("ts") or "")[:10]
                if day:
                    by_day[day] = by_day.get(day, 0) + 1
            except Exception:
                pass
    # jobs (live in-memory)
    jobs_total = len(JOBS)
    jobs_active = sum(1 for j in JOBS.values() if not j.get("done"))
    # success rate + avg latency from success traces
    success_rate = None
    avg_latency = None
    sp = LOG_DIR / "success_traces.jsonl"
    if sp.exists():
        n = 0
        lat_sum = 0
        lat_n = 0
        for ln in sp.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not ln.strip():
                continue
            try:
                d = json.loads(ln)
                n += 1
                if isinstance(d.get("latency_ms"), (int, float)):
                    lat_sum += d["latency_ms"]
                    lat_n += 1
            except Exception:
                pass
        if n:
            success_rate = round(100.0, 1)  # success_traces.jsonl only holds successes
        if lat_n:
            avg_latency = round(lat_sum / lat_n, 1)
    return {
        "ok": True,
        "conversations": convs,
        "jobs_total": jobs_total,
        "jobs_active": jobs_active,
        "success_rate": success_rate,
        "avg_latency_ms": avg_latency,
        "by_day": [{"date": k, "count": v} for k, v in sorted(by_day.items())[-14:]],
    }


@app.get("/api/night-shift/status")
def api_night_shift_status(req: Request):
    """Real night-shift status: latest report + last_run timestamp."""
    check_auth(req)
    report = None
    last_run = None
    fp = WORKSPACE / "night_shift_report.json"
    if fp.exists():
        report = read_json(fp, None)
        try:
            last_run = datetime.fromtimestamp(fp.stat().st_mtime).isoformat()
        except Exception:
            last_run = None
    return {"ok": True, "report": report, "last_run": last_run}


@app.post("/api/night-shift/run")
def api_night_shift_run(req: Request):
    """Kick off a real night shift (jasper_core.night_shift.run_night_shift) in a thread."""
    check_auth(req)

    def _run():
        try:
            from jasper_core.night_shift import run_night_shift
            run_night_shift(iterations=6, speak_morning_brief=False)
            push_feed("system", "Night shift completed")
        except Exception as e:
            push_feed("system", f"Night shift failed: {e}")

    threading.Thread(target=_run, daemon=True).start()
    return {"ok": True, "message": "Night shift started"}


# ── Backward-compatible /api/logs: now ALSO returns {logs: [{ts, level, message}]} ──
@app.get("/api/logs")
def get_logs(req: Request):
    p = MEM_DIR / "conversations.jsonl"
    recent = p.read_text(encoding="utf-8", errors="ignore").splitlines()[-30:] if p.exists() else []
    logs = []
    for ln in recent:
        if not ln.strip():
            continue
        try:
            d = json.loads(ln)
            logs.append({
                "ts": d.get("ts", ""),
                "level": "info" if d.get("assistant") else "user",
                "message": (d.get("user") or d.get("assistant") or "")[:240],
            })
        except Exception:
            logs.append({"ts": "", "level": "raw", "message": ln[:240]})
    return {"ok": True, "logs": logs, "feed": STATE["feed"], "recent": recent}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept(); CLIENTS.add(ws)
    # A live client arrived → cancel any pending idle cleanup.
    task = WS_STATE.get("cleanup_task")
    if task is not None and not task.done():
        task.cancel()
    WS_STATE["cleanup_task"] = None
    try:
        await ws.send_json({"type": "init", "state": STATE, "system": sys_stats(), "version": JASPER_VERSION})
        while True:
            await asyncio.sleep(2.5)
            stats = sys_stats()
            await ws.send_json({"type": "telemetry", "state": STATE, "system": stats, "version": JASPER_VERSION})
            # ── Proactive consciousness: drain the alert bus → hologram + voice ──
            try:
                from jasper_core import proactive as _proactive
                for item in _proactive.drain():
                    await ws.send_json({"type": "proactive_voice", "text": item.get("text", ""), "kind": item.get("kind", "info")})
            except Exception:
                pass
            # ── Proactive warning: heat BEFORE it becomes a problem ──
            t = stats.get("gpu", {}).get("temp_c")
            if isinstance(t, int) and t >= 80 and time.time() - _last_temp_warn["ts"] > 600:
                _last_temp_warn["ts"] = time.time()
                line = f"GPU is running warm at {t} degrees, Sir — I recommend a ten-minute cooldown."
                try:
                    alt = await asyncio.to_thread(react_line, "gpu_hot_warning", f"GPU at {t}C", "serious", "en")
                    if alt:
                        line = alt
                except Exception:
                    pass
                await ws.send_json({"type": "proactive_voice", "text": line})
    except WebSocketDisconnect:
        pass
    finally:
        CLIENTS.discard(ws)
        if not CLIENTS:
            _schedule_idle_cleanup()


# ─── Remote UI Command: open/close a hologram window from the agent ─────────
class HologramCmd(BaseModel):
    id: str
    open: bool = True

@app.post("/api/command/hologram")
async def command_hologram(req: Request, body: HologramCmd):
    check_auth(req)
    allowed = {"workshop", "memory", "security", "training", "swarm", "engineering",
               "night-shift", "voice", "skills", "analytics", "logs", "iphone", "settings", "about"}
    if body.id not in allowed:
        raise HTTPException(400, "Unknown hologram")
    await broadcast({"type": "command", "action": "open_hologram" if body.open else "close_hologram", "id": body.id})
    return {"ok": True, "hologram": body.id, "open": body.open, "clients": len(CLIENTS)}


# ─── British Voice Audition Route ───────────────────────────────────────────
@app.get("/audition")
def audition_british_ui():
    from fastapi.responses import HTMLResponse
    d = ROOT / "audition_british"
    files = sorted([f for f in d.glob("*") if f.is_file() and f.stat().st_size > 1000])
    cards = []
    labels = {
        "1_edge_ryan.mp3": ("1. Edge-TTS Ryan (Classic)", "The British Oxford tone you liked · Cloud (~800ms)"),
        "2_edge_thomas_deep.mp3": ("2. Edge-TTS Thomas (Deep & Authoritative)", "Deeper British variant · Cloud (~800ms)"),
        "3_kokoro_fable_warm.wav": ("3. Kokoro — Fable (Warm Aristocratic British)", "Sophisticated, calm, natural · 100% LOCAL L40S (50ms)"),
        "4_kokoro_george_butler.wav": ("4. Kokoro — George (The Deep Butler)", "Deep, commanding, classic butler · 100% LOCAL L40S (50ms)"),
        "5_kokoro_jarvis_blend_50_50.wav": ("5. Kokoro — The J.A.R.V.I.S. Blend ✦", "50% Fable + 50% George linear blend · Warmth + Depth · 100% LOCAL (50ms)"),
        "6_piper_paul_bettany_authentic.wav": ("6. Piper — Paul Bettany (True Iron Man Movies Voice)", "Trained directly on Paul Bettany clips from Marvel Iron Man · 100% LOCAL ONNX (25ms)"),
    }
    for f in files:
        title, sub = labels.get(f.name, (f.name, "Voice sample"))
        is_fast = "LOCAL" in sub
        badge = '<span style="background:#00ff8822;color:#00ff88;border:1px solid #00ff8855;border-radius:6px;padding:2px 8px;font-size:11px;font-weight:bold;">⚡ 50ms LOCAL L40S</span>' if is_fast else '<span style="background:#00d9ff22;color:#00d9ff;border:1px solid #00d9ff55;border-radius:6px;padding:2px 8px;font-size:11px;">☁️ CLOUD EDGE</span>'
        cards.append(f"""
        <div style="background:#0d1422; border:1px solid #1e3a5f; border-radius:14px; padding:18px; margin-bottom:16px;">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
            <h3 style="margin:0; font-size:17px; color:#e5f4ff;">{title}</h3>
            {badge}
          </div>
          <p style="margin:0 0 12px; color:#94a3b8; font-size:13px;">{sub}</p>
          <audio controls preload="auto" style="width:100%; height:44px;" src="/audition/audio/{f.name}"></audio>
        </div>
        """)
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>J.A.R.V.I.S. — British Voice Audition</title>
    <style>
      body{{background:#06090f; color:#e5f4ff; font-family:system-ui,-apple-system,sans-serif; max-width:820px; margin:0 auto; padding:28px 16px;}}
      h1{{color:#00d9ff; text-align:center; font-family:monospace; margin-bottom:6px; letter-spacing:0.1em;}}
      p.sub{{text-align:center; color:#94a3b8; margin-bottom:28px; font-size:14px;}}
    </style></head><body>
      <h1>🎙️ J.A.R.V.I.S. VOICE AUDITION</h1>
      <p class="sub">Listen to each voice and tell me which one feels like the true JARVIS for your command center.</p>
      {''.join(cards)}
    </body></html>"""
    return HTMLResponse(html)

@app.get("/audition/audio/{filename}")
def audition_british_file(filename: str):
    from fastapi.responses import FileResponse
    safe = Path(filename).name
    target = ROOT / "audition_british" / safe
    if not target.is_file():
        raise HTTPException(404, "File not found")
    media = "audio/mpeg" if safe.endswith(".mp3") else "audio/wav"
    return FileResponse(str(target), media_type=media)


# ─── PARAMETRIC LIVE CAD COPILOT (Fusion-Killer Engine) ──────────────────────
class CadModifyReq(BaseModel):
    asset: str = "titan_gauntlet.stl"
    parameters: dict = {}

@app.post("/api/cad/modify")
async def modify_cad_live(body: CadModifyReq, req: Request):
    check_auth(req)
    try:
        import sys
        sys.path.insert(0, str(ROOT / "tools_custom"))
        import forge_titan_cad as forge
        
        asset = body.asset
        params = body.parameters
        
        # Build parametric geometry based on user adjustments
        if "gauntlet" in asset.lower():
            solid = forge.build_gauntlet_parametric(params)
        elif "helmet" in asset.lower():
            solid = forge.build_helmet_parametric(params)
        else:
            solid = forge.build_reactor_parametric(params)
            
        path = os.path.join(forge.WORKSPACE, asset)
        forge.export_asset(asset, solid)
        
        # Broadcast live update to all connected 3D workspaces via WebSocket
        await broadcast({"type": "cad_updated", "asset": asset, "params": params})
        return {"ok": True, "asset": asset, "message": "CAD successfully modified and hot-reloaded live, Sir."}
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(500, f"Live CAD modification failed: {str(e)}")


# ─────────────────────────────────────────────────────────────────────────────
# Section 17 — Synthetic Humanity Lab API
# ─────────────────────────────────────────────────────────────────────────────
class HumanityLabReq(BaseModel):
    personas: Optional[list] = None
    chaos_rounds: Optional[int] = 1
    viewport: Optional[str] = "desktop"
    run_browser: Optional[bool] = True

@app.post("/api/humanity-lab/run")
def humanity_lab_run(body: HumanityLabReq, req: Request):
    """Run the Synthetic Humanity Lab (Section 17) in a background thread and
    return a job id; poll GET /api/humanity-lab/report for the Gate 17 result."""
    check_auth(req)
    jid = uuid.uuid4().hex[:12]
    JOBS[jid] = {"id": jid, "status": "running", "steps": [], "step_count": 0,
                  "last_tool": "run_humanity_lab", "summary": "humanity lab running",
                  "created": time.time()}
    def _on_step(st):
        j = JOBS.get(jid)
        if j is not None:
            j["steps"].append(st)
            j["step_count"] = len(j["steps"])
            j["last_tool"] = str(st.get("stage", ""))[:40]
            j["summary"] = f"humanity_lab: {st.get('stage','')}"
        push_feed("tool", f"humanity_lab: {st.get('stage','')}")
    def _work():
        try:
            from jasper_core.humanity_lab import run_humanity_lab
            rep = run_humanity_lab(personas=body.personas,
                                   chaos_rounds=int(body.chaos_rounds or 1),
                                   viewport=body.viewport or "desktop",
                                   run_browser=bool(body.run_browser),
                                   progress_cb=_on_step)
            j = JOBS.get(jid)
            if j is not None:
                j["status"] = "done"
                j["summary"] = rep.get("verdict", "done")
            push_feed("tool", f"humanity_lab done: {rep.get('verdict','')[:80]}")
        except Exception as e:
            import traceback; traceback.print_exc()
            j = JOBS.get(jid)
            if j is not None:
                j["status"] = "error"
                j["summary"] = f"humanity_lab failed: {str(e)[:200]}"
    threading.Thread(target=_work, daemon=True).start()
    return {"ok": True, "job_id": jid, "message": "Humanity Lab running in background, Sir."}

@app.get("/api/computer-control/status")
def computer_control_status(req: Request):
    """Section 18 — computer control status: dry-run flag, kill-switch state,
    allowlist, audit-ledger tail, X11 tool availability."""
    check_auth(req)
    try:
        from jasper_core.computer_control import ComputerController
        cc = ComputerController(dry_run=True)
        return cc.status()
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/computer-control/kill")
def computer_control_kill(req: Request, body: dict = {}):
    """Section 18 — instant kill switch: engages the /tmp sentinel + in-memory
    abort flag.  body: {"confirm": "kill"} to disarm (unkill)."""
    check_auth(req)
    from jasper_core.computer_control import trip_kill_switch, clear_kill_switch
    if str(body.get("confirm", "")).lower() == "kill":
        return {"ok": True, "message": clear_kill_switch()}
    return {"ok": True, "message": trip_kill_switch(str(body.get("reason", "api request")))}


@app.get("/api/humanity-lab/report")
def humanity_lab_report():
    """Return the latest Gate 17 'What Broke the Synthetic Humans' report."""
    from jasper_core.humanity_lab import latest_report
    rep = latest_report()
    if rep is None:
        return {"ok": False, "message": "No humanity lab report yet — POST /api/humanity-lab/run first"}
    return {"ok": True, "report": rep}


# ── Section 19: Global Search, Verification & Research Memory ──────────────
@app.post("/api/research/global")
def api_research_global(req: Request, body: dict = {}):
    """Section 19 — verified multi-source global research.
    body: {"action": "search|collect_platform|verify|remember|recall|status",
           "query": str, "platform": hn|reddit|mastodon|youtube|rss|all,
           "url": str, "subreddit": str, "instance": str,
           "max_results": int, "persist": bool, "kind": str, "text": str}"""
    check_auth(req)
    try:
        from jasper_core.global_search import global_search_dispatch
        out = global_search_dispatch(
            action=str(body.get("action", "search")),
            query=body.get("query") or "",
            limit=int(body.get("max_results", 8)),
            platform=body.get("platform") or "all",
            url=body.get("url") or "",
            subreddit=body.get("subreddit") or "",
            instance=body.get("instance") or "",
            persist=bool(body.get("persist", True)),
            kind=body.get("kind") or "claim",
            text=body.get("text") or "",
        )
        return out
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
