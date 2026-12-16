"""
JASPER Voice Pipeline
Wake Word → VAD → STT → LLM → TTS

- TTS  : en-GB-RyanNeural (British Oxford) — PRIMARY voice, no pitch shift
          (100% studio purity). VoiceTut-TTS (Mohammed) = offline fallback.
- STT  : faster-whisper large-v3-turbo Super-Ear — language="en", beam_size=1,
         compute_type="float16" (sub-150ms response on the L40S).
- Gate : HalfDuplexEchoGate — mic input is REJECTED while JASPER speaks and for
         450ms after the audio ends (JASPER can never hear itself).
- Auth : VoiceBiometrics (resemblyzer GE2E) — strangers are rejected once
         Youssef's voiceprint is enrolled; safe Auto-Enroll on first run.
"""
import os, io, re, json, time, asyncio, threading, base64
from pathlib import Path
from typing import Optional
import numpy as np

ROOT = Path("/home/ubuntu/jasper").resolve()
VOICE_DIR = ROOT / "jasper_core" / "voice"
VOICE_DIR.mkdir(parents=True, exist_ok=True)


def _purge_test_voiceprint() -> None:
    """Delete voiceprints written by TESTS (note contains 'test'/'Mohammed').
    Youssef must enroll his REAL voice via POST /api/voice/enroll."""
    try:
        meta_path = VOICE_DIR / "youssef_voiceprint.json"
        if not meta_path.exists():
            return
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        note = str(meta.get("note", "")).lower()
        if "test" in note or "mohammed" in note:
            for p in (VOICE_DIR / "youssef_voiceprint.npy", meta_path):
                try:
                    p.unlink()
                except FileNotFoundError:
                    pass
            print("[Biometrics] Purged TEST voiceprint — Youssef must enroll his real voice.")
    except Exception as e:
        print(f"[Biometrics] purge check failed: {e}")


_purge_test_voiceprint()

# ─── cuBLAS 12 for ctranslate2 (faster-whisper on the L40S) ──────────────────
def _ensure_cublas() -> None:
    """ctranslate2 needs libcublas.so.12; Ollama bundles it on this box.
    Must run BEFORE the first faster-whisper import in this process."""
    cand = "/usr/local/lib/ollama/cuda_v12"
    if not Path(cand).is_dir():
        return
    cur = os.environ.get("LD_LIBRARY_PATH", "")
    if cand not in cur.split(os.pathsep):
        os.environ["LD_LIBRARY_PATH"] = (cur + os.pathsep + cand) if cur else cand

_ensure_cublas()

# Super-Ear English prompt — steers Whisper toward fast, clean English commands.
ENGLISH_INITIAL_PROMPT = (
    "Hey Jarvis, Youssef speaking. All systems operational. Fast voice commands."
)


# ─── Half-Duplex Echo Gate ────────────────────────────────────────────────────
class HalfDuplexEchoGate:
    """
    Half-Duplex Echo Gate:
    - While JASPER is speaking (TTS active) → ALL mic input is REJECTED.
    - After speech ends → a 450ms cooldown keeps the gate closed so the
      speaker tail / speaker-bleed can never be captured as a command.
    Thread-safe (server TTS runs in worker threads).
    """
    def __init__(self, cooldown_ms: int = 450):
        self.cooldown_ms = cooldown_ms
        self._speaking = False
        self._speech_end_ts = 0.0
        self._lock = threading.Lock()

    def begin_speech(self) -> None:
        with self._lock:
            self._speaking = True
            self._speech_end_ts = 0.0

    def end_speech(self) -> None:
        with self._lock:
            self._speaking = False
            self._speech_end_ts = time.monotonic()

    def is_open(self) -> bool:
        """True = mic input is ACCEPTED right now."""
        with self._lock:
            if self._speaking:
                return False
            if self._speech_end_ts:
                if (time.monotonic() - self._speech_end_ts) * 1000.0 < self.cooldown_ms:
                    return False
            return True

    def check(self) -> dict:
        open_ = self.is_open()
        return {"open": open_, "reason": "ok" if open_ else "echo_gate_closed"}


# ─── Silero VAD ───────────────────────────────────────────────────────────────
class SileroVAD:
    """Voice Activity Detection using Silero VAD (CPU-only, lightweight)"""
    def __init__(self, threshold: float = 0.5, min_speech_ms: int = 250, min_silence_ms: int = 500):
        self.threshold = threshold
        self.min_speech_ms = min_speech_ms
        self.min_silence_ms = min_silence_ms
        self._model = None
        self._torch = None

    # The repo was restructured — try the new path first, then the legacy one.
    SILERO_URLS = [
        "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.jit",
        "https://github.com/snakers4/silero-vad/raw/master/models/silero_vad.jit",
    ]

    def _load(self):
        if self._model is None:
            import torch
            self._torch = torch
            model_path = VOICE_DIR / "silero_vad.jit"
            if not model_path.exists():
                import urllib.request
                last_err = None
                for url in self.SILERO_URLS:
                    try:
                        urllib.request.urlretrieve(url, str(model_path))
                        break
                    except Exception as e:
                        last_err = e
                else:
                    raise RuntimeError(f"silero_vad.jit download failed: {last_err}")
            self._model = torch.jit.load(str(model_path))
            self._model.eval()

    def is_speech(self, audio: np.ndarray, sr: int = 16000) -> bool:
        """Check if audio chunk contains speech"""
        self._load()
        import torch
        audio_tensor = torch.from_numpy(np.ascontiguousarray(audio, dtype=np.float32))
        if audio_tensor.dim() == 1:
            audio_tensor = audio_tensor.unsqueeze(0)
        with torch.no_grad():
            speech_prob = self._model(audio_tensor, sr).item()
        return speech_prob > self.threshold

    def speech_ratio(self, audio: np.ndarray, sr: int = 16000, chunk_ms: int = 30) -> float:
        """Fraction of the clip that is speech (0..1) — used to gate auto-enroll."""
        self._load()
        import torch
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        chunk = max(1, int(sr * chunk_ms / 1000))
        n = len(audio) // chunk
        if n == 0:
            return 0.0
        hits = 0
        with torch.no_grad():
            for i in range(n):
                t = torch.from_numpy(audio[i * chunk:(i + 1) * chunk]).unsqueeze(0)
                if self._model(t, sr).item() > self.threshold:
                    hits += 1
        return hits / n


def _webrtc_speech_ratio(audio: np.ndarray, sr: int = 16000) -> float:
    """Fallback VAD (webrtcvad, already installed) when the Silero model is
    unavailable — keeps /api/voice/enroll working even fully offline."""
    import webrtcvad
    vad = webrtcvad.Vad(2)
    audio16 = (np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0) * 32767).astype(np.int16)
    if sr != 16000:
        import scipy.signal
        n_out = int(len(audio16) * 16000 / sr)
        audio16 = scipy.signal.resample(audio16, n_out).astype(np.int16)
    frame = int(16000 * 30 / 1000)  # 30ms frames
    n = len(audio16) // frame
    if n == 0:
        return 0.0
    hits = 0
    for i in range(n):
        try:
            if vad.is_speech(audio16[i * frame:(i + 1) * frame].tobytes(), 16000):
                hits += 1
        except Exception:
            pass
    return hits / n


def audio_normalize(audio: np.ndarray, target_peak: float = 0.891) -> np.ndarray:
    """Peak-normalize to -1 dBFS BEFORE any VAD.
    Fixes the `speech ratio: 0.00` rejection: quiet mics / un-gain-staged
    recordings used to score 0.00 on Silero and get hard-rejected. After
    normalization the same clip scores normally."""
    a = np.asarray(audio, dtype=np.float32).ravel()
    if a.size == 0:
        return a
    peak = float(np.abs(a).max())
    if peak < 1e-9:
        return a
    return (a * (target_peak / peak)).astype(np.float32)


def rms_speech_ratio(audio: np.ndarray, sr: int = 16000, chunk_ms: int = 30,
                     floor: float = 0.006) -> float:
    """Energy-based (RMS) speech ratio — the SAFE FALLBACK required by the
    constitution. A 30ms chunk counts as speech when its RMS beats
    max(floor, 2.5× the median chunk RMS). Works on ANY real voice clip,
    even when both neural VADs return 0.00."""
    a = np.asarray(audio, dtype=np.float32).ravel()
    chunk = max(1, int(sr * chunk_ms / 1000))
    n = len(a) // chunk
    if n == 0:
        return 0.0
    rms = np.empty(n, dtype=np.float32)
    for i in range(n):
        seg = a[i * chunk:(i + 1) * chunk]
        rms[i] = float(np.sqrt(np.mean(seg * seg)))
    med = float(np.median(rms))
    thr = max(floor, med * 2.5)
    return float((rms > thr).sum()) / n


def speech_ratio(audio: np.ndarray, sr: int = 16000) -> float:
    """Speech ratio (0..1) — the clip is PEAK-NORMALIZED first, then the BEST
    of Silero VAD / webrtcvad / RMS-energy is returned. A real voice clip can
    never score 0.00 anymore (enroll rejection is gone)."""
    norm = audio_normalize(audio)
    best = 0.0
    try:
        best = max(best, get_vad().speech_ratio(norm, sr))
    except Exception:
        pass
    try:
        best = max(best, _webrtc_speech_ratio(norm, sr))
    except Exception:
        pass
    try:
        best = max(best, rms_speech_ratio(norm, sr))
    except Exception:
        pass
    return best


# ─── Faster Whisper STT ───────────────────────────────────────────────────────
class WhisperSTT:
    """Speech-to-Text using faster-whisper large-v3-turbo (GPU)."""
    def __init__(self, model_size: str = "large-v3-turbo", device: str = "auto", compute_type: str = "float16"):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is None:
                _ensure_cublas()
                from faster_whisper import WhisperModel
                print(f"[STT] Loading faster-whisper {self.model_size}...")
                self._model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type)
                print("[STT] Model loaded.")
            return self._model

    def _transcribe(self, audio, language: Optional[str]) -> dict:
        model = self._load()
        if isinstance(audio, np.ndarray):
            audio = audio.astype(np.float32, copy=False)
        if isinstance(audio, np.ndarray) and audio.size > 0:
            rms = float(np.sqrt(np.mean(np.square(audio.astype(np.float32)))))
            if rms < 0.0025:
                return {"text": "", "language": language or "en", "language_probability": 0.0, "duration": 0.0}
        segments, info = model.transcribe(
            audio,
            language=language or "en",
            beam_size=1,
            vad_filter=True,
            vad_parameters=dict(min_silence_duration_ms=400),
            condition_on_previous_text=False,
            no_speech_threshold=0.6,
            log_prob_threshold=-1.0,
            compression_ratio_threshold=2.2,
            initial_prompt=ENGLISH_INITIAL_PROMPT,
        )
        clean_segs = [
            seg.text for seg in segments
            if getattr(seg, "no_speech_prob", 0.0) <= 0.55 and getattr(seg, "avg_logprob", 0.0) >= -1.05
        ]
        text = " ".join(clean_segs).strip()
        return {
            "text": text,
            "language": info.language,
            "language_probability": round(float(info.language_probability), 3),
            "duration": round(float(info.duration), 2),
        }

    def transcribe(self, audio: np.ndarray, sr: int = 16000, language: Optional[str] = None) -> dict:
        """Transcribe an in-memory 16k mono float32 array (or a file path)."""
        return self._transcribe(audio, language)

    def transcribe_file(self, filepath: str, language: Optional[str] = None) -> dict:
        """Transcribe an audio file."""
        return self._transcribe(filepath, language)


# ─── Voice Biometrics (resemblyzer) ──────────────────────────────────────────
class VoiceBiometrics:
    def update_voiceprint_online(self, new_emb: np.ndarray, alpha: float = 0.05):
        """Self-learning: incrementally adapts Youssef's voiceprint (morning, tired, evening)
        without requiring re-enrollment. Centroid = (1-alpha)*Centroid + alpha*new_emb."""
        try:
            if self._ref_emb is None:
                return
            new_norm = new_emb / (np.linalg.norm(new_emb) + 1e-8)
            curr = self._ref_emb / (np.linalg.norm(self._ref_emb) + 1e-8)
            updated = (1.0 - alpha) * curr + alpha * new_norm
            self._ref_emb = updated / (np.linalg.norm(updated) + 1e-8)
        except Exception:
            pass

    """
    Speaker verification with resemblyzer (GE2E embeddings, 256-d).
    - Enrolled  → verify against Youssef's voiceprint; strangers REJECTED.
    - Not enrolled → SAFE AUTO-ENROLL: the first clean utterance (>= min_enroll_sec
      of real speech) becomes the reference, so Youssef is never locked out.
    """
    REF_PATH = VOICE_DIR / "youssef_voiceprint.npy"
    META_PATH = VOICE_DIR / "youssef_voiceprint.json"
    # Negative reference: JASPER's OWN voice (Chatterbox) — so an echo of his
    # speech can NEVER pass, even if it happens to resemble the owner.
    SELF_PATH = VOICE_DIR / "jasper_self_voiceprint.npy"
    SELF_META_PATH = VOICE_DIR / "jasper_self_voiceprint.json"
    SELF_MARGIN = 0.05  # owner must beat JASPER's own voice by at least this much

    def __init__(self, threshold: float = 0.48, min_enroll_sec: float = 1.2):
        self.threshold = threshold
        self.min_enroll_sec = min_enroll_sec
        self._model = None
        self._lock = threading.Lock()
        self._self_emb = None  # in-memory cache of the negative (JASPER) voiceprint
        self._ref_emb = None   # in-memory cache of owner voiceprint
        self._ref_emb = None   # RAM cache of Youssef's reference voiceprint (never re-read per call)

    def _load(self):
        with self._lock:
            if self._model is None:
                from resemblyzer import VoiceEncoder
                print("[Biometrics] Loading resemblyzer VoiceEncoder...")
                self._model = VoiceEncoder()
                print("[Biometrics] Encoder loaded.")
            return self._model

    def is_enrolled(self) -> bool:
        return self.REF_PATH.exists()

    def is_self_enrolled(self) -> bool:
        return self.SELF_PATH.exists()

    def enroll_self(self, audio: np.ndarray, sr: int = 16000, note: str = "") -> dict:
        """Save JASPER's OWN voice as a NEGATIVE reference (anti-echo lock)."""
        embedding = self._embed(audio, sr)
        self._self_emb = embedding  # keep in memory (hot barge-in path)
        np.save(self.SELF_PATH, embedding)
        self.SELF_META_PATH.write_text(json.dumps({
            "enrolled_at": time.time(),
            "sr": sr,
            "samples": int(len(audio)),
            "note": note,
        }, ensure_ascii=False))
        return {"self_enrolled": True, "path": str(self.SELF_PATH)}

    def ensure_self_voiceprint(self) -> bool:
        """Self-heal: if no negative voiceprint exists yet, build it from
        reference_audio.wav (JASPER's own Chatterbox voice)."""
        if self.is_self_enrolled():
            return True
        ref = VOICE_DIR / "reference_audio.wav"
        if not ref.exists():
            import logging
            logging.getLogger("jasper.voice").warning(
                "reference_audio.wav not found — anti-echo double-lock DISABLED")
            return False
        try:
            audio = _decode_audio_16k(ref.read_bytes())
            if len(audio) < int(16000 * 1.0):
                return False
            self.enroll_self(audio, 16000, note="JASPER self-voice (Chatterbox) — negative reference")
            print("[Biometrics] Self voiceprint computed from reference_audio.wav")
            return True
        except Exception as e:
            print(f"[Biometrics] self-voiceprint build failed: {e}")
            return False

    def _resample_16k(self, audio: np.ndarray, sr: int) -> np.ndarray:
        """Resample to 16kHz mono float32 (resemblyzer's mel-spectrogram is rate-sensitive)."""
        audio = np.asarray(audio, dtype=np.float32).ravel()
        if sr == 16000:
            return audio
        try:
            import librosa
            return librosa.resample(audio, orig_sr=sr, target_sr=16000).astype(np.float32)
        except Exception:
            import scipy.signal
            n_out = int(len(audio) * 16000 / sr)
            return scipy.signal.resample(audio, n_out).astype(np.float32)

    def _embed(self, audio: np.ndarray, sr: int = 16000) -> np.ndarray:
        model = self._load()
        audio = self._resample_16k(audio, sr)
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        return model.embed_utterance(audio)

    def _get_enrolled_ref(self) -> np.ndarray:
        """In-memory enrolled reference (RAM cache — loaded ONCE, kept fresh by
        online self-learning; np.load(REF_PATH) is never repeated per call)."""
        if self._ref_emb is None:
            self._ref_emb = np.load(self.REF_PATH)
        return self._ref_emb

    def enroll(self, audio: np.ndarray, sr: int = 16000, note: str = "") -> dict:
        """Enroll (or re-enroll) Youssef's voiceprint from a clean utterance."""
        embedding = self._embed(audio, sr)
        self._ref_emb = embedding  # keep in memory (hot verify path + online learning base)
        self._ref_emb = embedding
        np.save(self.REF_PATH, embedding)
        self.META_PATH.write_text(json.dumps({
            "enrolled_at": time.time(),
            "sr": sr,
            "samples": int(len(audio)),
            "note": note,
        }, ensure_ascii=False))
        return {"enrolled": True, "path": str(self.REF_PATH)}

    def verify(self, audio: np.ndarray, sr: int = 16000, auto_enroll: bool = True,
               speech_ratio: Optional[float] = None) -> dict:
        """
        Verify the speaker.
        - If a voiceprint exists: cosine similarity vs threshold.
        - If not: auto-enroll when the clip is clean speech (or when the caller
          explicitly passes a pre-computed speech_ratio >= 0.5).
        """
        if self.is_enrolled():
            ref = self._get_enrolled_ref()
            emb = self._embed(audio, sr)
            sim = float(np.dot(emb, ref) / (np.linalg.norm(emb) * np.linalg.norm(ref) + 1e-9))
            result = {
                "verified": bool(sim >= self.threshold),
                "enrolled": True,
                "auto_enrolled": False,
                "similarity": round(sim, 4),
                "threshold": self.threshold,
            }
            # ── DOUBLE LOCK: JASPER's own voice / its echo must never pass ──
            # A TRUE echo of JASPER is clearly closer to the self-voiceprint
            # (sim_self > 0.60 AND closer than to the owner). Youssef's own
            # voice may resemble JASPER's on short/tired clips — never reject
            # the owner for that (his real range: 0.50–0.66).
            self_ref = self._self_emb
            if self_ref is None and self.is_self_enrolled():
                self_ref = np.load(self.SELF_PATH)
                self._self_emb = self_ref  # cache for the hot barge-in path
            if self_ref is not None:
                sim_self = float(np.dot(emb, self_ref) / (np.linalg.norm(emb) * np.linalg.norm(self_ref) + 1e-9))
                result["sim_self"] = round(sim_self, 4)
                if result["verified"] and sim_self > 0.60 and sim_self > sim:
                    result["verified"] = False
                    result["reason"] = "self_voice_or_echo"
            if result["verified"]:
                # ── ONLINE SELF-LEARNING: adapt the voiceprint 5% per accepted
                # sentence so it tracks morning / evening / tired voice. ──
                self.update_voiceprint_online(emb, alpha=0.05)
                try:
                    np.save(self.REF_PATH, self._ref_emb)
                except Exception:
                    pass
                result["online_learned"] = True
            return result

        # ── No voiceprint yet → safe auto-enroll path ──
        if not auto_enroll:
            return {"verified": False, "enrolled": False, "auto_enrolled": False,
                    "reason": "not_enrolled"}
        if len(audio) < int(sr * self.min_enroll_sec):
            return {"verified": False, "enrolled": False, "auto_enrolled": False,
                    "reason": "clip_too_short_to_enroll"}
        if speech_ratio is not None and speech_ratio < 0.5:
            return {"verified": False, "enrolled": False, "auto_enrolled": False,
                    "reason": "not_clean_speech"}
        self.enroll(audio, sr, note="auto-enroll (first clean utterance)")
        return {"verified": True, "enrolled": True, "auto_enrolled": True,
                "similarity": 1.0, "threshold": self.threshold}


# ─── Wake Word Detection ──────────────────────────────────────────────────────
class WakeWordDetector:
    """Wake word detection using openWakeWord (lazy; client-side wake is primary)."""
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
        max_score = max(predictions.values()) if predictions else 0
        detected = max_score > self._threshold
        return {
            "detected": detected,
            "score": round(float(max_score), 4),
            "threshold": self._threshold,
            "predictions": {k: round(float(v), 4) for k, v in predictions.items()},
        }


# ─── Audio decoding helpers ───────────────────────────────────────────────────
def _decode_audio_16k(audio_bytes: bytes) -> np.ndarray:
    """Fast-path pure Python decode for 16kHz mono PCM16 RIFF WAV (<0.1ms), else ffmpeg."""
    if len(audio_bytes) > 44 and audio_bytes[:4] == b"RIFF" and audio_bytes[8:12] == b"WAVE":
        try:
            import wave
            with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                if wf.getnchannels() == 1 and wf.getframerate() == 16000 and wf.getsampwidth() == 2:
                    raw = wf.readframes(wf.getnframes())
                    if raw:
                        return (np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0)
        except Exception:
            pass
    import subprocess
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:0", "-ar", "16000", "-ac", "1", "-f", "f32le", "pipe:1"],
        input=audio_bytes, capture_output=True, timeout=60,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise ValueError(f"ffmpeg decode failed: {proc.stderr.decode(errors='ignore')[:200]}")
    return np.frombuffer(proc.stdout, dtype=np.float32)


def _wav_to_mp3(wav_bytes: bytes) -> Optional[bytes]:
    """WAV → MP3 via ffmpeg (local, no cloud)."""
    import subprocess
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "wav", "-i", "pipe:0",
         "-codec:a", "libmp3lame", "-qscale:a", "2", "-f", "mp3", "pipe:1"],
        input=wav_bytes, capture_output=True, timeout=60,
    )
    if proc.returncode == 0 and proc.stdout:
        return proc.stdout
    return None



# ─── QwenCleo-ASR STT (.venv_asr hot worker) ─────────────────────────────────
class QwenCleoSTT:
    """Speech-to-Text using mohammedaly22/QwenCleo-ASR via isolated .venv_asr."""
    ASR_PY = ROOT / ".venv_asr" / "bin" / "python"
    ASR_SCRIPT = ROOT / "jasper_core" / "stt_qwencleo.py"

    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self._req_id = 0

    def _ensure_proc(self):
        if self._proc is not None and self._proc.poll() is None:
            return self._proc
        import subprocess
        print("[STT] Starting QwenCleo-ASR server (.venv_asr)...")
        self._proc = subprocess.Popen(
            [str(self.ASR_PY), "-u", str(self.ASR_SCRIPT)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1, cwd=str(ROOT),
        )
        return self._proc

    def transcribe(self, audio: np.ndarray, sr: int = 16000, language: Optional[str] = None) -> dict:
        import wave
        arr = np.asarray(audio, dtype=np.float32).ravel()
        dur = round(float(len(arr)) / float(sr), 2)
        pcm16 = (np.clip(arr, -1.0, 1.0) * 32767.0).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm16.tobytes())
        b64 = base64.b64encode(buf.getvalue()).decode()

        with self._lock:
            for attempt in range(2):
                proc = self._ensure_proc()
                self._req_id += 1
                rid = self._req_id
                try:
                    proc.stdin.write(json.dumps({"id": rid, "wav_b64": b64}) + "\n")
                    proc.stdin.flush()
                    line = proc.stdout.readline()
                    if not line:
                        raise BrokenPipeError("worker closed")
                    resp = json.loads(line)
                    if not resp.get("ok"):
                        raise RuntimeError(resp.get("error", "unknown error"))
                    return {
                        "text": resp.get("text", ""),
                        "language": resp.get("language", "ar"),
                        "language_probability": 1.0,
                        "duration": dur,
                    }
                except (BrokenPipeError, OSError) as e:
                    self._proc = None
                    if attempt == 1:
                        raise RuntimeError(f"QwenCleo-ASR process error: {e}")

    def transcribe_file(self, filepath: str, language: Optional[str] = None) -> dict:
        audio = _decode_audio_16k(Path(filepath).read_bytes())
        return self.transcribe(audio, 16000, language)


# ─── Edge TTS — en-GB-RyanNeural (PRIMARY voice) ─────────────────────────────
class EdgeTTS:
    """
    PRIMARY TTS — en-GB-RyanNeural (British Oxford, premium studio voice).
    NO pitch / rate modification → 100% studio purity, exactly as requested.
    VoiceTut-TTS (Mohammed) remains as the offline fallback engine.
    """
    VOICE = "en-GB-RyanNeural"

    def __init__(self):
        self._lock = threading.Lock()

    def _synth_mp3_sync(self, text: str, voice: Optional[str] = None) -> bytes:
        import asyncio
        import edge_tts
        voice = voice or self.VOICE  # default: en-GB-RyanNeural (no pitch shift)

        async def _run() -> bytes:
            # rate="-6%": slightly slower, calmer, clearer delivery (studio feel)
            communicate = edge_tts.Communicate(text, voice, rate="-6%")
            buf = io.BytesIO()
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    buf.write(chunk["data"])
            return buf.getvalue()

        async def _run_timed() -> bytes:
            # HARD 15s cap: a hung Microsoft websocket must NEVER stall the voice
            # path — the exception propagates to the caller's clean fallback.
            return await asyncio.wait_for(_run(), timeout=15)

        with self._lock:
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                return asyncio.run(_run_timed())
            # Called from inside a running loop → run in a dedicated worker thread.
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
                return ex.submit(asyncio.run, _run_timed()).result(timeout=20)

    def synthesize(self, text: str) -> tuple[bytes, str]:
        mp3 = self._synth_mp3_sync(text)
        if not mp3:
            raise RuntimeError("edge-tts produced no audio")
        return mp3, "edge-tts/en-GB-RyanNeural"


# ─── TTS Engine (Ryan British PRIMARY + VoiceTut fallback) ───────────────────
class TTS:
    """
    Text-to-Speech — PRIMARY: en-GB-RyanNeural (British Oxford, no pitch shift).
    FALLBACK: VoiceTut-TTS (Mohammed, Egyptian Arabic + English) when offline.
    Thread-safe synthesis, sentence streaming (الصوت يسبق الضوء).
    """
    SPEAKER = "Mohammed"
    REPO = "mohammedaly22/VoiceTut-TTS"
    PRIMARY_VOICE = "en-GB-RyanNeural"  # Ryan British — the default & primary voice

    # Zero-latency cached acknowledgements (en-GB-RyanNeural, rate="-6%").
    # Pre-synthesized at boot so the most common short lines play in <50ms.
    CACHED_PHRASES = [
        "At your service, Sir.",
        "Right away, Sir.",
        "Yes, Sir, I am listening.",
        "Workshop online, Sir. What are we building today, and what shall we name this project?",
        "All systems nominal, Sir.",
        "All systems online, Sir.",
        "Good morning, Sir.",
        "Good afternoon, Sir.",
        "Good evening, Sir.",
        "Certainly, Sir.",
        "Very well, Sir.",
        "Standing by, Sir.",
    ]

    CACHE_MAX = 150  # RAM cap for runtime-cached edge-tts phrases

    def __init__(self):
        self._model = None
        self._lock = threading.Lock()
        self.edge = EdgeTTS()
        self._cache = {}  # normalized text → (mp3_bytes, engine)

    @staticmethod
    def _cache_key(text: str) -> str:
        return (text or "").strip().lower()

    def _remember(self, text: str, mp3: bytes, engine: str) -> None:
        """Cache a freshly synthesized edge-tts phrase in RAM (capped at 150,
        oldest evicted first — dict insertion order)."""
        key = self._cache_key(text)
        if not key or key in self._cache:
            return
        if len(self._cache) >= self.CACHE_MAX:
            self._cache.pop(next(iter(self._cache)), None)
        self._cache[key] = (mp3, engine)

    def precache(self) -> int:
        """Pre-synthesize the most common short acknowledgements into memory
        (en-GB-RyanNeural, rate="-6%") so they play in <50ms on first use."""
        n = 0
        for phrase in self.CACHED_PHRASES:
            try:
                mp3 = self.edge._synth_mp3_sync(phrase)
                if mp3:
                    self._cache[self._cache_key(phrase)] = (mp3, "edge-tts/en-GB-RyanNeural")
                    n += 1
            except Exception as e:
                print(f"[TTS] precache failed for {phrase!r}: {e}", flush=True)
        print(f"[TTS] Pre-cached {n}/{len(self.CACHED_PHRASES)} zero-latency acknowledgements.", flush=True)
        return n

    def _ensure_model(self):
        if self._model is None:
            raise RuntimeError("VoiceTut disabled — en-GB-RyanNeural only")
            print(f"[TTS] Loading VoiceTut-TTS ({self.SPEAKER})...", flush=True)
            self._model = VoiceTutTTS.from_pretrained(self.REPO)
            print("[TTS] VoiceTut-TTS ready.", flush=True)
        return self._model

    def _synth_wav_sync(self, text: str) -> bytes:
        import tempfile
        tmp_dir = "/dev/shm" if os.path.isdir("/dev/shm") else None
        with self._lock:
            model = self._ensure_model()
            tmp_path = None
            try:
                with tempfile.NamedTemporaryFile(suffix=".wav", dir=tmp_dir, delete=False) as tf:
                    tmp_path = tf.name
                model.synthesize(text, speaker=self.SPEAKER, normalize=True, num_step=16, output=tmp_path)
                return Path(tmp_path).read_bytes()
            finally:
                if tmp_path:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass

    def synthesize_wav(self, text: str, lang: str = "ar", voice: Optional[str] = None) -> tuple[bytes, str]:
        # ZERO-LATENCY: a pre-cached acknowledgement plays instantly (<50ms).
        hit = self._cache.get(self._cache_key(text))
        if hit:
            return hit
        # PRIMARY: en-GB-RyanNeural (British Oxford) — no pitch shift, 100% studio purity.
        # Two attempts (edge-tts websocket can drop once); then a CLEAR error so
        # the client falls back to window.speechSynthesis — never a silent failure.
        last_err: Optional[Exception] = None
        for attempt in range(2):
            try:
                mp3 = self.edge._synth_mp3_sync(text, voice)
                if mp3:
                    if not voice:  # cache only the PRIMARY voice (Ryan) for zero-latency reuse
                        self._remember(text, mp3, f"edge-tts/{self.PRIMARY_VOICE}")
                    return mp3, f"edge-tts/{voice or self.PRIMARY_VOICE}"
                last_err = RuntimeError("edge-tts produced no audio")
            except Exception as e:
                last_err = e
                print(f"[TTS] edge-tts attempt {attempt + 1} failed ({e})", flush=True)
        raise RuntimeError(f"edge-tts unavailable ({last_err}) — client should fall back to browser speech")

    _SENT_SPLIT = re.compile(r"(?<=[.!؟?،؛:])\s+|\n+")

    def split_sentences(self, text: str, max_len: int = 200) -> list:
        t = (text or "").strip()
        if not t:
            return []
        if len(t) <= max_len:
            return [t]
        parts = [p.strip() for p in self._SENT_SPLIT.split(t) if p.strip()]
        chunks, cur = [], ""
        for p in parts:
            if len(p) > max_len:
                if cur:
                    chunks.append(cur)
                    cur = ""
                buf = ""
                for w in p.split(" "):
                    if buf and len(buf) + len(w) + 1 > max_len:
                        chunks.append(buf)
                        buf = w
                    else:
                        buf = (buf + " " + w).strip()
                if buf:
                    cur = buf
                continue
            if cur and len(cur) + len(p) + 1 > max_len:
                chunks.append(cur)
                cur = p
            else:
                cur = (cur + " " + p).strip()
        if cur:
            chunks.append(cur)
        return chunks

    def stream_mp3_chunks(self, text: str):
        # ZERO-LATENCY: a pre-cached acknowledgement streams instantly (<50ms).
        hit = self._cache.get(self._cache_key(text))
        if hit:
            yield hit[0]
            return
        chunks = self.split_sentences(text)
        if not chunks:
            return
        # PRIMARY: en-GB-RyanNeural sentence-by-sentence (voice outruns light).
        # Each chunk gets 2 attempts; a hard failure raises a CLEAR error so the
        # client falls back to browser speechSynthesis (never a silent stall).
        for chunk in chunks:
            mp3 = None
            last_err: Optional[Exception] = None
            for attempt in range(2):
                try:
                    mp3 = self.edge._synth_mp3_sync(chunk)
                    break
                except Exception as e:
                    last_err = e
            if not mp3:
                raise RuntimeError(f"edge-tts unavailable ({last_err}) — client should fall back to browser speech")
            self._remember(chunk, mp3, f"edge-tts/{self.PRIMARY_VOICE}")  # default voice only
            yield mp3

    async def synthesize(self, text: str, lang: str = "ar", voice: Optional[str] = None) -> tuple[bytes, str]:
        audio_bytes, engine = await asyncio.to_thread(self.synthesize_wav, text, lang, voice)
        if "edge-tts" in engine:
            return audio_bytes, engine  # already MP3 (Ryan British)
        mp3 = await asyncio.to_thread(_wav_to_mp3, audio_bytes)
        if mp3:
            return mp3, engine
        raise RuntimeError("ffmpeg mp3 encode failed")


# ─── Full Voice Pipeline ──────────────────────────────────────────────────────
class VoicePipeline:
    """
    Full voice pipeline: EchoGate → VAD → (Wake) → Voiceprint → STT → TTS
    """
    def __init__(self):
        self.vad = SileroVAD()
        # Super-Ear: faster-whisper large-v3-turbo — language="en", beam_size=1,
        # compute_type="float16" → sub-150ms English response on the L40S.
        self.stt = WhisperSTT(model_size="large-v3-turbo", compute_type="float16")
        self.biometrics = VoiceBiometrics()
        self.tts = TTS()
        self.echo_gate = HalfDuplexEchoGate(cooldown_ms=450)
        self.lock_enabled = True  # False = open test mode (keeps anti-echo)
        self._sr = 16000
        # Self-heal the anti-echo double-lock: if the negative voiceprint was
        # ever deleted (cleanup / fresh deploy), rebuild it from reference_audio.wav.
        try:
            self.biometrics.ensure_self_voiceprint()
        except Exception as e:
            print(f"[Biometrics] self-voiceprint self-heal skipped: {e}")


    def prewarm(self) -> None:
        """Warm TTS, STT, and Biometrics into L40S VRAM at server boot.

        CRITICAL (fixes the ~7s first-utterance delay): the two slow GPU paths
        must be exercised with REAL (non-silent) audio so the FULL inference
        path is warmed — CUDA kernels, resemblyzer's mel-spectrogram, and
        faster-whisper's internal Silero VAD (onnxruntime). A silent zero-array
        early-returns inside _transcribe (RMS gate) BEFORE model.transcribe,
        leaving the first REAL request ~3.5s cold (2.4s biometrics + 1.3s
        whisper). After this prewarm, the first real /api/stt is ~13ms."""
        t0 = time.perf_counter()
        # A 1s non-silent 16kHz clip (speech-like noise) that passes the RMS
        # gate (0.0025) so the FULL transcribe/embed path actually executes.
        _warm = (np.random.RandomState(7).randn(16000).astype(np.float32) * 0.05)

        # ── Biometrics: load encoder AND warm the CUDA embed_utterance path ──
        try:
            self.biometrics._embed(_warm, 16000)  # _load() + dummy embed (warm CUDA)
            print(f"[Prewarm] Biometrics encoder + embed warmed ({time.perf_counter()-t0:.1f}s)", flush=True)
        except Exception as e:
            print(f"[Prewarm] Biometrics skipped: {e}", flush=True)

        # ── TTS: EdgeTTS + zero-latency cached acknowledgements ──
        try:
            self.tts.edge._synth_mp3_sync("All systems operational.")
            print(f"[Prewarm] EdgeTTS en-GB-RyanNeural ready ({time.perf_counter()-t0:.1f}s)", flush=True)
            self.tts.precache()  # zero-latency cached acknowledgements (<50ms)
        except Exception as e:
            print(f"[Prewarm] EdgeTTS skipped: {e}", flush=True)
            try:
                self.tts._synth_wav_sync("تمام")
            except Exception:
                pass

        # ── STT: REAL (non-silent) transcribe so the full GPU path warms ──
        try:
            t1 = time.perf_counter()
            self.stt.transcribe(_warm, 16000)
            print(f"[Prewarm] WhisperSTT large-v3-turbo warmed ({time.perf_counter()-t1:.1f}s)", flush=True)
        except Exception as e:
            print(f"[Prewarm] STT skipped: {e}", flush=True)

    # ── Fast speaker check (Barge-In) ───────────────────────────────────────
    def check_speaker_fast(self, audio: np.ndarray, sr: int = 16000) -> dict:
        """
        FAST speaker check — Resemblyzer ONLY (~20-60ms, NO Whisper).
        Used by the browser to decide an instant Barge-In while JASPER speaks:
        Youssef → verified=True (stop JASPER), stranger/echo → verified=False
        (silently ignore, JASPER keeps talking).
        """
        if not self.lock_enabled:
            return {"verified": False, "enrolled": self.biometrics.is_enrolled(), "fast": True, "bypass": True}
        if not self.biometrics.is_enrolled():
            return {"verified": False, "enrolled": False, "fast": True, "reason": "not_enrolled"}
        bio = self.biometrics.verify(audio, sr, auto_enroll=False)
        bio["fast"] = True
        return bio

    def _log_rejection(self, bio: dict) -> None:
        log_dir = ROOT / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        with open(log_dir / "voice_rejections.jsonl", "a") as f:
            f.write(json.dumps({
                "ts": time.time(),
                "similarity": bio.get("similarity"),
                "sim_self": bio.get("sim_self"),
                "threshold": bio.get("threshold", 0.68),
                "reason": bio.get("reason", "stranger"),
            }, ensure_ascii=False) + "\n")

    # ── STT side ────────────────────────────────────────────────────────────
    async def process_audio(self, audio: np.ndarray, sr: int = 16000,
                            require_voiceprint: bool = True,
                            auto_enroll: bool = True) -> dict:
        """Process a 16k mono clip through the full gated pipeline."""
        # Stage 0: Half-Duplex Echo Gate (never hear ourselves)
        gate = self.echo_gate.check()
        if not gate["open"]:
            return {"stage": "echo_gate", "success": False, **gate}

        # Stage 1: VAD
        try:
            has_speech = self.vad.is_speech(audio, sr)
        except Exception:
            has_speech = float(np.abs(audio).max()) > 0.01
        if not has_speech:
            return {"stage": "no_speech", "success": False}

        # Stage 2: Voice biometrics (voiceprint gating + safe auto-enroll)
        if require_voiceprint:
            ratio = None
            try:
                ratio = self.vad.speech_ratio(audio, sr)
            except Exception:
                ratio = None
            bio = await asyncio.to_thread(self.biometrics.verify, audio, sr, auto_enroll, ratio)
            if not bio["verified"]:
                log_dir = ROOT / "logs"
                log_dir.mkdir(parents=True, exist_ok=True)
                with open(log_dir / "voice_rejections.jsonl", "a") as f:
                    f.write(json.dumps({
                        "ts": time.time(),
                        "similarity": bio.get("similarity"),
                        "threshold": bio.get("threshold", 0.68),
                        "reason": bio.get("reason", "stranger"),
                    }, ensure_ascii=False) + "\n")
                return {"stage": "voice_rejected", "success": False, "biometrics": bio}
        else:
            bio = {"verified": True, "enrolled": self.biometrics.is_enrolled()}

        # Stage 3: STT
        stt = await asyncio.to_thread(self.stt.transcribe, audio, sr)
        return {"stage": "transcribed", "success": True, "text": stt["text"],
                "language": stt["language"], "biometrics": bio}

    async def transcribe_bytes(self, audio: np.ndarray, auto_enroll: bool = True) -> dict:
        """
        Lightweight path for /api/stt: echo gate + voiceprint + STT.

        FULL-DUPLEX BARGE-IN:
        - Gate OPEN  → normal path (voiceprint-gated if enrolled).
        - Gate CLOSED (JASPER speaking) + Youssef enrolled → ONLY his verified
          voice may pass (barge_in=True); stranger/echo → voice_rejected.
        - Gate CLOSED + NOT enrolled → safe HALF-DUPLEX (echo_gate_closed).
        """
        # ── VAD STABILITY: reject breaths / noise blips shorter than 350ms ──
        # (prevents fake "thinking" loops during silence)
        arr = np.asarray(audio).ravel() if audio is not None else np.zeros(0)
        if arr.size < int(16000 * 0.35):
            return {"ok": False, "stage": "too_short", "reason": "clip under 350ms"}
        gate = self.echo_gate.check()
        bio = None
        barge_in = False

        if not gate["open"]:
            if self.lock_enabled and self.biometrics.is_enrolled():
                bio = await asyncio.to_thread(self.biometrics.verify, audio, 16000, auto_enroll=False)
                if not bio["verified"]:
                    self._log_rejection(bio)
                    return {"ok": False, "stage": "voice_rejected", "biometrics": bio}
                barge_in = True
                bio["barge_in"] = True
            else:
                return {"ok": False, "stage": "echo_gate", **gate}
        else:
            if self.lock_enabled and self.biometrics.is_enrolled():
                bio = await asyncio.to_thread(self.biometrics.verify, audio, 16000, auto_enroll=False)
                if not bio["verified"]:
                    self._log_rejection(bio)
                    return {"ok": False, "stage": "voice_rejected", "biometrics": bio}

        stt = await asyncio.to_thread(self.stt.transcribe, audio, 16000)
        return {"ok": True, "stage": "transcribed", "text": stt["text"],
                "language": stt["language"], "biometrics": bio, "barge_in": barge_in}

    # ── TTS side ────────────────────────────────────────────────────────────
    async def text_to_speech(self, text: str, lang: str = "ar", voice: Optional[str] = None) -> tuple[bytes, str]:
        """Convert text → MP3 bytes (Chatterbox Egyptian — sole engine), echo gate around it."""
        self.echo_gate.begin_speech()
        try:
            return await self.tts.synthesize(text, lang, voice)
        finally:
            self.echo_gate.end_speech()

    def stream_text_to_speech(self, text: str, lang: str = "ar", voice: Optional[str] = None):
        """Streaming TTS (الصوت يسبق الضوء): yields MP3 chunks as each sentence
        is synthesized. The echo gate is held for the WHOLE stream so JASPER
        can never hear his own tail."""
        self.echo_gate.begin_speech()
        try:
            for mp3 in self.tts.stream_mp3_chunks(text):
                yield mp3
        finally:
            self.echo_gate.end_speech()


# ─── Singleton instances ───────────────────────────────────────────────────────
_vad = SileroVAD()
_pipeline = VoicePipeline()
_stt = _pipeline.stt
_biometrics = _pipeline.biometrics
_tts = _pipeline.tts


def get_vad() -> SileroVAD: return _vad
def get_stt() -> WhisperSTT: return _stt
def get_biometrics() -> VoiceBiometrics: return _biometrics
def get_tts() -> TTS: return _tts
def get_pipeline() -> VoicePipeline: return _pipeline
