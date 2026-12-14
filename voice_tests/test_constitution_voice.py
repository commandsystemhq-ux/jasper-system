"""Quick verification of the constitution voice fixes (no model loading)."""
import sys, time
import numpy as np

sys.path.insert(0, "/home/ubuntu/jasper")
from jasper_core.voice_pipeline import (  # noqa: E402
    audio_normalize, rms_speech_ratio, speech_ratio, get_tts,
)

# 1) audio_normalize
quiet = np.sin(2 * np.pi * 220 * np.arange(16000) / 16000).astype(np.float32) * 0.004
norm = audio_normalize(quiet)
assert abs(float(np.abs(norm).max()) - 0.891) < 1e-3, "normalize peak wrong"
print("OK audio_normalize: peak ->", round(float(np.abs(norm).max()), 4))

# 2) rms_speech_ratio: speech-like (tone bursts) vs silence
t = np.arange(16000 * 2) / 16000
sig = np.zeros_like(t, dtype=np.float32)
sig[0:4000] = np.sin(2 * np.pi * 200 * t[0:4000]) * 0.3          # speech burst 1
sig[8000:12000] = np.sin(2 * np.pi * 250 * t[8000:12000]) * 0.25  # speech burst 2
sig += np.random.default_rng(1).normal(0, 0.002, t.shape).astype(np.float32)
r = rms_speech_ratio(sig, 16000)
assert 0.2 < r < 0.6, f"rms ratio unexpected: {r}"
print("OK rms_speech_ratio:", round(r, 3))

# 3) combined speech_ratio (Silero may be slow to load — allow it)
t0 = time.time()
combined = speech_ratio(sig, 16000)
print(f"OK speech_ratio combined: {round(combined, 3)} ({time.time()-t0:.1f}s)")
assert combined > 0.15, "combined ratio should be non-zero for real speech"

# 4) sentence splitter (streaming TTS)
tts = get_tts()
long_text = "أهلاً بك يا سيدي. النظام جاهز الآن. الحرارة ٦٩ درجة وكل الأنظمة مستقرة يا أستاذ يوسف. " \
            "سرب البحث خلص التحليل والموديل الجديد اتبنى على الـ L40S بنجاح. " \
            "الورشة جاهزة للمجسم الجديد وكل الأدوات شغالة. " \
            "الذاكرة محفوظة والوردية الليلية بدأت الفحص الدوري."
sents = tts.split_sentences(long_text)
print("OK split_sentences:", sents)
assert len(sents) >= 2 and all(len(s) <= 200 for s in sents)

print("ALL VOICE PIPELINE TESTS PASSED")
