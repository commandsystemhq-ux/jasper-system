"""
JASPER Egyptian TTS — Chatterbox (المحرك الوحيد)
=================================================
- Model : AliAbdallah/egyptian-arabic-tts-chatterbox
          (fine-tune جزئي فوق ChatterboxMultilingualTTS — 120 ساعة مصري نقي،
          متدرب على نطق مصري: ق → ء، ج → g، وإيقاع مصري طبيعي)
- Env   : .venv_chatter معزول (ماتلمسش .venv الأساسي أبدًا)
- Voice : متحدث مصري واحد، exaggeration=0.65 + cfg_weight=0.4 (سرعة طبيعية ونبرة بشرية)
- Text  : normalize_for_egyptian_tts() يحوّل الأرقام/النسب/الوحدات/الرموز
          لنطق مصري صريح قبل التوليد:
            L40S  → إل فورتي إس
            40GB  → أربعين جيجا بايت
            100%  → مية في المية
            69°C  → تسعة وستين درجة
          ويقسم النص الطويل لفقرات <= 260 حرف.
- Modes :
    --serve            خادم دائم (JSON-line على stdin/stdout) — الموديل يفضل
                       محمّل "ساخن" فالتوليد التاني سريع جدًا (بدون إعادة تحميل).
    --text ... --out   توليد مرة واحدة (للاختبار).
"""
import io
import os
import re
import sys
import json
import time
import base64
import argparse
import threading
from pathlib import Path

import numpy as np

ROOT = Path("/home/ubuntu/jasper").resolve()
MODEL_REPO = "AliAbdallah/egyptian-arabic-tts-chatterbox"
EXAGGERATION = 0.25  # CONSTITUTION: نبرة رجولية وقورة — أقل مبالغة = صوت أهدأ وأعمق
CFG_WEIGHT = 0.6     # CONSTITUTION: التزام أعلى بالنبرة المرجعية (Baritone)
MAX_CHUNK = 260      # أقصى طول فقرة للتوليد

# ── CONSTITUTION: الصوت الأجش الرجولي الفخم (Baritone) ──────────────────────
# عينة المرجع تخضع لـ:
#   1) خفض Pitch بمقدار -4.5 semitones (مع الحفاظ على الطول الزمني)
#   2) تعزيز ترددات الصدر والـ Bass العميق (100Hz–200Hz) — peaking EQ
#   3) تطبيع ذروة إلى -1 dBFS
BASS_SEMITONES = -4.5
BASS_PEAK_HZ = 150.0    # مركز النطاق 100–200Hz
BASS_PEAK_Q = 0.8
BASS_PEAK_GAIN_DB = 6.0


# ─────────────────────────────────────────────────────────────────────────────
# 1) النطق المصري للأرقام
# ─────────────────────────────────────────────────────────────────────────────
AR_UNITS = {0: "صفر", 1: "واحد", 2: "اتنين", 3: "تلاتة", 4: "أربعة",
            5: "خمسة", 6: "ستة", 7: "سبعة", 8: "ثمانية", 9: "تسعة"}
AR_TEENS = {10: "عشرة", 11: "تلاتشر", 12: "اتناشر", 13: "تلاتشر",
            14: "أربعتشر", 15: "خمستشر", 16: "ستشر", 17: "سبتشر",
            18: "تمنشر", 19: "تسعتشر"}
AR_TENS = {20: "عشرين", 30: "تلاتين", 40: "أربعين", 50: "خمسين",
           60: "ستين", 70: "سبعين", 80: "تمانين", 90: "تسعين"}
AR_HUND = {1: "مية", 2: "اتنين مية", 3: "تلات مية", 4: "أربعمية",
           5: "خمسمية", 6: "ست مية", 7: "سبعمية", 8: "تمانيمية", 9: "تسعمية"}


def _arabic_number(n: int) -> str:
    """69 → تسعة وستين | 40 → أربعين | 100 → مية | 120 → مية وعشرين"""
    n = int(n)
    if n < 0:
        return "سالب " + _arabic_number(-n)
    if n == 0:
        return "صفر"
    parts = []
    if n >= 1_000_000:
        parts.append(_arabic_number(n // 1_000_000) + " مليون")
        n %= 1_000_000
    if n >= 1_000:
        parts.append(_arabic_number(n // 1_000) + " ألف")
        n %= 1_000
    if n >= 100:
        h, r = divmod(n, 100)
        s = AR_HUND[h]
        if r:
            s += " و" + _arabic_number(r)
        parts.append(s)
        n = 0
    if n >= 20:
        t, u = divmod(n, 10)
        parts.append(AR_UNITS[u] + " و" + AR_TENS[t * 10] if u else AR_TENS[t * 10])
    elif n >= 10:
        parts.append(AR_TEENS[n])
    elif n > 0:
        parts.append(AR_UNITS[n])
    return " ".join(parts)


def _num_to_arabic(s: str) -> str:
    """يدعم الكسور: 1.5 → واحد ونص"""
    s = s.replace(",", "")
    if "." in s:
        ip, fp = s.split(".", 1)
        base = _arabic_number(int(ip)) if ip else "صفر"
        fp = fp.rstrip("0")
        if not fp:
            return base
        if fp == "5":
            return base + " ونص"
        return base + " و" + _arabic_number(int(fp))
    return _arabic_number(int(s))


# ─────────────────────────────────────────────────────────────────────────────
# 2) رموز التقنية (حروف + أرقام): الأرقام بنطق إنجليزي منقول
#    L40S → إل فورتي إس | A100 → إيه وان هاندرد | RTX4090 → آر تي إكس فورتي ناينتي زيرو
# ─────────────────────────────────────────────────────────────────────────────
AR_LETTERS = {
    "a": "إيه", "b": "بي", "c": "سي", "d": "دي", "e": "إي", "f": "أف",
    "g": "جي", "h": "إتش", "i": "آي", "j": "جيه", "k": "كي", "l": "إل",
    "m": "إم", "n": "إن", "o": "أو", "p": "بي", "q": "كي", "r": "آر",
    "s": "إس", "t": "تي", "u": "يو", "v": "في", "w": "دابل يو",
    "x": "إكس", "y": "واي", "z": "زي",
}
EN_TR = {
    0: "زيرو", 1: "وان", 2: "تو", 3: "ثري", 4: "فور", 5: "فايف",
    6: "سيكس", 7: "سيفن", 8: "إيت", 9: "ناين", 10: "تن", 11: "إليفن",
    12: "تويلف", 13: "ثيرتين", 14: "فورتين", 15: "فيفتين", 16: "سيكستين",
    17: "سيفتين", 18: "إيتين", 19: "ناينتين", 20: "توينتي", 30: "ثيرتي",
    40: "فورتي", 50: "فيفتي", 60: "سيكستي", 70: "سيفنتي", 80: "إيتي",
    90: "ناينتي",
}


def _tech_number(n: int) -> str:
    n = int(n)
    if n < 20:
        return EN_TR[n]
    if n < 100:
        t, u = divmod(n, 10)
        return EN_TR[t * 10] + (f" {EN_TR[u]}" if u else "")
    if n < 1_000:
        h, r = divmod(n, 100)
        s = EN_TR[h] + " هاندرد"
        return s + (f" {_tech_number(r)}" if r else "")
    if n < 1_000_000:
        k, r = divmod(n, 1_000)
        s = _tech_number(k) + " ثاوزند"
        return s + (f" {_tech_number(r)}" if r else "")
    if n < 1_000_000_000:
        m, r = divmod(n, 1_000_000)
        s = _tech_number(m) + " ميلون"
        return s + (f" {_tech_number(r)}" if r else "")
    return str(n)


def _tech_code(m: re.Match) -> str:
    word = m.group(0)
    out, i = [], 0
    while i < len(word):
        if word[i].isalpha():
            out.append(AR_LETTERS[word[i].lower()])
            i += 1
        else:
            j = i
            while j < len(word) and word[j].isdigit():
                j += 1
            out.append(_tech_number(int(word[i:j])))
            i = j
    return " ".join(out)


# ─────────────────────────────────────────────────────────────────────────────
# 3) normalize_for_egyptian_tts — تحويل النص لنطق مصري صريح
# ─────────────────────────────────────────────────────────────────────────────
_UNIT_MAP = [
    (r"gb|gib", "جيجا بايت"),
    (r"mb|mib", "ميجا بايت"),
    (r"tb|tib", "تيرا بايت"),
    (r"kb|kib", "كيلو بايت"),
    (r"ghz", "جيجا هرتز"),
    (r"mhz", "ميجا هرتز"),
    (r"fps", "فريم في الثانية"),
    (r"ms", "ميلي ثانية"),
]


# ─────────────────────────────────────────────────────────────────────────────
# 2.5) Markdown / جداول / إيموجي — كلام بشري صافي فقط
# ─────────────────────────────────────────────────────────────────────────────
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_MD_URL_RE = re.compile(r"https?://\S+")
_MD_CODEBLOCK_RE = re.compile(r"```[\s\S]*?```")
_MD_INLINE_CODE_RE = re.compile(r"`([^`]*)`")
_EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002190-\U000021FF"
    "\U00002B00-\U00002BFF\U0000FE0F\U0000200D\U00002049\U000020E3]"
)


def strip_markdown_for_tts(text: str) -> str:
    """ينزع كل رموز Markdown والجداول والروابط والإيموجي عشان الـ TTS
    ما تنطقش 'هاشتاج' أو 'شرطة' أو أسماء رموز. الأرقام والوحدات و% و°
    محفوظة (مسار النطق المصري بيشتغل عليها)."""
    if not text:
        return ""
    t = str(text)
    t = _MD_LINK_RE.sub(r"\1", t)            # [label](url) → label
    t = _MD_URL_RE.sub(" ", t)               # روابط حرة → حذف
    t = _MD_CODEBLOCK_RE.sub(" ", t)         # كتل كود → حذف
    t = _MD_INLINE_CODE_RE.sub(r"\1", t)     # `code` → code
    t = t.replace("|", " ")                  # خطوط الجداول
    t = re.sub(r"#{1,6}\s*", " ", t)         # عناوين
    t = re.sub(r"\*\*\*|___", " ", t)        # bold+italic
    t = t.replace("**", " ").replace("__", " ").replace("~~", " ")
    t = t.replace("*", " ").replace("_", " ")
    t = re.sub(r"-{3,}", " ", t)                    # خطوط أفقية (inline + standalone)
    t = re.sub(r"^\s*>\s?", "", t, flags=re.M)         # علامات اقتباس
    t = re.sub(r"^\s*[-•]\s+", "", t, flags=re.M)      # نقاط قوائم
    t = _EMOJI_RE.sub(" ", t)
    t = re.sub(r"[#$&@^+=<>~\\]", " ", t)    # رموز متبقية (نسيب % و° للنطق)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def normalize_for_egyptian_tts(text: str) -> str:
    """
    يحوّل الأرقام والنسب والوحدات والرموز لنطق عربي مصري صريح:
      L40S → إل فورتي إس | 40GB → أربعين جيجا بايت
      100% → مية في المية | 69°C → تسعة وستين درجة
    + ينزع Markdown/الجداول/الإيموجي أولًا (كلام بشري صافي فقط).
    """
    if not text:
        return ""
    t = str(text).strip()
    t = strip_markdown_for_tts(t)
    if not t:
        return ""

    # 1) النسب المئوية: 100% → مية في المية
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s*(?:%|في\s*المية|بالمية)",
               lambda m: _num_to_arabic(m.group(1)) + " في المية", t)

    # 2) الحرارة: 69°C / 69C / 69 درجة → تسعة وستين درجة
    t = re.sub(r"(\d+(?:[.,]\d+)?)\s*(?:°\s*C|°|C\b|درجة(?:\s*سيليزيوس)?)",
               lambda m: _num_to_arabic(m.group(1)) + " درجة", t, flags=re.IGNORECASE)

    # 3) وحدات التخزين والسرعة: 40GB → أربعين جيجا بايت
    for pat, name in _UNIT_MAP:
        t = re.sub(rf"(\d+(?:[.,]\d+)?)\s*{pat}\b",
                   lambda m, name=name: _num_to_arabic(m.group(1)) + " " + name,
                   t, flags=re.IGNORECASE)

    # 4) رموز التقنية (حروف + أرقام): L40S → إل فورتي إس
    t = re.sub(r"\b(?=[A-Za-z0-9]*[A-Za-z])(?=[A-Za-z0-9]*\d)[A-Za-z0-9]+\b",
               _tech_code, t)

    # 5) الأرقام المتبقية: 1,000,000 → مليون | 15 → خمسة عشر
    t = re.sub(r"\b\d{1,3}(?:,\d{3})+\b",
               lambda m: _arabic_number(int(m.group(0).replace(",", ""))), t)
    t = re.sub(r"\b(\d+(?:[.,]\d+)?)\b", lambda m: _num_to_arabic(m.group(1)), t)

    # 6) تنظيف رموز متبقية
    t = t.replace("&", " و ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def split_for_tts(text: str, max_len: int = MAX_CHUNK) -> list:
    """يقسم النص الطويل لفقرات <= max_len حرف (يفضل حدود الجمل)."""
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= max_len:
        return [text]

    sentences = re.split(r"(?<=[.!؟?،؛:])\s+|\n+", text)
    chunks, cur = [], ""
    for s in sentences:
        s = s.strip()
        if not s:
            continue
        if len(s) > max_len:
            # جملة أطول من الحد → قص على حدود الكلمات
            if cur:
                chunks.append(cur)
                cur = ""
            buf = ""
            for w in s.split(" "):
                if buf and len(buf) + len(w) + 1 > max_len:
                    chunks.append(buf)
                    buf = w
                else:
                    buf = (buf + " " + w).strip()
            if buf:
                cur = buf
            continue
        if cur and len(cur) + len(s) + 1 > max_len:
            chunks.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip()
    if cur:
        chunks.append(cur)
    return chunks


# ─────────────────────────────────────────────────────────────────────────────
# 3.5) Baritone reference — الصوت الأجش الرجولي الفخم
# ─────────────────────────────────────────────────────────────────────────────
def _biquad_peaking_coeffs(sr: int, f0: float, Q: float, gain_db: float):
    """RBJ Audio EQ Cookbook — peaking EQ → (b0,b1,b2,a1,a2) normalized."""
    import math
    A = 10 ** (gain_db / 40.0)
    w0 = 2 * math.pi * f0 / sr
    alpha = math.sin(w0) / (2 * Q)
    b0 = 1 + alpha * A
    b1 = -2 * math.cos(w0)
    b2 = 1 - alpha * A
    a0 = 1 + alpha / A
    a1 = -2 * math.cos(w0)
    a2 = 1 - alpha / A
    return [b0 / a0, b1 / a0, b2 / a0, a1 / a0, a2 / a0]


def build_baritone_reference(src_path: str, out_path: str) -> str:
    """CONSTITUTION: عينة المرجع → Baritone أجش وقور:
    -4.5 semitones pitch shift (الطول محفوظ) + chest/bass boost (100–200Hz)
    + peak normalization. النتيجة بتتحفظ على القرص (cached) فبتتبنى مرة واحدة."""
    import soundfile as sf
    import librosa
    from scipy.signal import lfilter

    audio, sr = sf.read(src_path, dtype="float32")
    if audio.ndim > 1:
        audio = audio.mean(axis=1).astype("float32")

    # 1) خفض النبرة 4.5 semitones مع الحفاظ على الطول الزمني
    audio = librosa.effects.pitch_shift(audio, sr=sr, n_steps=BASS_SEMITONES)

    # 2) تعزيز الصدر والـ Bass العميق (100–200Hz)
    b = _biquad_peaking_coeffs(sr, BASS_PEAK_HZ, BASS_PEAK_Q, BASS_PEAK_GAIN_DB)
    audio = lfilter(b[0:3], b[3:5], audio).astype("float32")

    # 3) تطبيع الذروة إلى -1 dBFS
    peak = float(np.abs(audio).max())
    if peak > 1e-9:
        audio = (audio * (0.891 / peak)).astype("float32")

    sf.write(out_path, audio, sr, format="WAV")
    print(f"[Baritone] reference built: {BASS_SEMITONES} st + {BASS_PEAK_GAIN_DB}dB @ {BASS_PEAK_HZ}Hz → {out_path}", flush=True)
    return out_path


# ─────────────────────────────────────────────────────────────────────────────
# 4) محرك Chatterbox
# ─────────────────────────────────────────────────────────────────────────────
class ChatterboxTTS:
    """
    المحرك الوحيد: ChatterboxMultilingualTTS + fine-tune مصري (AliAbdallah).
    تحميل كسول + قفل خيطي (thread-safe) + صوت مرجعي مصري ثابت.
    """
    EXAGGERATION = EXAGGERATION
    CFG_WEIGHT = CFG_WEIGHT
    LANGUAGE_ID = "ar"

    def __init__(self, device: str = "cuda"):
        self.device = device
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is not None:
                return self._model
            import torch
            from chatterbox.mtl_tts import ChatterboxMultilingualTTS
            from huggingface_hub import hf_hub_download
            from safetensors.torch import load_file

            print("[ChatterboxTTS] تحميل الموديل الأساسي ChatterboxMultilingualTTS ...", flush=True)
            model = ChatterboxMultilingualTTS.from_pretrained(device=torch.device(self.device))

            print("[ChatterboxTTS] تحميل الـ fine-tune المصري (AliAbdallah) ...", flush=True)
            ckpt_path = hf_hub_download(MODEL_REPO, filename="model.safetensors")
            ckpt = load_file(ckpt_path, device=self.device)
            model.t3.load_state_dict(ckpt, strict=False)

            # صوت المتحدث المصري المرجعي (من نفس الموديل) — يثبّت النبرة والصوت
            ref_path = hf_hub_download(MODEL_REPO, filename="reference_audio.wav")

            # ── CONSTITUTION: Baritone الأجش — -4.5 st + chest/bass boost (cached) ──
            voice_dir = ROOT / "jasper_core" / "voice"
            voice_dir.mkdir(parents=True, exist_ok=True)
            baritone_path = voice_dir / "reference_audio_baritone.wav"
            cond_path = ref_path
            try:
                src_mtime = Path(ref_path).stat().st_mtime
                if not baritone_path.exists() or baritone_path.stat().st_mtime < src_mtime:
                    build_baritone_reference(ref_path, str(baritone_path))
                cond_path = str(baritone_path)
            except Exception as e:
                print(f"[ChatterboxTTS] baritone build failed ({e}) — using raw reference", flush=True)

            model.prepare_conditionals(cond_path, exaggeration=self.EXAGGERATION)

            model.t3.eval()
            model.s3gen.eval()
            model.ve.eval()
            self._model = model
            print("[ChatterboxTTS] جاهز. (24kHz, متحدث مصري واحد)", flush=True)
            return model

    def synthesize(self, text: str) -> tuple:
        """text → (np.float32 mono @ model.sr, meta)"""
        model = self._load()
        norm = normalize_for_egyptian_tts(text)
        chunks = split_for_tts(norm)
        wavs = []
        t0 = time.perf_counter()
        for c in chunks:
            wav = model.generate(
                c,
                language_id=self.LANGUAGE_ID,
                exaggeration=self.EXAGGERATION,
                cfg_weight=self.CFG_WEIGHT,
            )
            wavs.append(wav.squeeze().cpu().numpy().astype(np.float32))
        gen_time = time.perf_counter() - t0
        audio = np.concatenate(wavs) if len(wavs) > 1 else wavs[0]
        return audio, {
            "chunks": len(chunks),
            "gen_time_sec": round(gen_time, 3),
            "sr": int(model.sr),
            "normalized": norm,
        }


# ─────────────────────────────────────────────────────────────────────────────
# 5) أوضاع التشغيل
# ─────────────────────────────────────────────────────────────────────────────
def _serve() -> None:
    """
    خادم دائم: JSON-line على stdin → JSON-line على stdout.
    الطلب : {"id": 1, "text": "..."}
    الرد  : {"id": 1, "ok": true, "wav_b64": "...", "sr": 24000,
             "duration_sec": 3.2, "gen_time_sec": 1.1, "chunks": 1}
    الموديل بيتحمّل مرة واحدة ويفضل ساخن → استجابات سريعة.
    """
    import soundfile as sf
    tts = ChatterboxTTS()
    # رسائل التحميل على stderr — قناة stdout مخصصة لبروتوكول JSON فقط
    real_stdout = sys.stdout
    sys.stdout = sys.stderr
    try:
        tts._load()  # إحماء قبل أول طلب
    finally:
        sys.stdout = real_stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        rid = None
        try:
            req = json.loads(line)
            rid = req.get("id")
            text = req.get("text", "")
            t0 = time.perf_counter()
            audio, meta = tts.synthesize(text)
            buf = io.BytesIO()
            sf.write(buf, np.ascontiguousarray(audio, dtype=np.float32),
                     meta["sr"], format="WAV")
            resp = {
                "id": rid, "ok": True,
                "wav_b64": base64.b64encode(buf.getvalue()).decode(),
                "sr": meta["sr"],
                "duration_sec": round(len(audio) / meta["sr"], 3),
                "gen_time_sec": meta["gen_time_sec"],
                "chunks": meta["chunks"],
                "total_time_sec": round(time.perf_counter() - t0, 3),
            }
        except Exception as e:  # noqa: BLE001
            resp = {"id": rid, "ok": False, "error": str(e)}
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def _one_shot(args) -> None:
    import soundfile as sf
    text = args.text if args.text is not None else sys.stdin.read()
    tts = ChatterboxTTS(args.device)
    t0 = time.perf_counter()
    audio, meta = tts.synthesize(text)
    out = args.out or str(ROOT / "voice_tests" / "chatterbox_out.wav")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, np.ascontiguousarray(audio, dtype=np.float32), meta["sr"], format="WAV")
    result = {
        "ok": True, "out": out, "sr": meta["sr"],
        "duration_sec": round(len(audio) / meta["sr"], 3),
        "gen_time_sec": meta["gen_time_sec"],
        "chunks": meta["chunks"],
        "normalized": meta["normalized"],
        "total_time_sec": round(time.perf_counter() - t0, 3),
    }
    print(json.dumps(result, ensure_ascii=False))


def main() -> None:
    ap = argparse.ArgumentParser(description="JASPER Egyptian Chatterbox TTS")
    ap.add_argument("--serve", action="store_true", help="خادم دائم (JSON-line stdin/stdout)")
    ap.add_argument("--text", help="النص (أو من stdin)")
    ap.add_argument("--out", help="مسار ملف WAV الناتج")
    ap.add_argument("--device", default="cuda")
    args = ap.parse_args()
    if args.serve:
        _serve()
    else:
        _one_shot(args)


if __name__ == "__main__":
    main()
