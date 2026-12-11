import os, shutil, subprocess, threading
import numpy as np
import soundfile as sf
from faster_whisper import WhisperModel
from voicetut_tts import VoiceTutTTS

SPEAKER_NAME = "Mohammed"
_tts_model = None
_whisper_model = None
_tts_lock = threading.Lock()
_whisper_lock = threading.Lock()

def get_tts():
    global _tts_model
    if _tts_model is None:
        print("🎙️ جاري تحميل صوت Mohammed المصري...")
        _tts_model = VoiceTutTTS.from_pretrained("MohammedAly22/voicetut-tts")
    return _tts_model

def get_whisper():
    global _whisper_model
    if _whisper_model is None:
        print("👂 جاري تجهيز أذن JASPER (faster-whisper small)...")
        _whisper_model = WhisperModel("small", device="cpu", compute_type="int8")
    return _whisper_model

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
    cmd = ["ffmpeg", "-nostdin", "-threads", "0", "-i", audio_path,
           "-f", "s16le", "-ac", "1", "-acodec", "pcm_s16le", "-ar", "16000", "-"]
    raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
    audio_np = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    model = get_whisper()
    with _whisper_lock:
        segments, _ = model.transcribe(
            audio_np, language="ar", beam_size=3,
            initial_prompt="يا جاسبر، أستاذ يوسف، طلاء ذهبي، أحمر، أزرق، فضي، لف، وقف، سلكي، هولوجرام"
        )
    return " ".join(s.text.strip() for s in segments).strip()
