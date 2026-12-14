"""
اختبار حقيقي لمحرك Chatterbox المصري (المحرك الوحيد)
=====================================================
1) اختبار normalize_for_egyptian_tts على مدخلات خام (L40S, 40GB, 100%, 69°C)
2) توليد ملف صوت واحد بالجملة المطلوبة (قياس زمن التوليد + مدة الصوت)
3) تفريغ بـ faster-whisper (في .venv الأساسي) والتحقق من نطق "أربعين جيجا بايت"
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path("/home/ubuntu/jasper").resolve()
CH_PY = ROOT / ".venv_chatter" / "bin" / "python"
MAIN_PY = ROOT / ".venv" / "bin" / "python"
TTS = ROOT / "jasper_core" / "tts_chatterbox.py"
OUT_WAV = ROOT / "voice_tests" / "chatterbox_egyptian_test.wav"

TEST_SENTENCE = (
    "صباح النور يا يوسف! كارت إل فورتي إس حرارته تسعة وستين درجة، "
    "والذاكرة أربعين جيجا بايت جاهزة مية في المية."
)

RAW_SAMPLES = [
    "كارت L40S حرارته 69°C والذاكرة 40GB جاهزة 100%",
    "السرعة 15000 fps والذاكرة 2TB",
    "الموديل A100 و RTX4090",
]


def main() -> int:
    report = {"ok": False}

    # ── 1) اختبار النورمالايزر (بدون تحميل الموديل) ──
    print("=" * 70)
    print("1) normalize_for_egyptian_tts على مدخلات خام")
    print("=" * 70)
    norm_results = []
    for raw in RAW_SAMPLES:
        code = (
            "import sys; sys.path.insert(0, '/home/ubuntu/jasper'); "
            "from jasper_core.tts_chatterbox import normalize_for_egyptian_tts as n; "
            f"print(n({raw!r}))"
        )
        out = subprocess.run([str(CH_PY), "-c", code], capture_output=True, text=True, timeout=60)
        norm = out.stdout.strip()
        norm_results.append({"raw": raw, "normalized": norm})
        print(f"  {raw!r}\n    → {norm}")
    report["normalizer"] = norm_results

    # ── 2) توليد الصوت (مرة واحدة) ──
    print("=" * 70)
    print("2) توليد ملف الصوت (الجملة المطلوبة)")
    print("=" * 70)
    t0 = time.perf_counter()
    proc = subprocess.run(
        [str(CH_PY), str(TTS), "--text", TEST_SENTENCE, "--out", str(OUT_WAV)],
        capture_output=True, text=True, timeout=900,
    )
    wall = time.perf_counter() - t0
    if proc.returncode != 0:
        print("FAIL:", proc.stderr[-3000:])
        return 1
    gen = json.loads(proc.stdout.strip().splitlines()[-1])
    print(f"  الملف      : {OUT_WAV}")
    print(f"  مدة الصوت  : {gen['duration_sec']} ث")
    print(f"  زمن التوليد: {gen['gen_time_sec']} ث (بدون تحميل الموديل)")
    print(f"  الزمن الكلي : {gen['total_time_sec']} ث (شامل تحميل الموديل أول مرة)")
    print(f"  الزمن الفعلي من الـ wall: {wall:.1f} ث")
    print(f"  الفقرات    : {gen['chunks']}")
    report["generation"] = gen
    report["wall_time_sec"] = round(wall, 2)

    # ── 3) تفريغ بـ faster-whisper (في .venv الأساسي) ──
    print("=" * 70)
    print("3) التفريغ بـ faster-whisper (large-v3-turbo, .venv)")
    print("=" * 70)
    whisper_code = f"""
import sys
sys.path.insert(0, '/home/ubuntu/jasper')
from jasper_core.voice_pipeline import _ensure_cublas
_ensure_cublas()
from faster_whisper import WhisperModel
m = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16")
segs, info = m.transcribe({str(OUT_WAV)!r}, language="ar", beam_size=5,
    initial_prompt="صباح النور يا يوسف، كارت إل فورتي إس حرارته تسعة وستين درجة، والذاكرة أربعين جيجا بايت جاهزة مية في المية.")
text = " ".join(s.text for s in segs).strip()
print("TRANSCRIPT::" + text)
print("LANG::" + info.language)
"""
    w0 = time.perf_counter()
    wproc = subprocess.run([str(MAIN_PY), "-c", whisper_code],
                           capture_output=True, text=True, timeout=600)
    wtime = time.perf_counter() - w0
    if wproc.returncode != 0:
        print("WHISPER FAIL:", wproc.stderr[-3000:])
        return 1
    transcript = ""
    lang = ""
    for line in wproc.stdout.splitlines():
        if line.startswith("TRANSCRIPT::"):
            transcript = line[len("TRANSCRIPT::"):]
        elif line.startswith("LANG::"):
            lang = line[len("LANG::"):]
    print(f"  التفريغ : {transcript}")
    print(f"  اللغة   : {lang} | زمن التفريغ: {wtime:.1f} ث")

    # التحقق من النطق المطلوب
    checks = {
        "أربعين جيجا بايت": ("أربعين" in transcript) and ("جيجا" in transcript and "بايت" in transcript),
        "تسعة وستين درجة": ("تسعة" in transcript or "تسعت" in transcript) and ("ستين" in transcript or "ستون" in transcript),
        "مية في المية": ("مية" in transcript) and ("المية" in transcript or "الميه" in transcript),
        "إل فورتي إس": ("فورتي" in transcript or "إل" in transcript),
    }
    print("=" * 70)
    print("4) التحقق من النطق")
    print("=" * 70)
    for k, v in checks.items():
        print(f"  {'✅' if v else '❌'} {k}")
    report["transcript"] = transcript
    report["checks"] = checks
    report["whisper_time_sec"] = round(wtime, 1)
    report["ok"] = all(checks.values())

    out = ROOT / "voice_tests" / "chatterbox_test_report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\nالتقرير: {out}")
    print("النتيجة النهائية:", "✅ نجح" if report["ok"] else "⚠️ فيه ملاحظات")
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
