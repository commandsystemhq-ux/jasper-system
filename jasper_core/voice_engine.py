import os, shutil, subprocess, threading
import numpy as np
import torch
import soundfile as sf
from voicetut_tts import VoiceTutTTS

SPEAKER_NAME = "Mohammed"
_tts_model = None
_asr_engine = None
_asr_kind = None
_tts_lock = threading.Lock()
_asr_lock = threading.Lock()

def get_tts():
    global _tts_model
    if _tts_model is None:
        print("🎙️ جاري تحميل صوت Mohammed المصري (VoiceTut-TTS)...")
        _tts_model = VoiceTutTTS.from_pretrained("MohammedAly22/voicetut-tts")
    return _tts_model

def get_ear():
    global _asr_engine, _asr_kind
    if _asr_engine is not None:
        return _asr_engine, _asr_kind

    free_gb = [torch.cuda.mem_get_info(i)[0] / 1e9 for i in range(torch.cuda.device_count())] if torch.cuda.is_available() else [0]
    best_gpu = int(max(range(len(free_gb)), key=lambda i: free_gb[i]))

    # 1) المحاولة الأولى: SOTA Egyptian Arabic (QwenCleo-ASR) لو في مساحة ~4GB فاضية
    if False:  # التبديل لـ Egyptian Whisper FT لضمان توافق صوت Mohammed
        try:
            from qwen_asr import Qwen3ASRModel
            print(f"👂 جاري تحميل أقوى أذن مصرية (QwenCleo-ASR) على cuda:{best_gpu}...")
            _asr_engine = Qwen3ASRModel.from_pretrained(
                "mohammedaly22/QwenCleo-ASR",
                dtype=torch.float16,
                device_map=f"cuda:{best_gpu}",
            )
            _asr_kind = "qwencleo"
            print("✅ تم تفعيل الأذن الفائقة QwenCleo-ASR بنجاح!")
            return _asr_engine, _asr_kind
        except Exception as e:
            print(f"⚠️ تعذر تحميل QwenCleo على GPU ({e})، جاري التبديل للأذن المصرية المكممة...")

    # 2) البديل المصري المخصص والخفيف: whisper-large-v3-arabic-ft-v3-ct2-int8
    from faster_whisper import WhisperModel
    dev, idx, ctype = ("cuda", best_gpu, "int8_float16") if free_gb[best_gpu] >= 2.0 else ("cpu", 0, "int8")
    for repo in ["dev-ahmedhany/whisper-large-v3-arabic-ft-v3-ct2-int8", "turbo", "small"]:
        try:
            print(f"👂 جاري تحميل الأذن ({repo}) على {dev}:{idx if dev=='cuda' else ''}...")
            _asr_engine = WhisperModel(repo, device=dev, device_index=idx, compute_type=ctype)
            _asr_kind = "whisper"
            print(f"✅ تم تفعيل الأذن ({repo}) بنجاح!")
            return _asr_engine, _asr_kind
        except Exception as e:
            print(f"⚠️ محاولة البديل التالي بسبب: {e}")

    return _asr_engine, _asr_kind

def speak_egyptian(text: str, out_path: str = "/kaggle/working/jasper/workspace/jasper_reply.wav", speaker: str = SPEAKER_NAME) -> str:
    tts_inst = get_tts()
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with _tts_lock:
        try:
            res = tts_inst.synthesize(text, speaker=speaker, output=out_path)
            if not os.path.exists(out_path) and res is not None:
                sf.write(out_path, res, getattr(tts_inst, "sampling_rate", 24000))
        except TypeError:
            wav = tts_inst.synthesize(text, speaker=speaker)
            sf.write(out_path, wav, getattr(tts_inst, "sampling_rate", 24000))
    return out_path

def listen_audio(audio_path: str) -> str:
    wav_16k = "/tmp/jasper_ear_input_16k.wav"
    subprocess.run([
        "ffmpeg", "-y", "-nostdin", "-i", audio_path,
        "-ac", "1", "-ar", "16000", "-acodec", "pcm_s16le", wav_16k
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    engine, kind = get_ear()
    with _asr_lock:
        if kind == "qwencleo":
            res = engine.transcribe(audio=wav_16k, language="Arabic")
            return (res[0].text if isinstance(res, list) else str(res)).strip()
        else:
            segs, _ = engine.transcribe(
                wav_16k, language="ar", beam_size=5, temperature=0.0, vad_filter=True,
                initial_prompt="يا جاسبر، أستاذ يوسف، فكك الآلة، جمع الآلة، شيل ضلع التقوية، شيل الموتور، طلاء ذهبي، أحمر، فضي، سلكي"
            )
            return " ".join(s.text.strip() for s in segs).strip()
