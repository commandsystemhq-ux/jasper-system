import asyncio, subprocess, shutil
import numpy as np
from concurrent.futures import ThreadPoolExecutor
import edge_tts
from gtts import gTTS
from faster_whisper import WhisperModel

VOICE_NAME = "ar-EG-ShakirNeural"
_whisper_model = None

def _get_whisper():
    global _whisper_model
    if _whisper_model is None:
        print("👂 جاري تجهيز أذن JASPER (faster-whisper small)...")
        _whisper_model = WhisperModel("small", device="cpu", compute_type="int8")
    return _whisper_model

def _load_audio_16k(audio_path: str) -> np.ndarray:
    """قراءة أي ملف صوتي وتحويله إلى 16kHz float32 بدون استخدام PyAV"""
    if shutil.which("ffmpeg"):
        cmd = ["ffmpeg", "-nostdin", "-threads", "0", "-i", audio_path,
               "-f", "s16le", "-ac", "1", "-acodec", "pcm_s16le", "-ar", "16000", "-"]
        raw = subprocess.check_output(cmd, stderr=subprocess.DEVNULL)
        return np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    import librosa
    y, _ = librosa.load(audio_path, sr=16000, mono=True)
    return y.astype(np.float32)

def speak_arabic(text: str, out_path: str = "/kaggle/working/jasper/workspace/jasper_reply.mp3") -> str:
    """توليد صوت مصري طبيعي ar-EG-ShakirNeural مع بديل تلقائي"""
    try:
        async def _gen():
            comm = edge_tts.Communicate(text, VOICE_NAME)
            await comm.save(out_path)
        with ThreadPoolExecutor(max_workers=1) as ex:
            ex.submit(lambda: asyncio.run(_gen())).result()
        print("🎙️ [تم توليد الصوت بصوت شاكر المصري - edge-tts]")
    except Exception:
        gTTS(text=text, lang="ar").save(out_path)
        print("🎙️ [تم توليد الصوت عبر gTTS العربي]")
    return out_path

def listen_audio(audio_path: str) -> str:
    """تحويل كلامك من ملف صوت لنص"""
    model = _get_whisper()
    audio_np = _load_audio_16k(audio_path)
    segments, _ = model.transcribe(audio_np, language="ar", beam_size=3)
    return " ".join(s.text.strip() for s in segments).strip()
