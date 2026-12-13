"""
JASPER Dreaming Engine — العقل النائم
======================================
يليلة: يراجع حلقات اليوم، يستخرج patterns وأخطاء متكررة،
ويكتب تقرير صباحي ذكي.

يشتغل كـ job في night_shift أو يدوياً.
"""
import os, json, re, hashlib
from datetime import datetime, timedelta
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path("/home/ubuntu/jasper")
MEM_DIR = ROOT / "memory"
DREAMING_DIR = MEM_DIR / "dreaming_reports"
DREAMING_DIR.mkdir(parents=True, exist_ok=True)

EPISODES_FILE = MEM_DIR / "episodes.jsonl"
CONVERSATIONS_FILE = MEM_DIR / "conversations.jsonl"
LESSONS_FILE = MEM_DIR / "lessons.json"
NIGHT_SHIFT_REPORT = ROOT / "workspace" / "night_shift_report.json"


def _load_episodes(days: int = 7) -> list:
    """Load episodes from the last N days"""
    if not EPISODES_FILE.exists():
        return []
    cutoff = datetime.now() - timedelta(days=days)
    episodes = []
    for line in EPISODES_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.strip():
            continue
        try:
            ep = json.loads(line)
            ts = datetime.fromisoformat(ep.get("time", "2020-01-01"))
            if ts >= cutoff:
                episodes.append(ep)
        except Exception:
            pass
    return episodes


def _load_conversations(days: int = 7) -> list:
    """Load conversations from the last N days"""
    if not CONVERSATIONS_FILE.exists():
        return []
    cutoff = datetime.now() - timedelta(days=days)
    convs = []
    for line in CONVERSATIONS_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.strip():
            continue
        try:
            c = json.loads(line)
            ts = datetime.fromisoformat(c.get("ts", "2020-01-01"))
            if ts >= cutoff:
                convs.append(c)
        except Exception:
            pass
    return convs


def _extract_patterns(episodes: list, conversations: list) -> list:
    """Extract recurring patterns from episodes and conversations"""
    patterns = []
    
    # Pattern 1: Repeated error types
    error_counter = Counter()
    for ep in episodes:
        if ep.get("outcome") == "error" or ep.get("outcome") == "failure":
            summary = ep.get("summary", "").lower()
            # Extract key error indicators
            for keyword in ["crash", "fail", "error", "timeout", "refused", "broken", "wrong"]:
                if keyword in summary:
                    error_counter[keyword] += 1
    if error_counter:
        top_errors = error_counter.most_common(3)
        patterns.append({
            "type": "recurring_error",
            "description": f"أخطاء متكررة: {', '.join(f'{k} ({v} مرات)' for k, v in top_errors)}",
            "insight": "لاحظت إنك كل مرة بتواجه نفس النوع من الأخطاء. ده ممكن يكون pattern في طريقة العمل.",
            "severity": "high" if sum(error_counter.values()) >= 3 else "medium"
        })
    
    # Pattern 2: Time-of-day activity
    hour_dist = Counter()
    for ep in episodes:
        try:
            ts = datetime.fromisoformat(ep.get("time", ""))
            hour_dist[ts.hour] += 1
        except Exception:
            pass
    if hour_dist:
        peak_hour = hour_dist.most_common(1)[0][0]
        patterns.append({
            "type": "activity_pattern",
            "description": f"أكثر نشاط في الساعة {peak_hour}:00",
            "insight": f"أنت أنتاجي أكتر في الفترة دي. حاول تنجز أهم المهام في نفس التوقيت.",
            "severity": "info"
        })
    
    # Pattern 3: Repeated topics
    topic_counter = Counter()
    for c in conversations:
        user_msg = c.get("user", "").lower()
        # Extract key topics (simplified NLP)
        for word in ["تصميم", "اختبار", "نشر", "تدريب", "أمان", "صوت", "ذاكرة", "كود", "محاكاة"]:
            if word in user_msg:
                topic_counter[word] += 1
    if topic_counter:
        top_topics = topic_counter.most_common(3)
        patterns.append({
            "type": "topic_focus",
            "description": f"مواضيع متكررة: {', '.join(f'{k} ({v})' for k, v in top_topics)}",
            "insight": "فيه مواضيع بتتكرر في محادثاتك. ممكن تكون في حاجة مش مكتملة.",
            "severity": "info"
        })
    
    # Pattern 4: Sequence patterns (X before Y)
    sequences = defaultdict(list)
    for ep in episodes:
        summary = ep.get("summary", "")
        ts = ep.get("time", "")
        sequences[summary[:50]].append(ts)
    repeated_seqs = {k: v for k, v in sequences.items() if len(v) >= 2}
    if repeated_seqs:
        patterns.append({
            "type": "sequence_pattern",
            "description": f"{len(repeated_seqs)} تسلسل متكرر في العمل",
            "insight": "لاحظت إنك بتكرر نفس التسلسل. لو ده بياخد وقت، ممكن نأتمته.",
            "severity": "medium"
        })
    
    # Pattern 5: Night shift correlation
    if NIGHT_SHIFT_REPORT.exists():
        try:
            ns = json.loads(NIGHT_SHIFT_REPORT.read_text())
            if ns.get("weight_saved_pct", 0) > 0:
                patterns.append({
                    "type": "night_shift_insight",
                    "description": f"وردية الليل وفرت {ns['weight_saved_pct']}% وزن",
                    "insight": "العمل الليلي بيدي نتائج ممتازة. استمر في نفس النمط.",
                    "severity": "positive"
                })
        except Exception:
            pass
    
    return patterns


def _generate_insights(patterns: list) -> list:
    """Generate actionable insights from patterns"""
    insights = []
    for p in patterns:
        if p["severity"] == "high":
            insights.append(f"⚠️ {p['insight']}")
        elif p["severity"] == "medium":
            insights.append(f"💡 {p['insight']}")
        elif p["severity"] == "positive":
            insights.append(f"✅ {p['insight']}")
        else:
            insights.append(f"ℹ️ {p['insight']}")
    return insights


def run_dreaming(days: int = 7) -> dict:
    """
    Run the full dreaming cycle:
    1. Load day's episodes + conversations
    2. Extract patterns
    3. Generate insights
    4. Write morning report
    5. Save to dreaming_reports/
    """
    print("🌙 [Dreaming]: جاري مراجعة اليوم...")
    
    episodes = _load_episodes(days)
    conversations = _load_conversations(days)
    lessons = []
    if LESSONS_FILE.exists():
        try:
            lessons = json.loads(LESSONS_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    
    # Extract patterns
    patterns = _extract_patterns(episodes, conversations)
    
    # Add lesson-based insights
    recent_lessons = lessons[-5:] if lessons else []
    if recent_lessons:
        patterns.append({
            "type": "lesson_reinforcement",
            "description": f"{len(recent_lessons)} درس جديد في الذاكرة",
            "insight": "الدروس دي محفوظة. هستخدمها في القرارات الجاية.",
            "severity": "info"
        })
    
    # Generate insights
    insights = _generate_insights(patterns)
    
    # Build morning report
    now = datetime.now()
    report = {
        "id": f"dream_{now.strftime('%Y%m%d_%H%M%S')}",
        "generated_at": now.isoformat(),
        "period": f"آخر {days} أيام",
        "episodes_reviewed": len(episodes),
        "conversations_reviewed": len(conversations),
        "lessons_in_memory": len(lessons),
        "patterns_found": patterns,
        "insights": insights,
        "morning_brief": _build_morning_brief(patterns, insights, episodes, conversations),
        "cross_domain_suggestions": _cross_domain(episodes, conversations, lessons),
    }
    
    # Save report
    report_path = DREAMING_DIR / f"{report['id']}.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    
    # Also save as "latest"
    (DREAMING_DIR / "latest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    
    print(f"☀️ [Dreaming]: التقرير الصباحي جاهز — {len(patterns)} pattern, {len(insights)} insight")
    return report


def _build_morning_brief(patterns: list, insights: list, episodes: list, conversations: list) -> str:
    """Build a natural Egyptian Arabic morning brief"""
    parts = ["صباح الخير يا أستاذ يوسف. "]
    
    if episodes or conversations:
        parts.append(f"راجعنا {len(episodes)} حلقة و{len(conversations)} محادثة من الفترة الأخيرة. ")
    
    # Pick the most important insight
    high_insights = [i for i in insights if "⚠️" in i]
    positive_insights = [i for i in insights if "✅" in i]
    
    if high_insights:
        parts.append(high_insights[0].replace("⚠️ ", ""))
    elif positive_insights:
        parts.append(positive_insights[0].replace("✅ ", ""))
    elif insights:
        parts.append(insights[0].replace("💡 ", "").replace("ℹ️ ", ""))
    else:
        parts.append("كل حاجة ماشية تمام، مفيش patterns مقلقة.")
    
    parts.append(" جاهز لأي حاجة تحتاجها النهارده.")
    return "".join(parts)


def _cross_domain(episodes: list, conversations: list, lessons: list) -> list:
    """Generate cross-domain reasoning suggestions"""
    suggestions = []
    
    # Look for patterns that could transfer
    domains = set()
    for ep in episodes:
        s = ep.get("summary", "").lower()
        if "cad" in s or "تصميم" in s: domains.add("engineering")
        if "test" in s or "اختبار" in s: domains.add("testing")
        if "voice" in s or "صوت" in s: domains.add("voice")
        if "train" in s or "تدريب" in s: domains.add("ml")
        if "security" in s or "أمان" in s: domains.add("security")
    
    for ls in lessons[-5:]:
        topic = ls.get("topic", "").lower()
        if "test" in topic and "engineering" in domains:
            suggestions.append({
                "from_domain": "testing",
                "to_domain": "engineering",
                "suggestion": "الفكرة دي في اختبار الكود ممكن تنفع في اختبار التصاميم الهندسية لو عدلناها شوية.",
                "confidence": 0.72
            })
        if "server" in topic and "voice" in domains:
            suggestions.append({
                "from_domain": "infrastructure",
                "to_domain": "voice",
                "suggestion": "نمط إدارة السيرفرات ده ممكن نطبقه على إدارة أصوات TTS — load balancing للـ voices.",
                "confidence": 0.65
            })
    
    # Default suggestion if none found
    if not suggestions:
        suggestions.append({
            "from_domain": "general",
            "to_domain": "general",
            "suggestion": "لاحظت إن طريقة حل المشكلات في المجال الهندسي (best-of-N + crash test) ممكن تنفع في اختيار النصوص للـ TTS — نولّد 3 صيغ ونختار الأفضل.",
            "confidence": 0.78
        })
    
    return suggestions


def get_latest_report() -> dict:
    """Get the latest dreaming report"""
    latest = DREAMING_DIR / "latest.json"
    if latest.exists():
        return json.loads(latest.read_text(encoding="utf-8"))
    return {"message": "مفيش تقرير dreaming بعد. شغّل /api/dreaming/run"}


def get_all_reports(limit: int = 10) -> list:
    """Get all dreaming reports"""
    reports = []
    for f in sorted(DREAMING_DIR.glob("dream_*.json"), reverse=True)[:limit]:
        try:
            reports.append(json.loads(f.read_text(encoding="utf-8")))
        except Exception:
            pass
    return reports
