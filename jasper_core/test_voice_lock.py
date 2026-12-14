#!/usr/bin/env python3
"""
Standalone test for the Voice Lock (Youssef-only) + Full-Duplex Barge-In system.

- Runs the server on TEST PORT 8002 (production 8000/8001 are NOT touched).
- Uses REAL audio samples:
    owner    = workspace/voice_samples/sample_Youssef.wav   (the owner)
    stranger = workspace/voice_samples/sample_Mohammed.wav  (a stranger)
    self     = workspace/jasper_voicetut.wav                (JASPER's own TTS voice)
- Enrolls a TEMPORARY voiceprint (note contains 'test' → auto-purged on next
  import) and cleans up at the end, so Youssef can enroll his REAL voice.
- NO pkill / NO systemctl — the test server is a child process killed by PID.
"""
import os, sys, json, time, shutil, subprocess, signal
import numpy as np

ROOT = "/home/ubuntu/jasper"
sys.path.insert(0, ROOT)
os.chdir(ROOT)

OWNER = f"{ROOT}/workspace/voice_samples/sample_Youssef.wav"
STRANGER = f"{ROOT}/workspace/voice_samples/sample_Mohammed.wav"
SELF = f"{ROOT}/workspace/jasper_voicetut.wav"
VOICE_DIR = f"{ROOT}/jasper_core/voice"
REF_AUDIO = f"{VOICE_DIR}/reference_audio.wav"
OWNER_NPY = f"{VOICE_DIR}/youssef_voiceprint.npy"
OWNER_JSON = f"{VOICE_DIR}/youssef_voiceprint.json"
SELF_NPY = f"{VOICE_DIR}/jasper_self_voiceprint.npy"
TEST_PORT = 8002

PASS, FAIL = 0, 0
def check(name, cond, extra=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}  {extra}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {extra}")

def load16k(path):
    from jasper_core.voice_pipeline import _decode_audio_16k
    return _decode_audio_16k(open(path, "rb").read())

def silence_wav(path, seconds=3):
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"anullsrc=r=16000:cl=mono",
                    "-t", str(seconds), "-y", path], check=True)

# ═══════════════════════════════════════════════════════════════════════════
print("== Setup: reference_audio.wav + JASPER self-voiceprint ==")
if not os.path.exists(REF_AUDIO):
    shutil.copyfile(SELF, REF_AUDIO)
    print(f"  created {REF_AUDIO} (from jasper_voicetut.wav)")

from jasper_core.voice_pipeline import VoiceBiometrics, get_pipeline
bio = VoiceBiometrics()
bio.ensure_self_voiceprint()
check("self (negative) voiceprint exists", bio.is_self_enrolled())

owner = load16k(OWNER)
stranger = load16k(STRANGER)
selfv = load16k(SELF)
print(f"  clips: owner={len(owner)/16000:.1f}s stranger={len(stranger)/16000:.1f}s self={len(selfv)/16000:.1f}s")

# ═══════════════════════════════════════════════════════════════════════════
print("== 1. Enroll TEMPORARY owner voiceprint (note='test…') ==")
bio.enroll(owner, 16000, note="test: temporary owner for voice-lock tests")
check("owner enrolled", bio.is_enrolled())

# ═══════════════════════════════════════════════════════════════════════════
print("== 2. Owner voice ACCEPTED ==")
r = bio.verify(owner, 16000, auto_enroll=False)
check("owner verified", r["verified"] is True, f"sim_owner={r['similarity']} sim_self={r.get('sim_self')}")

# ═══════════════════════════════════════════════════════════════════════════
print("== 3. Stranger voice REJECTED ==")
r = bio.verify(stranger, 16000, auto_enroll=False)
check("stranger rejected", r["verified"] is False, f"sim_owner={r.get('similarity')} sim_self={r.get('sim_self')}")

# ═══════════════════════════════════════════════════════════════════════════
print("== 4. JASPER's OWN voice REJECTED (double lock) ==")
r = bio.verify(selfv, 16000, auto_enroll=False)
check("self voice rejected", r["verified"] is False,
      f"sim_owner={r.get('similarity')} sim_self={r.get('sim_self')} reason={r.get('reason')}")

# ═══════════════════════════════════════════════════════════════════════════
print("== 5. check_speaker_fast (Resemblyzer only, no Whisper) ==")
pipeline = get_pipeline()
t0 = time.time()
r = pipeline.check_speaker_fast(owner, 16000)
lat = (time.time() - t0) * 1000
check("fast: owner verified", r["verified"] is True and r.get("fast") is True, f"latency={lat:.0f}ms")
r = pipeline.check_speaker_fast(stranger, 16000)
check("fast: stranger rejected", r["verified"] is False)
r = pipeline.check_speaker_fast(selfv, 16000)
check("fast: self rejected", r["verified"] is False)

# ═══════════════════════════════════════════════════════════════════════════
print("== 6. FULL-DUPLEX BARGE-IN (echo gate CLOSED = JASPER speaking) ==")
import asyncio
pipeline.echo_gate.begin_speech()
r = asyncio.run(pipeline.transcribe_bytes(owner, auto_enroll=False))
check("barge-in: owner passes STT", r.get("ok") is True and r.get("barge_in") is True,
      f"stage={r.get('stage')} text={r.get('text','')[:50]!r}")
r = asyncio.run(pipeline.transcribe_bytes(stranger, auto_enroll=False))
check("barge-in: stranger rejected", r.get("ok") is False and r.get("stage") == "voice_rejected")
r = asyncio.run(pipeline.transcribe_bytes(selfv, auto_enroll=False))
check("barge-in: JASPER's own voice rejected", r.get("ok") is False and r.get("stage") == "voice_rejected")
pipeline.echo_gate.end_speech()
time.sleep(0.6)  # let the 450ms cooldown pass

# ═══════════════════════════════════════════════════════════════════════════
print("== 7. HALF-DUPLEX fallback (NOT enrolled → safe 450ms gate) ==")
for p in (OWNER_NPY, OWNER_JSON):
    if os.path.exists(p):
        os.remove(p)
check("owner unenrolled (clean state)", not bio.is_enrolled())
pipeline.echo_gate.begin_speech()
r = asyncio.run(pipeline.transcribe_bytes(owner, auto_enroll=False))
check("not-enrolled → echo_gate closed (half-duplex)", r.get("ok") is False and r.get("stage") == "echo_gate")
pipeline.echo_gate.end_speech()

# ═══════════════════════════════════════════════════════════════════════════
print(f"== 8. Server endpoints on TEST PORT {TEST_PORT} ==")
srv = subprocess.Popen(
    [f"{ROOT}/.venv/bin/python", "-m", "uvicorn", "jasper_core.server:app",
     "--host", "127.0.0.1", "--port", str(TEST_PORT)],
    cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
)
import requests
base = f"http://127.0.0.1:{TEST_PORT}"
KEY = os.environ.get("JASPER_API_KEY", "")
H = {"x-jasper-key": KEY} if KEY else {}
up = False
for _ in range(90):
    time.sleep(1)
    try:
        if requests.get(f"{base}/api/voice/status", headers=H, timeout=2).ok:
            up = True
            break
    except Exception:
        pass
check(f"test server up on :{TEST_PORT}", up)

if up:
    d = requests.get(f"{base}/api/voice/status", headers=H).json()
    check("GET /api/voice/status → enrolled=false (clean)", d.get("enrolled") is False, f"meta={d.get('meta')}")

    # enroll via multipart file
    with open(OWNER, "rb") as f:
        r = requests.post(f"{base}/api/voice/enroll", headers=H, files={"file": ("owner.wav", f, "audio/wav")})
    check("POST /api/voice/enroll (owner wav)", r.status_code == 200 and r.json().get("enrolled") is True,
          f"ratio={r.json().get('speech_ratio')}")

    d = requests.get(f"{base}/api/voice/status", headers=H).json()
    check("status → enrolled=true, note='Youssef real voice'",
          d.get("enrolled") is True and "Youssef real voice" in str(d.get("meta", {}).get("note", "")))

    # check_speaker: owner
    with open(OWNER, "rb") as f:
        r = requests.post(f"{base}/api/voice/check_speaker", headers=H, files={"file": ("o.wav", f, "audio/wav")})
    d = r.json()
    check("POST /api/voice/check_speaker (owner) → verified", r.status_code == 200 and d.get("verified") is True,
          f"sim={d.get('similarity')} latency={d.get('latency_ms')}ms")

    # check_speaker: stranger
    with open(STRANGER, "rb") as f:
        r = requests.post(f"{base}/api/voice/check_speaker", headers=H, files={"file": ("s.wav", f, "audio/wav")})
    d = r.json()
    check("POST /api/voice/check_speaker (stranger) → rejected", d.get("verified") is False,
          f"sim={d.get('similarity')}")

    # check_speaker: JASPER's own voice
    with open(SELF, "rb") as f:
        r = requests.post(f"{base}/api/voice/check_speaker", headers=H, files={"file": ("j.wav", f, "audio/wav")})
    d = r.json()
    check("POST /api/voice/check_speaker (JASPER self) → rejected", d.get("verified") is False,
          f"sim_owner={d.get('similarity')} sim_self={d.get('sim_self')}")

    # enroll with SILENCE → must be rejected (400, no clean speech)
    sil = f"/tmp/jasper_test_silence.wav"
    silence_wav(sil, 3)
    with open(sil, "rb") as f:
        r = requests.post(f"{base}/api/voice/enroll", headers=H, files={"file": ("sil.wav", f, "audio/wav")})
    check("POST /api/voice/enroll (silence) → 400 rejected", r.status_code == 400, f"detail={r.json().get('detail')}")

    # ── cleanup: remove the temporary voiceprint so Youssef enrolls his REAL voice ──
    for p in (OWNER_NPY, OWNER_JSON):
        if os.path.exists(p):
            os.remove(p)
    d = requests.get(f"{base}/api/voice/status", headers=H).json()
    check("cleanup → enrolled=false (ready for Youssef's real voice)", d.get("enrolled") is False)

# kill the TEST server by PID (no pkill, no systemctl)
try:
    srv.send_signal(signal.SIGTERM)
    srv.wait(timeout=10)
except Exception:
    srv.kill()
print(f"  test server on :{TEST_PORT} stopped (PID {srv.pid})")

# ═══════════════════════════════════════════════════════════════════════════
print()
print(f"════════ RESULT: {PASS} passed, {FAIL} failed ════════")
sys.exit(1 if FAIL else 0)
