"""
JASPER Wake Word Detector (clap + "جاسبر")
==========================================

Detects the wake sequence: a clap transient followed by the word "جاسبر".

Architecture (simple & robust):
  1. **Clap detection**: simple energy-spike detector (finds the loudest
     transient that is sharp and decays fast).
  2. **Keyword detection**: phonetic match (first char in {ج,غ,ق}, last char
     in {ر,ل,ف}, length 4-7). Robust to TTS/whisper variants.
  3. **Wake**: clap detected AND keyword found (in the whole buffer).

This is intentionally simple — the clap is just a trigger to get JASPER's
attention, and the keyword is the real wake word. The voiceprint check
(separate module) verifies it's Youssef's voice.

Dependencies: numpy, soundfile, faster-whisper (optional, for transcription).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np

SR = 16000  # target sample rate
WAKE_WORD = "جاسبر"


# ─── Audio I/O ────────────────────────────────────────────────────────────────
def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    """Read a WAV file and return (audio_float32_mono, sample_rate)."""
    import soundfile as sf
    audio, sr = sf.read(str(path), dtype="float32", always_2d=False)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    return audio, sr


def resample(audio: np.ndarray, sr: int, target_sr: int = SR) -> np.ndarray:
    """Resample audio to target_sr using linear interpolation (simple, no deps)."""
    if sr == target_sr:
        return audio
    n_out = int(len(audio) * target_sr / sr)
    if n_out <= 1:
        return np.zeros(1, dtype=np.float32)
    x_old = np.linspace(0.0, 1.0, num=len(audio))
    x_new = np.linspace(0.0, 1.0, num=n_out)
    return np.interp(x_new, x_old, audio).astype(np.float32)


# ─── Clap detection (simple energy-spike) ────────────────────────────────────
def detect_clap(audio: np.ndarray, sr: int = SR,
                threshold_db: float = 20.0) -> tuple[int, float]:
    """
    Detect a clap transient (sharp energy spike with fast decay).

    Returns (sample_index, db_above_floor). sample_index = -1 if not found.
    """
    win = int(sr * 0.010)  # 10 ms frames
    hop = int(sr * 0.005)  # 5 ms hop
    n_frames = max(1, (len(audio) - win) // hop + 1)

    rms = np.empty(n_frames, dtype=np.float32)
    peak = np.empty(n_frames, dtype=np.float32)
    for i in range(n_frames):
        s = audio[i * hop: i * hop + win]
        if s.size < win:
            break
        rms[i] = float(np.sqrt(np.mean(s * s) + 1e-12))
        peak[i] = float(np.max(np.abs(s)))
    rms = rms[:n_frames]
    peak = peak[:n_frames]

    # Local noise floor (median of preceding 80 ms)
    pre = max(1, int(80 / 5))
    best_idx, best_score, best_db = -1, -1.0, 0.0
    for i in range(n_frames):
        lo = max(0, i - pre)
        floor = float(np.median(rms[lo:i])) if i > lo else float(np.median(rms))
        floor = max(floor, 1e-9)
        db = 20.0 * float(np.log10(rms[i] / floor))
        sharp = float(peak[i] / (rms[i] + 1e-9))  # clap ~ 3-6, speech ~ 1.5-2.5
        if i + 3 < n_frames:
            decay_ratio = float(rms[i] / (rms[i + 3] + 1e-9))  # high = fast decay
        else:
            decay_ratio = 1.0
        # Hard gate: a real clap must be LOUD, SHARP and FAST-DECAYING.
        # Speech onsets (plosives like "ج") fail at least one of these, so the
        # start of speech is never misread as a clap.
        if rms[i] < 0.05 or decay_ratio < 2.0 or sharp < 2.2:
            continue
        # Combined score: loud + sharp + fast-decay
        score = db + 2.0 * np.log10(sharp + 1e-9) + np.log10(decay_ratio + 1e-9)
        if score > best_score:
            best_score, best_idx, best_db = score, i, db

    if best_idx < 0 or best_db < threshold_db:
        return -1, round(best_db, 2)
    return best_idx * hop, round(best_db, 2)


# ─── Phonetic keyword match ───────────────────────────────────────────────────
def _phonetic_match(cand: str) -> bool:
    """Match 'جاسبر' variants: first in {ج,غ,ق}, last in {ر,ل,ف}, len 4-7."""
    c = cand.strip()
    if not (4 <= len(c) <= 7):
        return False
    first_ok = c[0] in "جغق"
    last_ok = c[-1] in "رلف"
    return first_ok and last_ok


def _keyword_in_text(text: str) -> bool:
    """Check if the wake word (or a near-variant) is in the text."""
    norm = re.sub(r"[\u064B-\u0652\u0640]", "", text)
    low = text.lower()
    tokens = re.findall(r"[\u0600-\u06FF]+|[a-zA-Z]+", norm)
    no_space = norm.replace(" ", "")
    if any(_phonetic_match(t) for t in tokens) or _phonetic_match(no_space):
        return True
    # Safety-net variant list
    variants = ["جاسبر", "جوزبور", "جاسبور", "جاسبير", "جوزبر", "جاسبره",
                "غوزبور", "غوزبر", "غاسبور", "غاسبير", "غوزبره", "غزبور", "غزبر",
                "جوسبر", "جوسبور", "غوسبر", "غوسبور",
                "gosborg", "gosbor", "gaspur", "gasper", "gzborg",
                "jaspur", "jasper", "jasbar", "jasber"]
    return any(v in norm or v in low for v in variants)


# ─── Full wake detection ──────────────────────────────────────────────────────
def detect_wake(audio: np.ndarray, sr: int = SR,
                clap_threshold_db: float = 20.0,
                whisper_model=None) -> dict:
    """
    Detect the wake sequence: a clap transient followed by "جاسبر".

    Returns a dict with:
      - clap_detected, clap_index, clap_db
      - transcript (if whisper available)
      - wake_word_found
      - woken (clap AND keyword)
    """
    result = {
        "clap_detected": False, "clap_index": -1, "clap_db": 0.0,
        "transcript": "", "wake_word_found": False, "woken": False,
    }

    # 2. Keyword detection (transcribe with whisper if available)
    model = whisper_model
    if model is None:
        try:
            from faster_whisper import WhisperModel
            model = WhisperModel("small", device="cpu", compute_type="int8")
        except Exception:
            model = None
    kw_start_sec = None
    if model is not None:
        try:
            segs_gen, _ = model.transcribe(audio, language="ar", beam_size=3)
            segs = list(segs_gen)  # materialize the generator
            text = " ".join(s.text.strip() for s in segs).strip()
            result["transcript"] = text
            result["wake_word_found"] = _keyword_in_text(text)
            # Find the keyword's start time (first segment containing it)
            if result["wake_word_found"]:
                for s in segs:
                    if _keyword_in_text(s.text):
                        kw_start_sec = s.start
                        break
        except Exception as e:
            result["transcript"] = f"[transcribe error: {e}]"
    else:
        # No whisper — fall back to a simple heuristic (clap is enough for wake)
        result["transcript"] = "[whisper unavailable]"
        result["wake_word_found"] = True  # assume keyword present if clap detected

    # 3. Clap detection (whole buffer)
    clap_idx, clap_db = detect_clap(audio, sr, threshold_db=clap_threshold_db)
    result["clap_db"] = clap_db
    if clap_idx >= 0:
        result["clap_detected"] = True
        result["clap_index"] = clap_idx

    # 4. Wake = clap AND keyword
    result["woken"] = result["clap_detected"] and result["wake_word_found"]
    return result


# ─── CLI self-test ────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import json
    import soundfile as sf
    import numpy as np

    OUT = Path(__file__).resolve().parent.parent / "voice_tests" / "out"
    OUT.mkdir(parents=True, exist_ok=True)

    def _clap(n=12, amp=0.9):
        t = np.arange(n * SR) / SR
        env = np.exp(-t * 220.0)
        return (amp * env * np.random.randn(len(t))).astype(np.float32)

    def _sil(ms):
        return np.zeros(int(ms / 1000 * SR), dtype=np.float32)

    # Generate test WAVs
    word, sr_w = sf.read(str(OUT / "wake_jasper_word.wav"), dtype="float32")
    word = resample(word, sr_w, SR)

    pos = np.concatenate([_sil(400), _clap(), _sil(150), word])
    sf.write(str(OUT / "wake_positive.wav"), pos, SR)

    neg1 = word.copy()
    sf.write(str(OUT / "wake_neg_noclap.wav"), neg1, SR)

    sabah, sr_s = sf.read(str(OUT / "_tmp_sabah.wav"), dtype="float32")
    sabah = resample(sabah, sr_s, SR)
    neg2 = np.concatenate([_sil(400), _clap(), _sil(150), sabah])
    sf.write(str(OUT / "wake_neg_wrongword.wav"), neg2, SR)

    # Run detection
    report = {}
    for name, path in [
        ("positive", OUT / "wake_positive.wav"),
        ("neg_noclap", OUT / "wake_neg_noclap.wav"),
        ("neg_wrongword", OUT / "wake_neg_wrongword.wav"),
    ]:
        audio, sr = read_wav(path)
        audio = resample(audio, sr, SR)
        r = detect_wake(audio, SR)
        report[name] = r
        print(f"[{name.upper()}] clap={r['clap_detected']} db={r['clap_db']} "
              f"word={r['wake_word_found']} transcript={r['transcript']!r} "
              f"woken={r['woken']}")

    # Verify
    ok = (report["positive"]["woken"]
          and not report["neg_noclap"]["woken"]
          and not report["neg_wrongword"]["woken"])
    print(f"\n=== WAKE TEST: {'PASS' if ok else 'FAILURES PRESENT'} ===")
    (OUT / "wake_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit(0 if ok else 1)
