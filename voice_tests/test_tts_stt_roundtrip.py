#!/usr/bin/env python3
"""
REAL end-to-end voice test (no simulation):
1. TTS: synthesize an Egyptian-Arabic + English code-switched sentence with
   VoiceTut-TTS speaker "Mohammed" (local weights, no HF token, no cloud).
2. Save a real WAV file.
3. STT: transcribe that exact WAV with faster-whisper large-v3-turbo
   (vad_filter=True + Egyptian/English initial_prompt).
4. Verify the transcription contains the key words.
"""
import sys, time, json
from pathlib import Path

ROOT = Path("/home/ubuntu/jasper")
OUT = ROOT / "voice_tests" / "out"
OUT.mkdir(parents=True, exist_ok=True)
WAV = OUT / "tts_mohammed_test.wav"

TEXT = "صباح الخير يا أستاذ يوسف، الـ L40S والـ Arc Reactor جاهزين 100%"

def main():
    report = {"text": TEXT, "tts": None, "stt": None, "ok": False}

    # ── 1) TTS ─────────────────────────────────────────────────────────────
    t0 = time.time()
    from voicetut_tts import VoiceTutTTS
    tts = VoiceTutTTS.from_pretrained(device="cuda", dtype="float16")
    speakers = [s.speaker_name for s in tts.list_speakers()]
    report["tts"]["speakers"] = speakers
    report["tts"]["speaker"] = "Mohammed"
    wav = tts.synthesize(TEXT, speaker="Mohammed", language="arz")
    tts.save(wav, str(WAV))
    report["tts"]["load_synth_sec"] = round(time.time() - t0, 2)
    report["tts"]["wav_bytes"] = WAV.stat().st_size
    report["tts"]["samples"] = int(wav.shape[0])
    report["tts"]["sr"] = int(tts.sampling_rate)
    print(f"[TTS] OK  {WAV}  {WAV.stat().st_size} bytes  {wav.shape[0]/tts.sampling_rate:.2f}s audio")

    # ── 2) STT ─────────────────────────────────────────────────────────────
    t0 = time.time()
    from faster_whisper import WhisperModel
    stt = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
    segments, info = stt.transcribe(
        str(WAV),
        language=None,  # auto-detect
        beam_size=5,
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=400),
        initial_prompt="صباح الخير يا أستاذ يوسف، الـ L40S والـ Arc Reactor جاهزين. Egyptian Arabic with English code-switching.",
    )
    text = " ".join(s.text for s in segments).strip()
    report["stt"]["load_sec"] = round(time.time() - t0, 2)
    report["stt"]["text"] = text
    report["stt"]["language"] = info.language
    report["stt"]["language_probability"] = round(info.language_probability, 3)
    print(f"[STT] OK  lang={info.language} ({info.language_probability:.2f})  text={text!r}")

    # ── 3) Verify ──────────────────────────────────────────────────────────
    norm = text.replace(" ", "").lower()
    checks = {
        "youssef": ("يوسف" in text) or ("يوس" in norm),
        "l40s": ("l40s" in norm) or ("40s" in norm) or ("ال 40" in text),
        "arc_reactor": ("arc" in norm) or ("reactor" in norm) or ("أرك" in text) or ("ريكتور" in norm),
        "100": ("100" in text) or ("مئة" in text) or ("مية" in text),
    }
    report["checks"] = checks
    report["ok"] = all(checks.values())
    print(f"[CHECKS] {checks}  ->  {'PASS' if report['ok'] else 'PARTIAL'}")

    (OUT / "roundtrip_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2

if __name__ == "__main__":
    sys.exit(main())
