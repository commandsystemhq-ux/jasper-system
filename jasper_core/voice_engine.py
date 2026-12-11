import os, shutil, subprocess, threading
import numpy as np
import torch
import soundfile as sf
from faster_whisper import WhisperModel
from voicetut_tts import VoiceTutTTS

SPEAKER_NAME = "Mohammed"
_tts_model = None
_asr_engine = None
_tts_lock = threading.Lock()
_asr_lock = threading.Lock()

def get_tts():
    global _tts_model
    if _tts_model is None:
        print("🎙️ جاري تحميل صوت Mohammed المصري (VoiceTut-TTS)...")
        _tts_model = VoiceTutTTS.from_pretrained("MohammedAly22/voicetut-tts")
    return _tts_model

def get_ear():
    global _asr_engine
    if _asr_engine is not None:
        return _asr_engine
    free_gb = [torch.cuda.mem_get_info(i)[0] / 1e9 for i in range(torch.cuda.device_count())] if torch.cuda.is_available() else [0]
    best_gpu = int(max(range(len(free_gb)), key=lambda i: free_gb[i]))
    dev, idx, ctype = ("cuda", best_gpu, "int8_float16") if free_gb[best_gpu] >= 2.2 else ("cpu", 0, "int8")
    for repo in ["dev-ahmedhany/whisper-large-v3-arabic-ft-v3-ct2-int8", "turbo", "small"]:
        try:
            print(f"👂 جاري تحميل الأذن المصرية ({repo}) على {dev}:{idx if dev=='cuda' else ''}...")
            _asr_engine = WhisperModel(repo, device=dev, device_index=idx, compute_type=ctype)
            print(f"✅ تم تفعيل الأذن ({repo}) بنجاح!")
            return _asr_engine
        except Exception as e:
            print(f"⚠️ تجربة البديل التالي بسبب: {e}")
    return _asr_engine

get_whisper = get_ear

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

    engine = get_ear()
    with _asr_lock:
        segs, _ = engine.transcribe(
            wav_16k, language="ar", beam_size=5, temperature=0.0, vad_filter=True,
            initial_prompt="يا جاسبر، أستاذ يوسف، فكك الآلة، جمع الآلة، شيل ضلع التقوية، شيل الموتور، طلاء ذهبي، أحمر، فضي، أشعة سينية، هرم"
        )
    return " ".join(s.text.strip() for s in segs).strip()
