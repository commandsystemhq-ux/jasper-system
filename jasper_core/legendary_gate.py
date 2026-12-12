import time, subprocess

def evaluate_legendary_tool(candidate_code: str, test_cmd: str, baseline_speed_ms: float = 100.0) -> dict:
    """بوابة الأسطورية: لو الأداة مخدتش تقييم أعلى من البديل، تترفض وتتعاد!"""
    print("⚖️ [بوابة الأسطورية تفحص الأداة الجديدة]...")
    score = 100
    reasons = []

    # 1. فحص الحجم والبساطة (مفيش تعقيد زايد)
    lines = len([l for l in candidate_code.splitlines() if l.strip()])
    if lines > 300:
        score -= 20
        reasons.append("الكود طويل زيادة عن اللزوم (عقد من غير داعي)")

    # 2. فحص الأمان (مفيش eval ولا exec ولا أسرار)
    if any(bad in candidate_code for bad in ["eval(", "exec(", "shell=True", "password", "secret"]):
        score -= 50
        reasons.append("الكود يحتوي على ممارسات أمنية غير مقبولة")

    # 3. فحص الاختبار والسرعة
    t0 = time.time()
    t_res = subprocess.run(test_cmd, shell=True, capture_output=True, text=True, timeout=30)
    dur_ms = (time.time() - t0) * 1000

    if t_res.returncode != 0:
        score -= 60
        reasons.append("الاختبارات فشلت!")
    elif dur_ms > baseline_speed_ms * 1.5:
        score -= 15
        reasons.append(f"أبطأ من المعدل المطلوب ({dur_ms:.1f}ms مقابل {baseline_speed_ms}ms)")

    is_legendary = score >= 80
    return {
        "verdict": "LEGENDARY_ACCEPTED 🏆" if is_legendary else "REJECTED_NEEDS_IMPROVEMENT ❌",
        "score": score,
        "execution_time_ms": round(dur_ms, 2),
        "issues": reasons or ["الكود نظيف، سريع، آمن، ومطابق لأعلى المواصفات!"]
    }
