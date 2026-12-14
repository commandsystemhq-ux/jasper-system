#!/usr/bin/env python3
"""
Voiceprint gating via the live API (test instance :8001):
 1. Enroll Mohammed (as Youssef proxy) -> writes voiceprint file.
 2. STT API with Mohammed audio  -> should PASS (transcribed).
 3. STT API with stranger (Yara)  -> should be REJECTED (voice_rejected).
"""
import sys, time, json
from pathlib import Path
import numpy as np, soundfile as sf
import requests

sys.path.insert(0, "/home/ubuntu/jasper")
BASE = "http://127.0.0.1:8001"
KEY = "3736433d44dcdcee19161adc"
H = {"x-jasper-key": KEY}
OUT = Path("/home/ubuntu/jasper/voice_tests/out")
results = {}

def stt_api(path, name):
    with open(path, "rb") as f:
        r = requests.post(f"{BASE}/api/stt", headers=H,
                          files={"file": (f"{name}.wav", f, "audio/wav")}, timeout=180)
    return r.status_code, r.json()

def main():
    # ── 1) Enroll Mohammed (as Youssef) ────────────────────────────────────
    from jasper_core.voice_pipeline import VoiceBiometrics
    bio = VoiceBiometrics(threshold=0.83)
    wav, sr = sf.read(OUT / "tts_mohammed_test.wav", dtype="float32")
    if not bio.is_enrolled():
        bio.enroll(wav, sr)
    print(f"[ENROLL] enrolled={bio.is_enrolled()}")

    time.sleep(0.5)  # let the test server see the file

    # ── 2) STT API with Mohammed (owner) -> should PASS ────────────────────
    time.sleep(1.2)  # clear any echo-gate cooldown
    s1, d1 = stt_api(OUT / "tts_mohammed_test.wav", "mohammed")
    owner_ok = (s1 == 200) and (d1.get("ok") is True) and ("يوسف" in d1.get("text", ""))
    results["owner"] = {"status": s1, "stage": d1.get("stage"), "text": d1.get("text", "")[:60], "ok": owner_ok}
    print(f"[OWNER] status={s1} stage={d1.get('stage')} text={d1.get('text','')[:50]!r} -> {'OK' if owner_ok else 'BAD'}")

    # ── 3) STT API with stranger (Yara) -> should be REJECTED ──────────────
    time.sleep(1.2)
    s2, d2 = stt_api(OUT / "stranger_yara.wav", "yara")
    stranger_rejected = (d2.get("ok") is False) and (d2.get("stage") == "voice_rejected")
    results["stranger"] = {"status": s2, "stage": d2.get("stage"), "sim": d2.get("biometrics", {}).get("similarity"), "ok": stranger_rejected}
    print(f"[STRANGER] status={s2} stage={d2.get('stage')} sim={d2.get('biometrics',{}).get('similarity')} -> {'OK (rejected)' if stranger_rejected else 'BAD (accepted!)'}")

    ok = owner_ok and stranger_rejected
    (OUT / "voiceprint_api_report.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(f"\n=== VOICEPRINT API TEST: {'ALL PASS' if ok else 'FAILURES PRESENT'} ===")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
