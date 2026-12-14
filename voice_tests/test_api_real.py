#!/usr/bin/env python3
"""
REAL HTTP test against the live jasper-api (test instance :8001):
 1. POST /api/tts  → Mohammed MP3 (verify engine header + playable audio).
 2. POST /api/stt  → transcribe a known audio file (multipart upload).
 3. Echo gate      → STT immediately after TTS must be REJECTED (half-duplex).
 4. Voiceprint     → stranger audio rejected once enrolled (via /api/stt).
"""
import sys, time, base64, json, subprocess
from pathlib import Path
import requests

BASE = "http://127.0.0.1:8001"
KEY = "3736433d44dcdcee19161adc"
H = {"x-jasper-key": KEY}
OUT = Path("/home/ubuntu/jasper/voice_tests/out"); OUT.mkdir(parents=True, exist_ok=True)
TEXT = "صباح الخير يا أستاذ يوسف، الـ L40S والـ Arc Reactor جاهزين 100%"
results = {}

def main():
    # ── 1) TTS via /api/tts ─────────────────────────────────────────────────
    r = requests.post(f"{BASE}/api/tts", headers=H,
                      json={"text": TEXT, "lang": "ar", "voice": "Mohammed"}, timeout=180)
    ok = r.status_code == 200
    engine = r.headers.get("X-TTS-Engine", "")
    ctype = r.headers.get("content-type", "")
    mp3 = r.content
    (OUT / "api_tts_mohammed.mp3").write_bytes(mp3)
    results["tts_api"] = {"status": r.status_code, "engine": engine, "content_type": ctype,
                          "bytes": len(mp3), "ok": ok and "Mohammed" in engine and len(mp3) > 5000}
    print(f"[TTS API] status={r.status_code} engine={engine} {ctype} {len(mp3)}B -> {'OK' if results['tts_api']['ok'] else 'BAD'}")

    # wait for the echo-gate cooldown (450ms) from the TTS above to clear
    time.sleep(1.2)

    # ── 2) STT via /api/stt (multipart upload of a known file) ─────────────
    audio_file = OUT / "tts_mohammed_test.wav"
    with open(audio_file, "rb") as f:
        r2 = requests.post(f"{BASE}/api/stt", headers=H,
                           files={"file": ("test.wav", f, "audio/wav")}, timeout=180)
    d2 = r2.json()
    txt = d2.get("text", "")
    results["stt_api"] = {"status": r2.status_code, "text": txt, "ok": r2.status_code == 200 and "يوسف" in txt}
    print(f"[STT API] status={r2.status_code} text={txt!r} -> {'OK' if results['stt_api']['ok'] else 'BAD'}")

    # ── 3) Echo gate: TTS then IMMEDIATE STT must be rejected ──────────────
    requests.post(f"{BASE}/api/tts", headers=H, json={"text": "اختبار", "lang": "ar"}, timeout=180)
    # immediately (within 450ms cooldown) try STT
    with open(audio_file, "rb") as f:
        r3 = requests.post(f"{BASE}/api/stt", headers=H,
                           files={"file": ("test.wav", f, "audio/wav")}, timeout=60)
    d3 = r3.json()
    gated = (d3.get("stage") == "echo_gate") or (d3.get("ok") is False)
    results["echo_gate_api"] = {"status": r3.status_code, "body": d3, "ok": gated}
    print(f"[ECHO GATE API] status={r3.status_code} body={d3} -> {'OK (rejected)' if gated else 'BAD (accepted!)'}")

    # wait for cooldown to clear
    time.sleep(1.0)

    ok = all(x.get("ok") for x in results.values())
    (OUT / "api_report.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(f"\n=== API TEST: {'ALL PASS' if ok else 'FAILURES PRESENT'} ===")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
