from pathlib import Path
import re

ROOT = Path("/home/ubuntu/jasper")

# 1) Patch voice_pipeline.py: num_step=16 + prewarm()
vp = ROOT / "jasper_core" / "voice_pipeline.py"
vtxt = vp.read_text(encoding="utf-8")
Path(str(vp) + ".bak").write_text(vtxt, encoding="utf-8")

vtxt = vtxt.replace(
    'model.synthesize(text, speaker=self.SPEAKER, normalize=True, output=tmp_path)',
    'model.synthesize(text, speaker=self.SPEAKER, normalize=True, num_step=16, output=tmp_path)'
)

prewarm_method = '''
    def prewarm(self) -> None:
        """Warm TTS, STT, and Biometrics into L40S VRAM at server boot."""
        t0 = time.perf_counter()
        try:
            self.biometrics._load()
        except Exception as e:
            print(f"[Prewarm] Biometrics skipped: {e}", flush=True)
        try:
            self.tts._synth_wav_sync("تمام")
            print(f"[Prewarm] VoiceTut-TTS ready ({time.perf_counter()-t0:.1f}s)", flush=True)
        except Exception as e:
            print(f"[Prewarm] TTS skipped: {e}", flush=True)
        try:
            t1 = time.perf_counter()
            self.stt.transcribe(np.zeros(8000, dtype=np.float32), 16000)
            print(f"[Prewarm] QwenCleo-ASR ready ({time.perf_counter()-t1:.1f}s)", flush=True)
        except Exception as e:
            print(f"[Prewarm] STT skipped: {e}", flush=True)
'''

if "def prewarm(self)" not in vtxt:
    vtxt = vtxt.replace(
        "    # ── Fast speaker check (Barge-In)",
        prewarm_method + "\n    # ── Fast speaker check (Barge-In)",
        1,
    )

vp.write_text(vtxt, encoding="utf-8")

# 2) Patch server.py: Fast conversational path + Startup Prewarm + keep_alive=-1
sp = ROOT / "jasper_core" / "server.py"
stxt = sp.read_text(encoding="utf-8")
Path(str(sp) + ".bak").write_text(stxt, encoding="utf-8")

fast_helpers = '''
import re as _re_fast
_NEEDS_TOOLS_RE = _re_fast.compile(
    r"(افتح|اقرا|اقرأ|اكتب|عدل|عدّل|صلح|صلّح|امسح|احذف|شغل|شغّل|ابني|اصنع|صمم|درّب|درب|تدريب|"
    r"فحص|افحص|اختبر|ارفع|ابحث|دور|ملف|كود|مجلد|ذاكرة|احفظ|تذكر|افتكر|امان|أمان|سرب|ورشة|هولوجرام|"
    r"العمليات|اوقف|إيقاف|كانسل|موقع|رابط|محاكاة|بايثون|جيت|كلاود|تيرمينال|سيرفر|"
    r"\\b(?:open|read|write|patch|edit|fix|delete|remove|run|build|deploy|push|commit|git|"
    r"search|find|grep|test|lint|ruff|pytest|train|qlora|lora|cad|stl|step|simulat|pybamm|"
    r"sympy|arxiv|playwright|screenshot|inspect|security|bandit|audit|memory|skill|tool|"
    r"swarm|job|cancel|http|url|file|code|src|web_ui|jasper_core|server\\.py)\\b)",
    _re_fast.IGNORECASE,
)

def _fast_voice_chat(message: str, mood: str, mem_ctx: str = "") -> Optional[str]:
    """Sub-second conversational reply using jasper-brain (think=False, keep_alive=-1)."""
    mood_desc = {
        "serious": "حازم ومباشر ومختصر",
        "friend": "ودود، مصري دافي وحيوي، كأنك أخ وصاحب يوسف في الورشة",
        "philosopher": "عميق وهادي وملهم",
        "sarcastic": "خفيف الظل وساخر بلطف مصري",
    }.get(mood, "ودود ومصري طبيعي")

    history = []
    try:
        conv_p = MEM_DIR / "conversations.jsonl"
        if conv_p.exists():
            lines = [l for l in conv_p.read_text(encoding="utf-8", errors="ignore").splitlines()[-4:] if l.strip()]
            for l in lines:
                row = json.loads(l)
                if row.get("user"):
                    history.append({"role": "user", "content": str(row["user"])[:200]})
                if row.get("assistant"):
                    history.append({"role": "assistant", "content": str(row["assistant"])[:240]})
    except Exception:
        pass

    sys_prompt = (
        f"أنت J.A.R.V.I.S. (جارفيس)، المساعد الشخصي الذكي ليوسف ناجي على سيرفر NVIDIA L40S. "
        f"أسلوبك الآن: {mood_desc}. "
        "تكلم بالعامية المصرية الطبيعية بوضوح وسرعة (جملة أو جملتين قصار جاهزين للنطق الصوتي مباشرة). "
        "ممنوع الرموز التعبيرية الكثيرة أو القوائم الطويلة أو وصف حركات بين نجمتين."
    )
    if mem_ctx:
        sys_prompt += "\n" + mem_ctx[:400]

    msgs = [{"role": "system", "content": sys_prompt}] + history + [{"role": "user", "content": message}]
    r = requests.post(
        OLLAMA_URL,
        json={
            "model": MODEL_NAME,
            "messages": msgs,
            "stream": False,
            "think": False,
            "keep_alive": -1,
            "options": {"num_predict": 140, "temperature": 0.7},
        },
        timeout=20,
    )
    r.raise_for_status()
    return (r.json().get("message", {}).get("content") or "").strip() or None

@app.on_event("startup")
async def _startup_prewarm():
    def _bg():
        try:
            requests.post(
                OLLAMA_URL,
                json={"model": MODEL_NAME, "messages": [{"role": "user", "content": "hi"}],
                      "stream": False, "think": False, "keep_alive": -1, "options": {"num_predict": 1}},
                timeout=90,
            )
            print("[Prewarm] Ollama jasper-brain pinned (keep_alive=-1)", flush=True)
        except Exception as e:
            print(f"[Prewarm] Ollama skipped: {e}", flush=True)
        try:
            from jasper_core.voice_pipeline import get_pipeline
            get_pipeline().prewarm()
        except Exception as e:
            print(f"[Prewarm] Voice pipeline skipped: {e}", flush=True)
    threading.Thread(target=_bg, daemon=True).start()
'''

if "def _fast_voice_chat(" not in stxt:
    stxt = stxt.replace('@app.post("/api/chat")', fast_helpers + '\n\n@app.post("/api/chat")', 1)

fast_branch = '''    # ── Fast Voice Chat Path (<0.5s): no heavy agent loop for casual talk ──
    if not body.web_search and not active and len(body.message.strip()) <= 160 and not _NEEDS_TOOLS_RE.search(body.message):
        try:
            fast_reply = await asyncio.to_thread(_fast_voice_chat, body.message, body.mood or STATE.get("mood", "friend"), mem_ctx)
            if fast_reply:
                with open(MEM_DIR / "conversations.jsonl", "a", encoding="utf-8") as f:
                    f.write(json.dumps({"ts": datetime.now().isoformat(), "user": body.message, "assistant": fast_reply, "steps": 0, "fast": True}, ensure_ascii=False) + "\\n")
                push_feed("chat", body.message[:45])
                return {"ok": True, "reply": fast_reply, "steps": [], "fast": True}
        except Exception:
            pass

'''

if "Fast Voice Chat Path" not in stxt:
    stxt = stxt.replace("    loop = asyncio.get_running_loop()", fast_branch + "    loop = asyncio.get_running_loop()", 1)

sp.write_text(stxt, encoding="utf-8")
print("Turbo upgrade applied successfully!")
