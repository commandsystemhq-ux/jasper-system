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


# ─── Edge TTS ──────────────────────────────────────────────────────────────────
class EdgeTTS:
    """Text-to-Speech using edge-tts (natural Egyptian Arabic)"""
    VOICES = {
        "ar": "ar-EG-SanaNeural",      # سارة — مصري طبيعي
        "en": "en-GB-SoniaNeural",     # Sonia — British
    }
    
    async def synthesize(self, text: str, lang: str = "ar", voice: Optional[str] = None) -> bytes:
        """Generate speech audio as MP3 bytes"""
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
    
    async def process_audio(self, audio: np.ndarray, sr: int = 16000) -> dict:
        """Process audio through the full pipeline"""
        result = {"stage": "init", "success": False}
        
        # Stage 1: Wake word detection
        wake = self.wake_word.detect(audio, sr)
        if not wake["detected"]:
            return {"stage": "no_wake", "success": False, "wake_score": wake["score"]}
        
        result["stage"] = "wake_detected"
        
        # Stage 2: Voice biometrics verification
        bio = self.biometrics.verify(audio, sr)
        if not bio["verified"]:
            return {"stage": "voice_rejected", "success": False, "biometrics": bio}
        
        result["stage"] = "voice_verified"
        result["biometrics"] = bio
        
        # Stage 3: VAD - check if speech
        is_speech = self.vad.is_speech(audio, sr)
        if not is_speech:
            return {"stage": "no_speech", "success": False}
        
        result["stage"] = "speech_detected"
        
        # Stage 4: STT
        stt_result = self.stt.transcribe(audio, sr)
        result["stage"] = "transcribed"
        result["text"] = stt_result["text"]
        result["language"] = stt_result["language"]
        
        # Stage 5: TTS (response will be generated by LLM)
        result["stage"] = "ready_for_llm"
        result["success"] = True
        
        return result
    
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
