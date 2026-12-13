import os, shutil, subprocess, threading, time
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
        print(f"✅ صوت Mohammed جاهز! (sampling_rate={_tts_model.sampling_rate}Hz)")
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

def synthesize_to_array(text: str, speaker: str = SPEAKER_NAME) -> tuple:
    """Synthesize text to numpy array. Returns (wav_array, sampling_rate)."""
    tts_inst = get_tts()
    with _tts_lock:
        wav = tts_inst.synthesize(text, speaker=speaker)
    return wav, tts_inst.sampling_rate

def speak_egyptian(text: str, out_path: str = "/tmp/jasper_tts_output.wav", speaker: str = SPEAKER_NAME) -> str:
    """Synthesize text and save to file. Returns the output path."""
    wav, sr = synthesize_to_array(text, speaker)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    sf.write(out_path, wav, sr)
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
