"""Simulate a fresh boot: run prewarm(), then time the FIRST real request.
Before the fix this was ~3.5s cold; after the fix it must be ~tens of ms."""
import io, time, wave
import numpy as np
import sys
sys.path.insert(0, "/home/ubuntu/jasper")
from jasper_core.voice_pipeline import get_pipeline

sr = 16000
n = sr * 2
t = np.arange(n) / sr
sig = 0.18 * np.sin(2 * np.pi * 220 * t) + 0.05 * np.sin(2 * np.pi * 500 * t)
pcm = (sig * 32767).astype(np.int16)
buf = io.BytesIO()
with wave.open(buf, "wb") as wf:
    wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr)
    wf.writeframes(pcm.tobytes())
wav_bytes = buf.getvalue()

pipe = get_pipeline()
print("== Running prewarm() (simulating server boot) ==")
t0 = time.perf_counter()
pipe.prewarm()
print(f"prewarm total: {(time.perf_counter()-t0)*1000:.0f} ms\n")

# NOW the first REAL request (what the browser does):
from jasper_core.voice_pipeline import _decode_audio_16k
t0 = time.perf_counter(); audio = _decode_audio_16k(wav_bytes); dt_dec = (time.perf_counter()-t0)*1000
t0 = time.perf_counter(); bio = pipe.biometrics.verify(audio, 16000, auto_enroll=False); dt_bio = (time.perf_counter()-t0)*1000
t0 = time.perf_counter(); stt = pipe.stt.transcribe(audio, 16000); dt_stt = (time.perf_counter()-t0)*1000
print(f"FIRST REAL REQUEST after prewarm:")
print(f"  decode     {dt_dec:8.1f} ms")
print(f"  biometrics {dt_bio:8.1f} ms  (verified={bio.get('verified')})")
print(f"  whisper    {dt_stt:8.1f} ms  (text={stt.get('text')!r})")
print(f"  TOTAL      {dt_dec+dt_bio+dt_stt:8.1f} ms")
