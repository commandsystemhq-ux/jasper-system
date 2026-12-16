"""Benchmark the /api/stt hot path: decode + biometrics + whisper (cold vs warm)."""
import io, time, wave
import numpy as np

import sys
sys.path.insert(0, "/home/ubuntu/jasper")
from jasper_core.voice_pipeline import _decode_audio_16k, get_pipeline

# Build a realistic 16kHz mono 16-bit PCM WAV (~2.5s of speech-like tone)
sr = 16000
n = sr * 2
t = np.arange(n) / sr
sig = (0.18 * np.sin(2 * np.pi * 220 * t) + 0.05 * np.sin(2 * np.pi * 500 * t))
pcm = (sig * 32767).astype(np.int16)
buf = io.BytesIO()
with wave.open(buf, "wb") as wf:
    wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
    wf.writeframes(pcm.tobytes())
wav_bytes = buf.getvalue()
print(f"test wav: {len(wav_bytes)} bytes, {n/sr:.2f}s")

pipe = get_pipeline()

def t(label, fn):
    t0 = time.perf_counter()
    r = fn()
    dt = (time.perf_counter() - t0) * 1000
    print(f"  {label:34s} {dt:9.1f} ms")
    return r

print("\n== _decode_audio_16k (fast path, no ffmpeg) ==")
a1 = t("decode #1 (cold)", lambda: _decode_audio_16k(wav_bytes))
a2 = t("decode #2 (warm)", lambda: _decode_audio_16k(wav_bytes))

print("\n== VoiceBiometrics.verify (resemblyzer embed) ==")
b1 = t("verify #1 (COLD)", lambda: pipe.biometrics.verify(a1, 16000, auto_enroll=False))
b2 = t("verify #2 (warm)", lambda: pipe.biometrics.verify(a1, 16000, auto_enroll=False))
print("   verify#1:", {k: b1.get(k) for k in ("verified", "similarity", "reason")})

print("\n== WhisperSTT.transcribe (faster-whisper large-v3-turbo) ==")
s1 = t("transcribe #1 (COLD)", lambda: pipe.stt.transcribe(a1, 16000))
s2 = t("transcribe #2 (warm)", lambda: pipe.stt.transcribe(a1, 16000))
print("   transcribe#1 text:", repr(s1.get("text", "")[:60]))
print("   transcribe#2 text:", repr(s2.get("text", "")[:60]))

print("\nDONE")
