"""
JASPER Face Auth — بصمة الوجه المحلية (no cloud, no HF_TOKEN)
=============================================================
- Engine : insightface (ArcFace R50 / buffalo_l) فوق onnxruntime (CPU) —
           خفيف، محلي 100%، وما يلمسش torch خالص.
- Enroll : متوسط N فريمات (وجه يوسف) → L2-normalized → youssef_faceprint.npy
- Verify : cosine similarity >= threshold (0.5)
- Privacy: بيتم حفظ البصمة الرياضية (512-d vector) فقط — الصور الخام
           مش بتتحفظ أبدًا.
"""
import base64
import json
import time
import threading
from pathlib import Path
from typing import Optional

import numpy as np

ROOT = Path("/home/ubuntu/jasper").resolve()
VOICE_DIR = ROOT / "jasper_core" / "voice"
VOICE_DIR.mkdir(parents=True, exist_ok=True)

FACEPRINT_PATH = VOICE_DIR / "youssef_faceprint.npy"
FACE_META_PATH = VOICE_DIR / "youssef_faceprint.json"


class FaceAuth:
    """Speaker-of-face verification for Youssef (cosine on ArcFace embeddings)."""

    def __init__(self, threshold: float = 0.5):
        self.threshold = threshold
        self._app = None
        self._lock = threading.Lock()
        self._ref_cache = None  # in-memory L2-normalized faceprint (adapts online)
        self._last_save = 0.0  # throttled disk-save timestamp (60s)
        self._ADAPT_ALPHA = 0.05      # gentle online adaptation strength
        self._ADAPT_SIM = 0.62        # adapt only when the owner is clearly verified
        self._ADAPT_SAVE_INTERVAL = 60.0  # seconds between disk flushes

    def _get_ref(self):
        """Load the faceprint ONCE into RAM (L2-normalized) and keep it fresh."""
        with self._lock:
            if self._ref_cache is None:
                if not FACEPRINT_PATH.exists():
                    return None
                try:
                    ref = np.load(FACEPRINT_PATH).astype(np.float32)
                except Exception:
                    return None
                ref = ref / (np.linalg.norm(ref) + 1e-9)
                self._ref_cache = ref
            return self._ref_cache

    def _load(self):
        with self._lock:
            if self._app is None:
                import insightface
                print("[FaceAuth] Loading insightface (ArcFace R50 / buffalo_l) on CPU...")
                self._app = insightface.app.FaceAnalysis(
                    name="buffalo_l", providers=["CPUExecutionProvider"])
                self._app.prepare(ctx_id=-1, det_size=(320, 320))
                print("[FaceAuth] Face engine ready.")
            return self._app

    def _embed_bytes(self, image_bytes: bytes) -> Optional[np.ndarray]:
        """JPEG/PNG bytes → 512-d L2-normalized embedding (largest face) or None."""
        import cv2
        arr = np.frombuffer(image_bytes, dtype=np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return None
        app = self._load()
        faces = app.get(img)
        if not faces:
            return None
        face = max(faces, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1]))
        emb = np.asarray(face.embedding, dtype=np.float32)
        n = float(np.linalg.norm(emb))
        if n < 1e-9:
            return None
        return emb / n

    def _embed_b64(self, b64: str) -> Optional[np.ndarray]:
        raw = str(b64).split(",")[-1]  # tolerate data: URLs
        return self._embed_bytes(base64.b64decode(raw, validate=False))

    def is_enrolled(self) -> bool:
        return FACEPRINT_PATH.exists()

    def status(self) -> dict:
        meta = None
        try:
            meta = json.loads(FACE_META_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {"enrolled": self.is_enrolled(), "threshold": self.threshold, "meta": meta}

    def enroll(self, frames_b64: list) -> dict:
        """Average the embeddings of every frame that contains a face."""
        embs = []
        for f in (frames_b64 or [])[:8]:
            try:
                e = self._embed_b64(f)
            except Exception:
                e = None
            if e is not None:
                embs.append(e)
        if not embs:
            raise ValueError("no face detected in any frame")
        ref = np.mean(embs, axis=0).astype(np.float32)
        ref = ref / (np.linalg.norm(ref) + 1e-9)
        np.save(FACEPRINT_PATH, ref)
        with self._lock:
            self._ref_cache = ref
            self._last_save = time.monotonic()
        FACE_META_PATH.write_text(json.dumps({
            "enrolled_at": time.time(),
            "frames_used": len(embs),
            "frames_sent": len(frames_b64 or []),
            "dim": int(ref.shape[0]),
            "engine": "insightface/arcface_r50/buffalo_l",
        }, ensure_ascii=False))
        return {"enrolled": True, "frames_used": len(embs), "dim": int(ref.shape[0])}

    def verify(self, frame_b64: str) -> dict:
        ref = self._get_ref()
        if ref is None:
            return {"verified": False, "enrolled": False, "reason": "not_enrolled"}
        emb = self._embed_b64(frame_b64)
        if emb is None:
            return {"verified": False, "enrolled": True, "reason": "no_face_detected"}
        sim = float(np.dot(emb, ref) / (np.linalg.norm(emb) * np.linalg.norm(ref) + 1e-9))
        verified = bool(sim >= self.threshold)
        result = {
            "verified": verified,
            "enrolled": True,
            "similarity": round(sim, 4),
            "threshold": self.threshold,
        }
        # ── Smooth online adaptation (morning lighting / glasses / tired face) ──
        # When the owner is clearly verified (sim >= 0.62), gently nudge the
        # stored faceprint toward the current embedding (alpha=0.05) and flush
        # to disk at most every 60s so we never hammer the disk.
        if verified and sim >= self._ADAPT_SIM:
            with self._lock:
                updated = (1.0 - self._ADAPT_ALPHA) * self._ref_cache + self._ADAPT_ALPHA * emb
                self._ref_cache = updated / (np.linalg.norm(updated) + 1e-9)
                now = time.monotonic()
                if now - self._last_save >= self._ADAPT_SAVE_INTERVAL:
                    try:
                        np.save(FACEPRINT_PATH, self._ref_cache.astype(np.float32))
                        self._last_save = now
                        result["online_learned"] = True
                    except Exception:
                        pass
        return result


_face_auth: Optional[FaceAuth] = None
_face_auth_lock = threading.Lock()


def get_face_auth() -> FaceAuth:
    global _face_auth
    with _face_auth_lock:
        if _face_auth is None:
            _face_auth = FaceAuth()
        return _face_auth
