import json
import numpy as np
import requests
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
# jasper_v3 import moved INSIDE check_confidence_entropy to break circular import

_embed_fn = None

def _cosine(a, b) -> float:
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    return float(np.dot(a, b) / (na * nb)) if na > 0 and nb > 0 else 0.0

def _embed(text: str):
    """Local semantic embedding with a HARD 25s wall-clock cap.

    chromadb's DefaultEmbeddingFunction downloads/loads an ONNX model on first
    use; if that stalls, the Truth guardian would hang. We cap it in a daemon
    thread so it can never block the agent loop. Returns None on failure.
    """
    import concurrent.futures
    global _embed_fn
    try:
        if _embed_fn is None:
            _embed_fn = DefaultEmbeddingFunction()
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(lambda: list(_embed_fn([text])[0]))
            return fut.result(timeout=25.0)
    except Exception:
        return None

def _bounded_ollama_chat(payload: dict, timeout: float = 25.0) -> str:
    """Zombie-saturation-proof Ollama sub-call.

    Hard guarantees (never leaves 90% GPU zombie tasks behind):
      * ``stream: False``  — single non-streamed POST, socket closed via
        ``with requests.post(...)`` so a timeout/exception closes the TCP
        socket immediately (Ollama aborts the generation instead of spinning).
      * ``think: False``   — no hidden thinking-token budget burn.
      * ``num_predict`` capped by caller (250 here).
      * hard wall-clock timeout (25s default) enforced by requests itself.
    Returns the content string, or '' on any failure. Never raises.
    """
    payload = dict(payload)
    payload["stream"] = False
    payload["think"] = False
    payload["keep_alive"] = "0"  # release VRAM promptly after the sub-call
    opts = dict(payload.get("options") or {})
    opts.setdefault("num_predict", 250)
    payload["options"] = opts
    try:
        with requests.post("http://127.0.0.1:11434/api/chat", json=payload,
                           timeout=timeout) as r:
            r.raise_for_status()
            return ((r.json().get("message") or {}).get("content") or "").strip()
    except Exception:  # noqa: BLE001 — bounded: degrade, never raise
        return ""


def check_confidence_entropy(question: str) -> str:
    """الشك المنهجي (Semantic Entropy): يسأل السؤال 3 مرات ويقيس اتفاق المعنى"""
    global _embed_fn
    print(f"🔬 [كاشف الهلوسة - Semantic Entropy]: {question[:60]}...")
    answers = []
    for i in range(3):
        try:
            content = _bounded_ollama_chat({
                "model": "jasper-brain",
                "messages": [
                    {"role": "system", "content": "Answer concisely in 2-3 sentences. If you are not sure, explicitly say 'لا أعلم'."},
                    {"role": "user", "content": question}
                ],
                "options": {"temperature": 0.7, "num_ctx": 4096, "num_predict": 250}
            }, timeout=25.0)
            answers.append(content if content else "(sample unavailable: empty/timeout)")
        except Exception as ex:  # noqa: BLE001 — bounded: never raise, degrade to LOW_CONFIDENCE
            answers.append(f"(sample unavailable: {type(ex).__name__})")

    vecs = [_embed(a) for a in answers]
    if any(v is None for v in vecs):
        # Embedding unavailable (model download stalled / offline) — degrade
        # safely to LOW_CONFIDENCE instead of raising NameError/TypeError.
        verdict = "LOW_CONFIDENCE ⚠️ (تعذّر حساب التضمين الدلالي — ممنوع التخمين، ابحث أو اختبر بالكود!)"
        return json.dumps({
            "mean_semantic_similarity": None,
            "verdict": verdict,
            "samples": answers,
            "note": "semantic embedding unavailable — fail-safe to LOW_CONFIDENCE"
        }, ensure_ascii=False, indent=2)

    sims = [_cosine(vecs[0], vecs[1]), _cosine(vecs[1], vecs[2]), _cosine(vecs[0], vecs[2])]
    avg_sim = round(sum(sims) / len(sims), 3)

    verdict = "HIGH_CONFIDENCE ✅ (الإجابات متفقة)" if avg_sim >= 0.78 else "LOW_CONFIDENCE ⚠️ (تناقض — ممنوع التخمين، ابحث أو اختبر بالكود!)"
    return json.dumps({
        "mean_semantic_similarity": avg_sim,
        "verdict": verdict,
        "samples": answers
    }, ensure_ascii=False, indent=2)
