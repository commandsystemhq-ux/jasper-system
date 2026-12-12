import json
import numpy as np
from chromadb.utils.embedding_functions import DefaultEmbeddingFunction
import jasper_core.jasper_v3 as jv3

_embed_fn = None

def _cosine(a, b) -> float:
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    return float(np.dot(a, b) / (na * nb)) if na > 0 and nb > 0 else 0.0

def check_confidence_entropy(question: str) -> str:
    """الشك المنهجي (Semantic Entropy): يسأل السؤال 3 مرات ويقيس اتفاق المعنى"""
    global _embed_fn
    print(f"🔬 [كاشف الهلوسة - Semantic Entropy]: {question[:60]}...")
    answers = []
    for i in range(3):
        m = jv3._ollama_stream_post({
            "model": "jasper-brain",
            "messages": [
                {"role": "system", "content": "Answer concisely in 2-3 sentences. If you are not sure, explicitly say 'لا أعلم'."},
                {"role": "user", "content": question}
            ],
            "think": False,
            "options": {"temperature": 0.7, "num_ctx": 4096, "num_predict": 250}
        })
        answers.append((m.get("content") or "").strip())

    if _embed_fn is None:
        _embed_fn = DefaultEmbeddingFunction()
    vecs = _embed_fn(answers)
    sims = [_cosine(vecs[0], vecs[1]), _cosine(vecs[1], vecs[2]), _cosine(vecs[0], vecs[2])]
    avg_sim = round(sum(sims) / len(sims), 3)

    verdict = "HIGH_CONFIDENCE ✅ (الإجابات متفقة)" if avg_sim >= 0.78 else "LOW_CONFIDENCE ⚠️ (تناقض — ممنوع التخمين، ابحث أو اختبر بالكود!)"
    return json.dumps({
        "mean_semantic_similarity": avg_sim,
        "verdict": verdict,
        "samples": answers
    }, ensure_ascii=False, indent=2)
