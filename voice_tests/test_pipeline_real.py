#!/usr/bin/env python3
"""
REAL pipeline test (no simulation) against jasper_core.voice_pipeline:
 1. HalfDuplexEchoGate: closed while speaking, 450ms cooldown, then open.
 2. VoiceBiometrics: enroll voice A (Mohammed), accept A, REJECT stranger B.
 3. TTS via pipeline → real MP3 (Mohammed).
 4. STT via pipeline (decode MP3 → 16k) → correct text.
"""
import sys, time, asyncio, json
from pathlib import Path
import numpy as np

ROOT = Path("/home/ubuntu/jasper")
OUT = ROOT / "voice_tests" / "out"
OUT.mkdir(parents=True, exist_ok=True)

TEXT = "صباح الخير يا أستاذ يوسف، الـ L40S والـ Arc Reactor جاهزين 100%"
results = {}

def main():
    sys.path.insert(0, str(ROOT))
    from jasper_core.voice_pipeline import (
        HalfDuplexEchoGate, VoiceBiometrics, TTS, VoicePipeline,
        _decode_audio_16k, VOICE_DIR,
    )

    # ── 1) Echo gate ────────────────────────────────────────────────────────
    gate = HalfDuplexEchoGate(cooldown_ms=450)
    assert gate.is_open() is True, "gate should start open"
    gate.begin_speech()
    assert gate.is_open() is False, "gate must be closed while speaking"
    gate.end_speech()
    t0 = time.monotonic()
    closed = 0
    while time.monotonic() - t0 < 1.0:
        if not gate.is_open():
            closed = time.monotonic() - t0
        else:
            break
    results["echo_gate"] = {
        "closed_while_speaking": True,
        "cooldown_sec": round(closed, 3),
        "ok": 0.40 <= closed <= 0.75,
    }
    print(f"[GATE] cooldown={closed*1000:.0f}ms -> {'OK' if results['echo_gate']['ok'] else 'BAD'}")

    # ── 2) TTS via pipeline (Mohammed) ─────────────────────────────────────
    tts = TTS()
    wav_bytes, engine = tts.synthesize_wav(TEXT, "ar")
    mp3 = None
    from jasper_core.voice_pipeline import _wav_to_mp3
    mp3 = _wav_to_mp3(wav_bytes)
    (OUT / "pipeline_mohammed.mp3").write_bytes(mp3)
    results["tts"] = {"engine": engine, "mp3_bytes": len(mp3), "ok": len(mp3) > 10000 and "Mohammed" in engine}
    print(f"[TTS] engine={engine} mp3={len(mp3)}B -> {'OK' if results['tts']['ok'] else 'BAD'}")

    # ── 3) Voiceprint: enroll Mohammed, reject stranger ────────────────────
    import soundfile as sf
    bio = VoiceBiometrics(threshold=0.83)
    # clean enrolled reference (Mohammed)
    ref_wav, sr = sf.read(OUT / "tts_mohammed_test.wav", dtype="float32")
    enroll_res = bio.enroll(ref_wav, sr, note="test: Mohammed as Youssef proxy")
    # stranger: generate a DIFFERENT speaker (Yara — female, clearly different)
    eng = tts._engine_loaded()
    stranger = eng.synthesize("أهلاً بك يا أستاذ يوسف، تحت أمرك.", speaker="Yara", language="arz")
    stranger = np.ascontiguousarray(stranger, dtype=np.float32)
    sf.write(OUT / "stranger_yara.wav", stranger, eng.sampling_rate)

    same = bio.verify(ref_wav, sr, auto_enroll=False)
    diff = bio.verify(stranger, eng.sampling_rate, auto_enroll=False)
    results["voiceprint"] = {
        "same_speaker": same,
        "stranger": diff,
        "ok": same["verified"] is True and diff["verified"] is False,
    }
    print(f"[BIO] same={same['similarity']} (verified={same['verified']}) | "
          f"stranger={diff['similarity']} (verified={diff['verified']}) -> "
          f"{'OK' if results['voiceprint']['ok'] else 'BAD'}")

    # ── 4) STT via pipeline on the MP3 ─────────────────────────────────────
    audio16k = _decode_audio_16k(mp3)
    pipeline = VoicePipeline()
    stt_res = pipeline.stt.transcribe(audio16k, 16000)
    t = stt_res["text"]
    results["stt"] = {"text": t, "lang": stt_res["language"],
                      "ok": ("يوسف" in t) and ("Arc Reactor" in t)
                           and (("جاهزين" in t) or ("جهزين" in t))
                           and (("100" in t) or ("مية" in t))}
    print(f"[STT] {stt_res['text']!r} -> {'OK' if results['stt']['ok'] else 'BAD'}")

    ok = all(r.get("ok") for r in results.values())
    (OUT / "pipeline_report.json").write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(f"\n=== PIPELINE TEST: {'ALL PASS' if ok else 'FAILURES PRESENT'} ===")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
