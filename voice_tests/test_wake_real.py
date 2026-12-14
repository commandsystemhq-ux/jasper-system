#!/usr/bin/env python3
"""
Build a REAL wake-test WAV (clap transient + "جاسبر" in Mohammed's voice) and
run the wake_detector on it. Also test NEGATIVE cases (no clap, wrong word).
"""
import sys, os
import numpy as np
import soundfile as sf

sys.path.insert(0, "/home/ubuntu/jasper/laptop_client")
from wake_detector import detect_clap, detect_wake, SR

OUT = "/home/ubuntu/jasper/voice_tests/out"
os.makedirs(OUT, exist_ok=True)

def make_clap(sr=SR, dur_ms=10, amp=0.95) -> np.ndarray:
    """A realistic clap: very short broadband noise burst with a fast snap decay."""
    n = int(sr * dur_ms / 1000)
    t = np.arange(n) / sr
    # broadband noise with a sharp attack
    noise = np.random.randn(n)
    # very fast exponential decay (clap "snap") — high peak-to-RMS ratio
    decay = np.exp(-t * 900.0)
    clap = noise * decay * amp
    # normalise to peak ~amp
    peak = np.max(np.abs(clap)) + 1e-9
    clap = clap / peak * amp
    return clap.astype(np.float32)

def build_wake_wav(path):
    """silence(400ms) + clap + gap(150ms) + 'جاسبر' (Mohammed TTS)."""
    silence = np.zeros(int(SR * 0.40), dtype=np.float32)
    clap = make_clap()
    gap = np.zeros(int(SR * 0.15), dtype=np.float32)
    # load the Mohammed "جاسبر" clip (generate if missing)
    jasper_wav = os.path.join(OUT, "wake_jasper_word.wav")
    if not os.path.exists(jasper_wav):
        _gen_jasper_word(jasper_wav)
    word, sr_w = sf.read(jasper_wav, dtype="float32")
    if sr_w != SR:
        import librosa
        word = librosa.resample(word, orig_sr=sr_w, target_sr=SR).astype(np.float32)
    wav = np.concatenate([silence, clap, gap, word])
    sf.write(path, wav, SR)
    return path

def _gen_word(text: str, path: str):
    """Generate `text` with Mohammed via the local pipeline (no server needed)."""
    import asyncio
    sys.path.insert(0, "/home/ubuntu/jasper")
    from jasper_core.voice_pipeline import get_pipeline
    pipe = get_pipeline()
    mp3, engine = asyncio.run(pipe.text_to_speech(text, "ar", "Mohammed"))
    assert mp3, "TTS failed"
    mp3_path = path + ".mp3"
    with open(mp3_path, "wb") as f:
        f.write(mp3)
    import subprocess
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3_path,
                    "-ar", str(SR), "-ac", "1", path], check=True)
    os.remove(mp3_path)

def _gen_jasper_word(path):
    _gen_word("جاسبر", path)

def main():
    results = {}

    # ── POSITIVE: clap + "جاسبر" ────────────────────────────────────────────
    pos_wav = os.path.join(OUT, "wake_positive.wav")
    build_wake_wav(pos_wav)
    wav, sr = sf.read(pos_wav, dtype="float32")
    r = detect_wake(wav, sr, clap_threshold_db=20.0)
    results["positive"] = r
    pos_ok = r["clap_detected"] and r["wake_word_found"] and r["woken"]
    print(f"[POSITIVE] clap={r['clap_detected']} db={r['clap_db']} word={r['wake_word_found']} "
          f"transcript={r['transcript']!r} woken={r['woken']} -> {'OK' if pos_ok else 'BAD'}")

    # ── NEGATIVE 1: no clap (just "جاسبر") ─────────────────────────────────
    neg1_wav = os.path.join(OUT, "wake_neg_noclap.wav")
    word, _ = sf.read(os.path.join(OUT, "wake_jasper_word.wav"), dtype="float32")
    sf.write(neg1_wav, word, SR)
    wav1, sr1 = sf.read(neg1_wav, dtype="float32")
    r1 = detect_wake(wav1, sr1, clap_threshold_db=20.0)
    results["neg_noclap"] = r1
    neg1_ok = (not r1["clap_detected"]) and (not r1["woken"])
    print(f"[NEG no-clap] clap={r1['clap_detected']} woken={r1['woken']} -> {'OK (no wake)' if neg1_ok else 'BAD (false wake!)'}")

    # ── NEGATIVE 2: clap + wrong word ("صباح الخير") ───────────────────────
    neg2_wav = os.path.join(OUT, "wake_neg_wrongword.wav")
    _gen_word("صباح الخير يا يوسف", os.path.join(OUT, "_tmp_sabah.wav"))
    sabah, _ = sf.read(os.path.join(OUT, "_tmp_sabah.wav"), dtype="float32")
    clap = make_clap()
    gap = np.zeros(int(SR * 0.15), dtype=np.float32)
    sf.write(neg2_wav, np.concatenate([np.zeros(int(SR*0.4),dtype=np.float32), clap, gap, sabah]), SR)
    wav2, sr2 = sf.read(neg2_wav, dtype="float32")
    r2 = detect_wake(wav2, sr2, clap_threshold_db=20.0)
    results["neg_wrongword"] = r2
    neg2_ok = r2["clap_detected"] and (not r2["wake_word_found"]) and (not r2["woken"])
    print(f"[NEG wrong-word] clap={r2['clap_detected']} word={r2['wake_word_found']} "
          f"transcript={r2['transcript']!r} woken={r2['woken']} -> {'OK (no wake)' if neg2_ok else 'BAD (false wake!)'}")

    ok = pos_ok and neg1_ok and neg2_ok
    import json
    with open(os.path.join(OUT, "wake_report.json"), "w") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n=== WAKE TEST: {'ALL PASS' if ok else 'FAILURES PRESENT'} ===")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
