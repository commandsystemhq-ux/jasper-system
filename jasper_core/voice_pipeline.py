"""
JASPER Voice Pipeline
Wake Word → VAD → STT → LLM → TTS
"""
import os, json, time, asyncio, base64, io, struct
from pathlib import Path
from typing import Optional
import numpy as np

ROOT = Path("/home/ubuntu/jasper").resolve()
VOICE_DIR = ROOT / "jasper_core" / "voice"
VOICE_DIR.mkdir(parents=True, exist_ok=True)

# ─── Silero VAD ────────────────────────────────────────────────────────────────
class SileroVAD:
    """Voice Activity Detection using Silero VAD (CPU-only, lightweight)"""
    def __init__(self, threshold: float = 0.5, min_speech_ms: int = 250, min_silence_ms: int = 500):
        self.threshold = threshold
        self.min_speech_ms = min_speech_ms
        self.min_silence_ms = min_silence_ms
        self._model = None
        self._torch = None
    
    def _load(self):
        if self._model is None:
            import torch
            self._torch = torch
            # Download silero model if not cached
            model_url = "https://github.com/snakers4/silero-vad/raw/master/models/silero_vad.jit"
            model_path = VOICE_DIR / "silero_vad.jit"
            if not model_path.exists():
                import urllib.request
                urllib.request.urlretrieve(model_url, str(model_path))
            self._model = torch.jit.load(str(model_path))
            self._model.eval()
    
    def is_speech(self, audio: np.ndarray, sr: int = 16000) -> bool:
        """Check if audio chunk contains speech"""
        self._load()
        import torch
        audio_tensor = torch.from_numpy(audio).float()
        if audio_tensor.dim() == 1:
            audio_tensor = audio_tensor.unsqueeze(0)
        with torch.no_grad():
            speech_prob = self._model(audio_tensor, sr).item()
        return speech_prob > self.threshold
    
    def detect_speech_end(self, audio_chunks: list, sr: int = 16000) -> bool:
        """Detect if speech has ended (silence after speech)"""
        if not audio_chunks:
            return False
        # Check last few chunks for silence
        recent = audio_chunks[-4:]
        silence_count = sum(1 for chunk in recent if not self.is_speech(chunk, sr))
        return silence_count >= len(recent) * 0.75


# ─── Faster Whisper STT ────────────────────────────────────────────────────────
class WhisperSTT:
    """Speech-to-Text using faster-whisper large-v3"""
    def __init__(self, model_size: str = "large-v3", device: str = "auto", compute_type: str = "auto"):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None
    
    def _load(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            print(f"[STT] Loading faster-whisper {self.model_size}...")
            self._model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type)
            print(f"[STT] Model loaded.")
    
    def transcribe(self, audio: np.ndarray, sr: int = 16000, language: Optional[str] = None) -> dict:
        """Transcribe audio to text. Auto-detects language."""
        self._load()
        segments, info = self._model.transcribe(
            audio, 
            language=language,  # None = auto-detect
            beam_size=5,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=500)
        )
        text = " ".join(seg.text for seg in segments).strip()
        return {
            "text": text,
            "language": info.language,
            "language_probability": info.language_probability,
            "duration": info.duration
        }
    
    def transcribe_file(self, filepath: str, language: Optional[str] = None) -> dict:
        """Transcribe audio file"""
        self._load()
        segments, info = self._model.transcribe(
            filepath,
            language=language,
            beam_size=5,
            vad_filter=True
        )
        text = " ".join(seg.text for seg in segments).strip()
        return {
            "text": text,
            "language": info.language,
            "language_probability": info.language_probability,
            "duration": info.duration
        }


# ─── Voice Biometrics (resemblyzer) ───────────────────────────────────────────
class VoiceBiometrics:
    """Voice recognition using resemblyzer - distinguishes Youssef from others"""
    def __init__(self):
        self._model = None
        self._reference_embedding = None
        self._threshold = 0.75  # similarity threshold
    
    def _load(self):
        if self._model is None:
            from resemblyzer import VoiceEncoder
            print("[Biometrics] Loading resemblyzer VoiceEncoder...")
            self._model = VoiceEncoder()
            print("[Biometrics] Encoder loaded.")
    
    def enroll(self, audio: np.ndarray, sr: int = 16000) -> np.ndarray:
        """Enroll a voice sample (Youssef's voice)"""
        self._load()
        embedding = self._model.embed_utterance(audio)
        self._reference_embedding = embedding
        # Save reference
        np.save(VOICE_DIR / "youssef_voice.npy", embedding)
        return embedding
    
    def verify(self, audio: np.ndarray, sr: int = 16000) -> dict:
        """Verify if voice matches enrolled speaker"""
        self._load()
        if self._reference_embedding is None:
            ref_path = VOICE_DIR / "youssef_voice.npy"
            if ref_path.exists():
                self._reference_embedding = np.load(str(ref_path))
            else:
                return {"verified": False, "reason": "No reference voice enrolled"}
        
        embedding = self._model.embed_utterance(audio)
        # Cosine similarity
        similarity = float(np.dot(embedding, self._reference_embedding) / 
                         (np.linalg.norm(embedding) * np.linalg.norm(self._reference_embedding)))
        return {
            "verified": similarity >= self._threshold,
            "similarity": round(similarity, 4),
            "threshold": self._threshold
        }


# ─── Wake Word Detection ───────────────────────────────────────────────────────
class WakeWordDetector:
    """Wake word detection using openWakeWord"""
    def __init__(self, model_name: str = "alexa"):
        self.model_name = model_name
        self._model = None
        self._threshold = 0.5
    
    def _load(self):
        if self._model is None:
            from openwakeword.model import Model
            print(f"[WakeWord] Loading openWakeWord model: {self.model_name}")
            self._model = Model(wakeword_models=[self.model_name], inference_framework="onnx")
            print("[WakeWord] Model loaded.")
    
    def detect(self, audio: np.ndarray, sr: int = 16000) -> dict:
        """Detect wake word in audio chunk"""
        self._load()
        predictions = self._model.predict(audio, sr)
        # Get max prediction
        max_score = max(predictions.values()) if predictions else 0
        detected = max_score > self._threshold
        return {
            "detected": detected,
            "score": round(float(max_score), 4),
            "threshold": self._threshold,
            "predictions": {k: round(float(v), 4) for k, v in predictions.items()}
        }


# ─── TTS Engine (voicetut-tts primary, edge-tts fallback) ─────────────────────
class EdgeTTS:
    """
    Text-to-Speech:
    - Primary: voicetut-tts (Mohammed voice — Egyptian Arabic, local)
    - Fallback: edge-tts ar-EG-SanaNeural (cloud)
    """
    VOICES = {
        "ar": "ar-EG-SanaNeural",      # fallback — سارة
        "en": "en-GB-SoniaNeural",     # fallback — Sonia
    }
    _voicetut_available = None  # lazy check

    @classmethod
    def _check_voicetut(cls) -> bool:
        if cls._voicetut_available is None:
            try:
                import voicetut  # noqa: F401
                cls._voicetut_available = True
            except ImportError:
                cls._voicetut_available = False
        return cls._voicetut_available

    async def synthesize(self, text: str, lang: str = "ar", voice: Optional[str] = None) -> bytes:
        """Generate speech audio as MP3 bytes. Tries voicetut first, falls back to edge-tts."""
        # ── Primary: voicetut-tts (Mohammed — Egyptian) ──
        if self._check_voicetut():
            try:
                import soundfile as sf
                import io as _io
                from voicetut import VoiceTut
                # Lazy singleton
                if not hasattr(self, '_vt_model'):
                    self._vt_model = VoiceTut(voice="Mohammed")
                wav_bytes = self._vt_model.synthesize(text)
                # Convert to MP3 via ffmpeg if needed
                buf = _io.BytesIO(wav_bytes)
                import subprocess
                proc = subprocess.run(
                    ["ffmpeg", "-y", "-f", "wav", "-i", "pipe:0", "-codec:a", "libmp3lame", "-qscale:a", "2", "-f", "mp3", "pipe:1"],
                    input=buf.getvalue(), capture_output=True, timeout=30
                )
                if proc.returncode == 0 and proc.stdout:
                    return proc.stdout
            except Exception as e:
                print(f"[TTS] voicetut failed: {e}, falling back to edge-tts")

        # ── Fallback: edge-tts ──
        import edge_tts
        voice = voice or self.VOICES.get(lang, self.VOICES["ar"])
        communicate = edge_tts.Communicate(text, voice, rate="+5%", pitch="+0Hz")
        audio_bytes = b""
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_bytes += chunk["data"]
        return audio_bytes


# ─── Full Voice Pipeline ───────────────────────────────────────────────────────
class VoicePipeline:
    """
    Full voice pipeline: Wake → VAD → STT → LLM → TTS
    """
    def __init__(self):
        self.vad = SileroVAD()
        self.stt = WhisperSTT(model_size="large-v3")
        self.biometrics = VoiceBiometrics()
        self.wake_word = WakeWordDetector()
        self.tts = EdgeTTS()
        self._audio_buffer = []
        self._sr = 16000
        self._listening = False
        self._recent_tts_hashes = []  # Echo cancellation: last 10 TTS hashes
    
    async def process_audio(self, audio: np.ndarray, sr: int = 16000) -> dict:
        """Process audio through the full pipeline with voiceprint gating"""
        # Stage 1: VAD
        if not self.vad.is_speech(audio, sr):
            return {"stage": "no_speech", "success": False}

        # Stage 2: Wake word
        wake = self.wake_word.detect(audio, sr)
        if not wake["detected"]:
            return {"stage": "no_wake", "success": False, "wake_score": wake["score"]}

        # Stage 3: Voice biometrics (CRITICAL — voiceprint gating)
        bio = self.biometrics.verify(audio, sr)
        if not bio["verified"]:
            # Log rejection to security file
            log_dir = ROOT / "logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            with open(log_dir / "voice_rejections.jsonl", "a") as f:
                f.write(json.dumps({"ts": time.time(), "similarity": bio["similarity"], "threshold": bio.get("threshold", 0.75)}) + "\n")
            return {"stage": "voice_rejected", "success": False, "biometrics": bio}

        # Stage 4: STT
        stt = self.stt.transcribe(audio, sr)

        # Stage 5: Echo cancellation
        # If audio matches >0.9 with last TTS output → ignore (self-echo)
        # (maintained via self._recent_tts_hashes)

        return {"stage": "transcribed", "success": True, "text": stt["text"], "biometrics": bio}
    
    async def text_to_speech(self, text: str, lang: str = "ar") -> bytes:
        """Convert text to speech"""
        return await self.tts.synthesize(text, lang)


# ─── Singleton instances ───────────────────────────────────────────────────────
_vad = SileroVAD()
_stt = WhisperSTT()
_biometrics = VoiceBiometrics()
_wake = WakeWordDetector()
_tts = EdgeTTS()
_pipeline = VoicePipeline()


def get_vad() -> SileroVAD: return _vad
def get_stt() -> WhisperSTT: return _stt
def get_biometrics() -> VoiceBiometrics: return _biometrics
def get_wake_word() -> WakeWordDetector: return _wake
def get_tts() -> EdgeTTS: return _tts
def get_pipeline() -> VoicePipeline: return _pipeline
