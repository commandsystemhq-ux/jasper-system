#!/usr/bin/env python3
"""
Standalone Voice-Lock + Full-Duplex Barge-In test.

ISOLATED: redirects ALL voiceprint paths to a throwaway temp dir, so the
production voiceprints (jasper_core/voice/) are NEVER touched. Uses REAL audio
files (Youssef owner sample, stranger samples, Chatterbox self-voice).

Covers the mandatory matrix:
  1. Enroll owner voiceprint (temporary)          -> then cleaned up
  2. Build JASPER self (negative) voiceprint      -> from reference_audio.wav
  3. Owner voice ACCEPTED
  4. Stranger voice REJECTED
  5. Chatterbox (JASPER's own) voice REJECTED     -> double-lock fires
  6. Barge-In fast path: owner verified / stranger+echo rejected
  7. Fast-path latency
  8. Cleanup + confirm production untouched
"""
import sys, os, shutil, tempfile, time
from pathlib import Path

ROOT = Path("/home/ubuntu/jasper")
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import jasper_core.voice_pipeline as vp  # noqa: E402

# ── ISOLATION: point every voiceprint path at a temp dir ──────────────────────
TMP = Path(tempfile.mkdtemp(prefix="voice_lock_test_"))
vp.VOICE_DIR = TMP
vp.VoiceBiometrics.REF_PATH = TMP / "youssef_voiceprint.npy"
vp.VoiceBiometrics.META_PATH = TMP / "youssef_voiceprint.json"
vp.VoiceBiometrics.SELF_PATH = TMP / "jasper_self_voiceprint.npy"
vp.VoiceBiometrics.SELF_META_PATH = TMP / "jasper_self_voiceprint.json"
shutil.copy(ROOT / "jasper_core/voice/reference_audio.wav", TMP / "reference_audio.wav")

OWNER     = (ROOT / "workspace/voice_samples/sample_Youssef.wav").read_bytes()
STRANGER  = (ROOT / "workspace/voice_samples/sample_Ahmed.wav").read_bytes()
STRANGER2 = (ROOT / "workspace/voice_samples/sample_Yara.wav").read_bytes()
CHATTERBOX= (ROOT / "voice_tests/chatterbox_egyptian_test.wav").read_bytes()

def load(b: bytes) -> np.ndarray:
    return vp._decode_audio_16k(b)

results = []
def check(name, cond, detail=""):
    ok = bool(cond)
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'} | {name} | {detail}")

bio  = vp.get_biometrics()
pipe = vp.get_pipeline()

# 1. Enroll owner (temporary)
bio.enroll(load(OWNER), 16000, "TEST - temporary (will be cleaned)")
check("1_enroll_owner", bio.is_enrolled() and bio.META_PATH.exists(),
      f"ref={bio.REF_PATH.exists()} meta={bio.META_PATH.exists()}")

# 2. Self (negative) voiceprint from reference_audio.wav
ok = bio.ensure_self_voiceprint()
check("2_self_voiceprint", ok and bio.is_self_enrolled(),
      f"self_enrolled={bio.is_self_enrolled()}")

# 3. Owner ACCEPTED
v = bio.verify(load(OWNER), 16000, auto_enroll=False)
check("3_owner_accepted", v.get("verified") is True,
      f"sim={v.get('similarity')} sim_self={v.get('sim_self')} thr={v.get('threshold')}")

# 4. Stranger REJECTED
v = bio.verify(load(STRANGER), 16000, auto_enroll=False)
check("4_stranger_rejected", v.get("verified") is False,
      f"sim={v.get('similarity')} sim_self={v.get('sim_self')} reason={v.get('reason')}")

# 4b. Second stranger REJECTED
v = bio.verify(load(STRANGER2), 16000, auto_enroll=False)
check("4b_stranger2_rejected", v.get("verified") is False,
      f"sim={v.get('similarity')} reason={v.get('reason')}")

# 5. Chatterbox (JASPER's own voice) REJECTED via double-lock
v = bio.verify(load(CHATTERBOX), 16000, auto_enroll=False)
check("5_chatterbox_rejected", v.get("verified") is False,
      f"sim={v.get('similarity')} sim_self={v.get('sim_self')} reason={v.get('reason')}")

# 6. Barge-In fast path (exactly what the browser calls)
f = pipe.check_speaker_fast(load(OWNER))
check("6a_bargein_owner_verified", f.get("verified") is True and f.get("fast") is True,
      f"sim={f.get('similarity')} sim_self={f.get('sim_self')}")
f = pipe.check_speaker_fast(load(CHATTERBOX))
check("6b_bargein_echo_rejected", f.get("verified") is False,
      f"sim={f.get('similarity')} sim_self={f.get('sim_self')} reason={f.get('reason')}")
f = pipe.check_speaker_fast(load(STRANGER))
check("6c_bargein_stranger_rejected", f.get("verified") is False,
      f"sim={f.get('similarity')} reason={f.get('reason')}")

# 7. Fast-path latency (warm)
t0 = time.time(); pipe.check_speaker_fast(load(OWNER)); lat = (time.time() - t0) * 1000
check("7_fast_latency", lat < 500, f"{lat:.0f}ms (target <500ms)")

# 8. Cleanup temp voiceprints + confirm production untouched
for p in (vp.VoiceBiometrics.REF_PATH, vp.VoiceBiometrics.META_PATH,
          vp.VoiceBiometrics.SELF_PATH, vp.VoiceBiometrics.SELF_META_PATH):
    if p.exists():
        p.unlink()
prod_owner = ROOT / "jasper_core/voice/youssef_voiceprint.npy"
check("8a_cleanup_temp", not (TMP / "youssef_voiceprint.npy").exists(), "temp owner voiceprint removed")
check("8b_production_untouched", not prod_owner.exists(),
      "production youssef_voiceprint.npy ABSENT -> Youssef must enroll his REAL voice")

passed = sum(results)
print(f"\n=== {passed}/{len(results)} PASSED ===")
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if passed == len(results) else 1)
