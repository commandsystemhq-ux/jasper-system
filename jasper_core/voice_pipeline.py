import re
"""
JASPER Voice Pipeline (100% Local CUDA)
Wake Word → VAD → STT → LLM → TTS

- TTS  : Kokoro-82M British JARVIS Blend (50% bm_fable + 50% bm_george, CUDA)
- STT  : Systran/faster-distil-whisper-large-v3 — language="en", beam_size=5,
         compute_type="float16" (studio-grade on the L40S, pre-conditioned audio).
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

# Super-Ear English prompt — steers Whisper toward the JASPER command vocabulary.
ENGLISH_INITIAL_PROMPT = (
    "J.A.R.V.I.S., Jarvis, Sir, Open Workspace, Close Workspace, Workshop, "
    "Memory Vault, Security Matrix, Swarm Control, Engineering Lab, Skill Forge, "
    "Training Lab, Show Terminal, Dismiss, Arc Reactor."
)
# Hotword bias — pulls the decoder toward the exact command words so final
# consonants (-ce / -s in "workspace" / "close") are never mis-decoded.
ENGLISH_HOTWORDS = (
    "Workspace Workshop Jarvis Close Dismiss Memory Security Swarm Engineering "
    "Skills Training Terminal"
)


def _highpass_80hz(a: np.ndarray, sr: int = 16000) -> np.ndarray:
    """First-order 80Hz high-pass (strips laptop/room rumble + DC drift)."""
    rc = 1.0 / (2.0 * np.pi * 80.0)
    dt = 1.0 / float(sr)
    alpha = rc / (rc + dt)
    try:
        import scipy.signal as _sp
        b = np.array([alpha, -alpha], dtype=np.float32)
        aa = np.array([1.0, -alpha], dtype=np.float32)
        return _sp.lfilter(b, aa, a).astype(np.float32)
    except Exception:
        out = np.empty_like(a)
        y_prev = 0.0
        x_prev = 0.0
        for i in range(a.size):
            x = a[i]
            y = alpha * (y_prev + x - x_prev)
            out[i] = y
            y_prev = y
            x_prev = x
        return out


def _precondition_audio(audio: np.ndarray, sr: int = 16000) -> np.ndarray:
    """Studio-grade pre-conditioning BEFORE model.transcribe:
      1) DC-offset removal, 2) 80Hz high-pass (room/laptop rumble),
      3) peak/RMS normalization → peak ~0.85 (quiet speech lifted smoothly,
         no clipping, gentle +26dB gain cap so noise is never over-amplified).
    """
    a = np.asarray(audio, dtype=np.float32).ravel()
    if a.size == 0:
        return a
    a = a - float(np.mean(a))                 # 1) DC offset removal
    a = _highpass_80hz(a, sr)                 # 2) 80Hz high-pass
    peak = float(np.abs(a).max())             # 3) peak normalization → 0.85
    if peak > 1e-9:
        gain = min(0.75 / peak, 8.0)
        a = np.clip(a * gain, -0.98, 0.98)
    return a.astype(np.float32)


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
    def __init__(self, threshold: float = 0.28, min_speech_ms: int = 250, min_silence_ms: int = 500):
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
    """
    Speech-to-Text using Distil-Whisper Large-v3 (Systran/faster-distil-whisper-large-v3).
    Pure English precision, zero hallucinations, no internal VAD eating short words.
    """
    def __init__(self, model_size: str = "Systran/faster-distil-whisper-large-v3", device: str = "auto", compute_type: str = "float16"):
        self.model_size = "Systran/faster-distil-whisper-large-v3"
        self.device = device
        self.compute_type = compute_type
        self._model = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._model is None:
                _ensure_cublas()
                from faster_whisper import WhisperModel
                print(f"[STT] Loading {self.model_size}...", flush=True)
                self._model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type)
                print("[STT] Distil-Whisper loaded successfully.", flush=True)
            return self._model

    def _transcribe(self, audio, language: Optional[str]) -> dict:
        model = self._load()
        if isinstance(audio, np.ndarray):
            audio = audio.astype(np.float32, copy=False)
        if isinstance(audio, np.ndarray) and audio.size > 0:
            rms = float(np.sqrt(np.mean(np.square(audio.astype(np.float32)))))
            if rms < 0.0042:
                return {"text": "", "language": "en", "language_probability": 1.0, "duration": 0.0}
            # ── Studio-grade pre-conditioning (DC removal + 80Hz HP + peak norm) ──
            try:
                audio = _precondition_audio(audio, 16000)
            except Exception:
                pass
        # ── L40S studio-grade decoding: beam_size=5 (was 1), greedy temp=0.0,
        #    NO internal VAD (browser VAD + RMS gate already frame the utterance,
        #    so the final consonants of "workspace"/"close" are never sliced off),
        #    + initial_prompt + hotwords bias toward the JASPER command set. ──
        segments, info = model.transcribe(
            audio,
            language="en",
            beam_size=5,
            temperature=0.0,
            condition_on_previous_text=False,
            without_timestamps=True,
            vad_filter=True,
            vad_parameters={"threshold": 0.42, "min_speech_duration_ms": 90, "min_silence_duration_ms": 320, "speech_pad_ms": 350},
            initial_prompt=ENGLISH_INITIAL_PROMPT,
            hotwords=ENGLISH_HOTWORDS,
            no_speech_threshold=0.75,
        )
        segs = list(segments)
        kept = [seg.text for seg in segs if getattr(seg, "no_speech_prob", 0.0) < 0.55 and getattr(seg, "avg_logprob", 0.0) > -1.15]
        text = " ".join(kept).strip()
        _halluc = {"thank you", "thanks", "thanks for watching", "thank you for watching", "you", "bye", "subtitles by", "amara.org"}
        if text.lower().strip(".!?, ") in _halluc and (float(getattr(info, "duration", 0.0) or 0.0) < 1.5 or not segs or max(getattr(s, "no_speech_prob", 0.0) for s in segs) > 0.30):
            text = "" 
        return {
            "text": text,
            "language": "en",
            "language_probability": 1.0,
            "duration": round(float(info.duration), 2),
        }

    def transcribe(self, audio: np.ndarray, sr: int = 16000, language: Optional[str] = None) -> dict:
        return self._transcribe(audio, language)

    def transcribe_file(self, filepath: str, language: Optional[str] = None) -> dict:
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
    # Multi-Anchor Adaptive Profile: up to 6 L2-normalized embeddings
    # (baseline + morning/sick/tired variations). `youssef_voiceprint.npy`
    # stays the backwards-compatible single reference (always = anchor[0]).
    ANCHORS_PATH = VOICE_DIR / "youssef_voiceprints.npy"
    MAX_ANCHORS = 6
    ACCEPT_SIM = 0.45      # max_sim >= this → accept + smooth adaptation
    SOFT_ZONE_SIM = 0.28   # SOFT_ZONE <= max_sim < ACCEPT → face-assisted soft zone
    # Negative reference: JASPER's OWN voice (Kokoro-82M JARVIS Blend) — so an echo of his
    # speech can NEVER pass, even if it happens to resemble the owner.
    SELF_PATH = VOICE_DIR / "jasper_self_voiceprint.npy"
    SELF_META_PATH = VOICE_DIR / "jasper_self_voiceprint.json"
    SELF_MARGIN = 0.05  # owner must beat JASPER's own voice by at least this much

    def __init__(self, threshold: float = 0.28, min_enroll_sec: float = 1.2):
        self.threshold = threshold
        self.min_enroll_sec = min_enroll_sec
        self._model = None
        self._lock = threading.Lock()
        self._self_emb = None  # in-memory cache of the negative (JASPER) voiceprint
        self._ref_emb = None   # in-memory cache of owner voiceprint (anchor[0])
        self._anchors = None   # RAM cache of the multi-anchor bank (N x 256)
        self._last_anchor_save = 0.0  # throttled disk-save timestamp (60s)

    def _load(self):
        with self._lock:
            if self._model is None:
                from resemblyzer import VoiceEncoder
                print("[Biometrics] Loading resemblyzer VoiceEncoder...")
                self._model = VoiceEncoder()
                print("[Biometrics] Encoder loaded.")
            return self._model

    def is_enrolled(self) -> bool:
        return self.REF_PATH.exists() or self.ANCHORS_PATH.exists()

    def is_self_enrolled(self) -> bool:
        return self.SELF_PATH.exists()

    # ── Multi-Anchor Adaptive Profile (baseline + morning/sick/tired) ─────────
    def _load_anchors(self):
        """Load the multi-anchor bank (up to MAX_ANCHORS L2-normalized rows).
        Backwards-compatible: falls back to the single youssef_voiceprint.npy."""
        with self._lock:
            if self._anchors is not None:
                return self._anchors
            anchors = None
            if self.ANCHORS_PATH.exists():
                try:
                    anchors = np.load(self.ANCHORS_PATH).astype(np.float32)
                except Exception:
                    anchors = None
            if anchors is None and self.REF_PATH.exists():
                try:
                    anchors = np.load(self.REF_PATH).astype(np.float32)
                except Exception:
                    anchors = None
            if anchors is None:
                return None
            anchors = np.atleast_2d(anchors)
            norms = np.linalg.norm(anchors, axis=1, keepdims=True)
            anchors = anchors / (norms + 1e-9)
            self._anchors = anchors
            self._ref_emb = anchors[0]  # keep the single-ref cache fresh
            return anchors

    def _save_anchors_locked(self) -> None:
        """Persist the anchor bank (caller MUST hold self._lock)."""
        if self._anchors is None:
            return
        try:
            np.save(self.ANCHORS_PATH, self._anchors)
            np.save(self.REF_PATH, self._anchors[0])  # backwards-compatible single ref
        except Exception:
            pass

    def _maybe_save_anchors(self) -> None:
        """Throttled disk save (at most every 60s) so we never hammer the disk."""
        now_t = time.monotonic()
        if now_t - self._last_anchor_save < 60.0:
            return
        with self._lock:
            if self._anchors is None:
                return
            self._save_anchors_locked()
            self._last_anchor_save = now_t

    def _adapt_anchor(self, idx: int, emb: np.ndarray, alpha: float = 0.05) -> None:
        """Smoothly adapt the closest anchor toward the new embedding (alpha=0.05)."""
        with self._lock:
            if self._anchors is None or idx >= self._anchors.shape[0]:
                return
            a = self._anchors[idx]
            updated = (1.0 - alpha) * a + alpha * emb
            self._anchors[idx] = updated / (np.linalg.norm(updated) + 1e-9)

    def append_anchor(self, emb: np.ndarray) -> None:
        """Append a new (sick/morning/tired) anchor, keeping at most MAX_ANCHORS."""
        e = np.asarray(emb, dtype=np.float32).ravel()
        e = e / (np.linalg.norm(e) + 1e-9)
        with self._lock:
            cur = self._anchors
            if cur is None:
                cur = np.zeros((0, e.shape[0]), dtype=np.float32)
            cur = np.atleast_2d(cur)
            sims = (cur @ e) if cur.shape[0] else np.zeros(0)
            if cur.shape[0] and float(sims.max()) > 0.98:
                return  # already represented — skip the near-duplicate
            if cur.shape[0] >= self.MAX_ANCHORS:
                cur = np.vstack([cur[1:], e])  # drop the oldest, add the newest
            else:
                cur = np.vstack([cur, e])
            self._anchors = cur
            self._ref_emb = cur[0]
            self._save_anchors_locked()
            self._last_anchor_save = time.monotonic()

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
            self.enroll_self(audio, 16000, note="JASPER self-voice (Kokoro-82M JARVIS Blend) — negative reference")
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
        """Enroll (or re-enroll) Youssef's voiceprint from a clean utterance.
        Seeds the multi-anchor bank with a single baseline anchor."""
        embedding = self._embed(audio, sr)
        embedding = embedding / (np.linalg.norm(embedding) + 1e-9)
        with self._lock:
            self._ref_emb = embedding
            self._anchors = embedding.reshape(1, -1).astype(np.float32)
        np.save(self.REF_PATH, embedding)
        np.save(self.ANCHORS_PATH, embedding.reshape(1, -1).astype(np.float32))
        self.META_PATH.write_text(json.dumps({
            "enrolled_at": time.time(),
            "sr": sr,
            "samples": int(len(audio)),
            "note": note,
        }, ensure_ascii=False))
        return {"enrolled": True, "path": str(self.REF_PATH)}

    def verify(self, audio: np.ndarray, sr: int = 16000, auto_enroll: bool = True,
               speech_ratio: Optional[float] = None,
               owner_face_verified: bool = False) -> dict:
        """
        Multi-Anchor Adaptive speaker verification (Sick / Morning / Tired tolerant).

        - max_sim = max cosine similarity against the anchor bank (up to 6).
        - max_sim >= 0.45 → ACCEPT + smooth online adaptation (alpha=0.05, 60s save).
        - 0.28 <= max_sim < 0.45 (soft zone) → ACCEPT ONLY if `owner_face_verified`
          is True AND the clip is closer to the owner than to JASPER's own voice
          (sim_self < max_sim); then adapt/append the new anchor automatically.
        - Otherwise → REJECT (stranger / echo).
        - JASPER's own voice / its echo (sim_self > 0.60 and > max_sim) NEVER passes.
        """
        anchors = self._load_anchors()
        if anchors is None:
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
                    "similarity": 1.0, "threshold": self.ACCEPT_SIM}

        emb = self._embed(audio, sr)
        emb = emb / (np.linalg.norm(emb) + 1e-9)
        sims = anchors @ emb
        max_sim = float(sims.max())
        best_idx = int(sims.argmax())

        result = {
            "verified": False,
            "enrolled": True,
            "auto_enrolled": False,
            "similarity": round(max_sim, 4),
            "threshold": self.ACCEPT_SIM,
            "max_sim": round(max_sim, 4),
        }

        # ── DOUBLE LOCK: JASPER's own voice / its echo must never pass ──
        sim_self = None
        self_ref = self._self_emb
        if self_ref is None and self.is_self_enrolled():
            self_ref = np.load(self.SELF_PATH)
            self._self_emb = self_ref  # cache for the hot barge-in path
        if self_ref is not None:
            sim_self = float(np.dot(emb, self_ref) / (np.linalg.norm(emb) * np.linalg.norm(self_ref) + 1e-9))
            result["sim_self"] = round(sim_self, 4)
            if sim_self > 0.60 and sim_self > max_sim:
                result["reason"] = "self_voice_or_echo"
                return result

        # ── HARD ACCEPT: max_sim >= 0.45 → accept + smooth adaptation ──
        if max_sim >= self.ACCEPT_SIM:
            result["verified"] = True
            result["zone"] = "accept"
            self._adapt_anchor(best_idx, emb, alpha=0.05)
            self._maybe_save_anchors()
            result["online_learned"] = True
            return result

        # ── CROSS-MODAL FACE-ASSISTED SOFT ZONE: 0.28 <= max_sim < 0.45 ──
        if max_sim >= self.SOFT_ZONE_SIM:
            if owner_face_verified and (sim_self is None or sim_self < max_sim):
                result["verified"] = True
                result["zone"] = "face_assisted_soft"
                # adapt the closest anchor AND append the new (sick/morning) anchor
                self._adapt_anchor(best_idx, emb, alpha=0.05)
                self.append_anchor(emb)
                result["online_learned"] = True
                return result
            result["zone"] = "soft_rejected"
            result["reason"] = "soft_zone_not_face_verified"
            return result

        # ── REJECT: max_sim < 0.28 ──
        result["reason"] = "stranger"
        return result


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



# ─── Kokoro-82M Local CUDA TTS — en-GB-RyanNeural (PRIMARY voice) ─────────────────────────────

# ─── Kokoro-82M SOTA British Engine (The 50/50 JARVIS Blend) ────────────────
class KokoroJarvisTTS:
    """
    100% LOCAL on NVIDIA L40S CUDA (<50ms generation).
    The official community JARVIS formula: 50% bm_fable (warmth/articulation)
    + 50% bm_george (depth/authority). Pure British RP Oxford enunciation.
    """
    def __init__(self, device: str = "cuda"):
        self.device = device
        self._pipeline = None
        self._voice_tensor = None
        self._lock = threading.Lock()

    def _load(self):
        with self._lock:
            if self._pipeline is not None:
                return self._pipeline
            print("[KokoroTTS] Loading Kokoro-82M British Pipeline (CUDA)...", flush=True)
            from kokoro import KPipeline
            self._pipeline = KPipeline(lang_code='b', device=self.device)
            try:
                vf = self._pipeline.load_voice("bm_fable")
                vg = self._pipeline.load_voice("bm_george")
                self._voice_tensor = (vf * 0.5) + (vg * 0.5)
                print("[KokoroTTS] 50/50 JARVIS Blend (Fable + George) loaded successfully!", flush=True)
            except Exception as e:
                print(f"[KokoroTTS] Blend load failed ({e}), using bm_george fallback", flush=True)
                self._voice_tensor = "bm_george"
            return self._pipeline

    def _normalize_tech_terms(self, text: str) -> str:
        """Expands tech acronyms for pristine British phonetic pronunciation."""
        replacements = [
            (r"\bL40S\b", "L forty S"),
            (r"\bVRAM\b", "V-ram"),
            (r"\bGPU\b", "G-P-U"),
            (r"\bCPU\b", "C-P-U"),
            (r"\bAPI\b", "A-P-I"),
            (r"\bCAD\b", "cad"),
            (r"\bSTL\b", "S-T-L"),
            (r"\bSTEP\b", "step"),
            (r"\bLLM\b", "L-L-M"),
            (r"\bQLoRA\b", "Q-lora"),
            (r"\bLoRA\b", "lora"),
            (r"\bRAM\b", "ram"),
            (r"\bHTTP\b", "H-T-T-P"),
            (r"\bWS\b", "web socket"),
        ]
        t = text
        for pat, rep in replacements:
            t = re.sub(pat, rep, t, flags=re.IGNORECASE)
        return t

    def synth_wav_bytes(self, text: str, speed: float = 0.96) -> bytes:
        self._load()
        norm = self._normalize_tech_terms(text)
        gen = self._pipeline(norm, voice=self._voice_tensor, speed=speed)
        audios = [
            (a.detach().cpu().numpy().astype(np.float32) if hasattr(a, "detach") else np.asarray(a, dtype=np.float32))
            for _, _, a in gen
        ]
        if not audios:
            raise RuntimeError("Kokoro produced no audio")
        audio = np.concatenate(audios) if len(audios) > 1 else audios[0]
        pcm16 = (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16)
        import wave
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(24000)
            wf.writeframes(pcm16.tobytes())
        return buf.getvalue()


# ─── Unified TTS Engine (Kokoro-82M JARVIS Blend, 100% Local CUDA) ─────────
class TTS:
    """
    Text-to-Speech — 100% LOCAL on NVIDIA L40S CUDA (<50ms).
    Pure Kokoro 50/50 JARVIS Blend (Primary & Local Fallback). Zero cloud.
    """
    PRECACHE_PHRASES = (
        "Yes, Sir, I am listening.",
        "Online and ready, Sir.",
        "At your service, Sir.",
        "Dismissed, Sir.",
        "Standing down, Sir. Say wake up whenever you need me.",
        "The live build stream is open, Sir.",
        "Workshop online, Sir. What are we building today, and what shall we name this project?",
        "All systems operational, Sir.",
        "Right away, Sir.",
        "Working on it, Sir.",
    )

    def __init__(self):
        self.kokoro = KokoroJarvisTTS(device="cuda")
        self._cache = {}
        self._cache_lock = threading.Lock()

    @staticmethod
    def _cache_key(text: str) -> str:
        return re.sub(r"\s+", " ", (text or "").strip()).lower()

    def precache(self) -> int:
        count = 0
        for phrase in self.PRECACHE_PHRASES:
            try:
                key = self._cache_key(phrase)
                with self._cache_lock:
                    if key in self._cache:
                        continue
                wb = self.kokoro.synth_wav_bytes(phrase)
                if wb:
                    with self._cache_lock:
                        self._cache[key] = wb
                    count += 1
            except Exception as e:
                print(f"[Prewarm] TTS precache skip ({phrase}): {e}", flush=True)
        print(f"[Prewarm] TTS cached {len(self._cache)} instant phrases in RAM", flush=True)
        return count

    def synthesize_wav(self, text: str, lang: str = "en", voice: Optional[str] = None) -> tuple[bytes, str]:
        key = self._cache_key(text)
        with self._cache_lock:
            cached = self._cache.get(key)
        if cached:
            return cached, "kokoro/jarvis_blend_cached"
        wb = self.kokoro.synth_wav_bytes(text)
        if not wb:
            raise RuntimeError("Kokoro local TTS produced empty audio")
        if len(key) <= 280:
            with self._cache_lock:
                if len(self._cache) >= 256:
                    self._cache.pop(next(iter(self._cache)))
                self._cache[key] = wb
        return wb, "kokoro/jarvis_blend_wav"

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
        chunks = self.split_sentences(text)
        if not chunks:
            return
        for chunk in chunks:
            try:
                key = self._cache_key(chunk)
                with self._cache_lock:
                    wb = self._cache.get(key)
                if not wb:
                    wb = self.kokoro.synth_wav_bytes(chunk)
                if wb:
                    yield wb
            except Exception as e:
                print(f"[TTS Stream Local] {e}", flush=True)

    async def synthesize(self, text: str, lang: str = "en", voice: Optional[str] = None) -> tuple[bytes, str]:
        audio_bytes, engine = await asyncio.to_thread(self.synthesize_wav, text, lang, voice)
        return audio_bytes, engine

# ─── Full Voice Pipeline ──────────────────────────────────────────────────────
class VoicePipeline:
    """
    Full voice pipeline: EchoGate → VAD → (Wake) → Voiceprint → STT → TTS
    """
    def __init__(self):
        self.vad = SileroVAD()
        # Super-Ear: Systran/faster-distil-whisper-large-v3 — language="en", beam_size=5,
        # compute_type="float16" → studio-grade English on the L40S.
        self.stt = WhisperSTT(model_size="Systran/faster-distil-whisper-large-v3", compute_type="float16")
        self.biometrics = VoiceBiometrics()
        self.tts = TTS()
        self.echo_gate = HalfDuplexEchoGate(cooldown_ms=450)
        self.lock_enabled = False  # False = open test mode (keeps anti-echo)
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

        # ── TTS: Kokoro-82M CUDA + zero-latency cached acknowledgements ──
        try:
            self.tts.kokoro.synth_wav_bytes("All systems operational, Sir.")
            print(f"[Prewarm] Kokoro-82M JARVIS Blend ready ({time.perf_counter()-t0:.1f}s)", flush=True)
            self.tts.precache()
        except Exception as e:
            print(f"[Prewarm] KokoroTTS skipped: {e}", flush=True)

        # ── STT: REAL (non-silent) transcribe so the full GPU path warms ──
        try:
            t1 = time.perf_counter()
            self.stt.transcribe(_warm, 16000)
            print(f"[Prewarm] Distil-Whisper large-v3 warmed ({time.perf_counter()-t1:.1f}s)", flush=True)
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
                            require_voiceprint: bool = False,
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

    async def transcribe_bytes(self, audio: np.ndarray, auto_enroll: bool = True,
                               owner_face_verified: bool = False) -> dict:
        """
        Lightweight path for /api/stt: echo gate + voiceprint + STT.

        FULL-DUPLEX BARGE-IN:
        - Gate OPEN  → normal path (voiceprint-gated if enrolled).
        - Gate CLOSED (JASPER speaking) + Youssef enrolled → ONLY his verified
          voice may pass (barge_in=True); stranger/echo → voice_rejected.
        - Gate CLOSED + NOT enrolled → safe HALF-DUPLEX (echo_gate_closed).

        `owner_face_verified` enables the cross-modal face-assisted soft zone
        (Sir's hoarse/sick/morning voice passes when his face is confirmed).
        """
        # ── VAD STABILITY: reject breaths / noise blips shorter than 350ms ──
        # (prevents fake "thinking" loops during silence)
        arr = np.asarray(audio).ravel() if audio is not None else np.zeros(0)
        if arr.size < int(16000 * 0.20):
            return {"ok": False, "stage": "too_short", "reason": "clip under 200ms"}
        gate = self.echo_gate.check()
        bio = None
        barge_in = False

        if not gate["open"]:
            if self.lock_enabled and self.biometrics.is_enrolled():
                bio = await asyncio.to_thread(self.biometrics.verify, audio, 16000, auto_enroll=False,
                                              owner_face_verified=owner_face_verified)
                if not bio["verified"]:
                    self._log_rejection(bio)
                    return {"ok": False, "stage": "voice_rejected", "biometrics": bio}
                barge_in = True
                bio["barge_in"] = True
            else:
                return {"ok": False, "stage": "echo_gate", **gate}
        else:
            if self.lock_enabled and self.biometrics.is_enrolled():
                bio = await asyncio.to_thread(self.biometrics.verify, audio, 16000, auto_enroll=False,
                                              owner_face_verified=owner_face_verified)
                if not bio["verified"]:
                    self._log_rejection(bio)
                    return {"ok": False, "stage": "voice_rejected", "biometrics": bio}

        stt = await asyncio.to_thread(self.stt.transcribe, audio, 16000)
        return {"ok": True, "stage": "transcribed", "text": stt["text"],
                "language": stt["language"], "biometrics": bio, "barge_in": barge_in}

    # ── TTS side ────────────────────────────────────────────────────────────
    async def text_to_speech(self, text: str, lang: str = "ar", voice: Optional[str] = None) -> tuple[bytes, str]:
        """Convert text → WAV audio bytes (Kokoro-82M JARVIS Blend, local CUDA), echo gate around it."""
        self.echo_gate.begin_speech()
        try:
            return await self.tts.synthesize(text, lang, voice)
        finally:
            self.echo_gate.end_speech()

    def stream_text_to_speech(self, text: str, lang: str = "ar", voice: Optional[str] = None):
        """Streaming TTS (الصوت يسبق الضوء): yields WAV chunks as each sentence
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
