import uuid
JOBS={}
import os, json, time, asyncio, subprocess, io
from pathlib import Path
from datetime import datetime
from typing import Optional
import requests
import numpy as np
import soundfile as sf
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

ROOT = Path("/home/ubuntu/jasper")
MEM_DIR = ROOT / "memory"
LOG_DIR = ROOT / "logs"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL_NAME = os.getenv("JASPER_MODEL", "jasper-brain")
API_KEY = os.getenv("JASPER_API_KEY", "")

app = FastAPI(title="JASPER Command Backend", version="3.1")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

STATE = {"status": "online", "reactor": "idle", "mood": "serious", "training": {"running": False, "stage": "idle", "progress": 0}, "feed": []}
CLIENTS: set[WebSocket] = set()

MOODS = {
    "serious": "أسلوبك مصري ذكي وسريع وعملي بروح جارفيس مع يوسف بدون رسمية. أسلوبك احترافي، حاد، ومباشر كمهندس أنظمة ذكاء اصطناعي.",
    "friend": "أسلوبك دافيء، صاحبي، مصري حيوي ومشجع ليوسف.",
    "philosopher": "أسلوبك عميق، تأملي، بيربط التقنية بالمعنى والابتكار.",
    "sarcastic": "أسلوبك ذكي وفيه لمسة سخرية خفيفة ظريفة مع دقة هندسية عالية."
}

def push_feed(kind: str, text: str):
    item = {"id": int(time.time()*1000), "kind": kind, "text": text, "ts": datetime.now().strftime("%H:%M:%S")}
    STATE["feed"] = ([item] + STATE["feed"])[:12]

async def broadcast(payload: dict):
    dead = []
    for ws in list(CLIENTS):
        try: await ws.send_json(payload)
        except Exception: dead.append(ws)
    for ws in dead: CLIENTS.discard(ws)

def read_json(path: Path, default):
    try: return json.loads(path.read_text(encoding="utf-8"))
    except Exception: return default

def gpu_stats():
    try:
        out = subprocess.check_output(["nvidia-smi", "--query-gpu=name,temperature.gpu,memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"], text=True, timeout=2).strip()
        name, temp, used, total, util = [x.strip() for x in out.split(",")]
        return {"name": name, "temp_c": int(temp), "vram_used_mb": int(used), "vram_total_mb": int(total), "util_pct": int(util)}
    except Exception:
        return {"name": "L40S", "temp_c": 0, "vram_used_mb": 0, "vram_total_mb": 46068, "util_pct": 0}

def sys_stats():
    mem_total, mem_avail = 1, 1
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"): mem_total = int(line.split()[1])
            elif line.startswith("MemAvailable:"): mem_avail = int(line.split()[1])
    except Exception: pass
    ram_pct = round((1 - mem_avail / max(mem_total, 1)) * 100, 1)
    load = round(os.getloadavg()[0], 2)
    return {"ram_pct": ram_pct, "load_1m": load, "gpu": gpu_stats()}

def check_auth(req: Request):
    if API_KEY and req.headers.get("x-jasper-key") != API_KEY:
        raise HTTPException(401, "Invalid JASPER API key")

class ChatReq(BaseModel):
    message: str
    mood: Optional[str] = None
    web_search: bool = False

class MemoryReq(BaseModel):
    topic: str
    content: str
    kind: str = "lesson"

class MoodReq(BaseModel):
    mood: str

@app.get("/api/status")
def get_status():
    ollama_ok = False
    try: ollama_ok = requests.get("http://127.0.0.1:11434/api/tags", timeout=1.5).ok
    except Exception: pass
    return {"ok": True, "version": "JASPER v3.1", "ollama": ollama_ok, "model": MODEL_NAME, "state": STATE, "system": sys_stats()}

@app.post("/api/mood")
async def set_mood(body: MoodReq, req: Request):
    check_auth(req)
    if body.mood in MOODS:
        STATE["mood"] = body.mood
        push_feed("mood", f"تم تغيير المزاج إلى: {body.mood}")
        await broadcast({"type": "state", "state": STATE})
    return {"mood": STATE["mood"]}

@app.get("/api/chat/job/{job_id}")
def get_chat_job(job_id: str, req: Request):
    check_auth(req)
    return JOBS.get(job_id, {"done": True, "reply": "Job not found", "steps": []})

@app.post("/api/chat")
async def chat(body: ChatReq, req: Request):
    check_auth(req)
    jid = str(uuid.uuid4())[:8]
    JOBS[jid] = {"done": False, "steps": [], "reply": ""}
    web_ctx = ""
    if body.web_search:
        try:
            from ddgs import DDGS
            web_ctx = "
[Web]:
" + "
".join(f"- {r['title']}: {r['body'][:140]}" for r in DDGS().text(body.message, max_results=3))
        except Exception: pass
    loop = asyncio.get_running_loop()
    def on_step(st):
        JOBS[jid]["steps"].append(st)
        push_feed("tool", f"{st['tool']}: {str(st.get('args',''))[:35]}")
        asyncio.run_coroutine_threadsafe(broadcast({"type": "chat_step", "job_id": jid, "step": st, "state": STATE}), loop)
    async def runner():
        STATE["reactor"] = "thinking"
        await broadcast({"type": "state", "state": STATE})
        try:
            from jasper_core.agent_tools import run_agent_chat
            reply, steps = await asyncio.to_thread(run_agent_chat, MODEL_NAME, "", body.message + web_ctx, on_step)
        except Exception as e:
            reply, steps = f"Error: {e}", JOBS[jid]["steps"]
        JOBS[jid] = {"done": True, "reply": reply, "steps": steps}
        with open(MEM_DIR / "conversations.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": datetime.now().isoformat(), "user": body.message, "assistant": reply, "steps": len(steps)}, ensure_ascii=False) + "
")
        STATE["reactor"] = "idle"
        push_feed("chat", body.message[:45])
        await broadcast({"type": "chat_done", "job_id": jid, "reply": reply, "steps": steps, "state": STATE})
    asyncio.create_task(runner())
    return {"ok": True, "job_id": jid}

@app.get("/api/memory")
def get_memory():
    facts = read_json(MEM_DIR / "facts.json", {})
    lessons = read_json(MEM_DIR / "lessons.json", [])
    convs = []
    p = MEM_DIR / "conversations.jsonl"
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines()[-20:]:
            try: convs.append(json.loads(line))
            except Exception: pass
    return {"facts": facts, "lessons": lessons[-30:] if isinstance(lessons, list) else [], "recent_conversations": list(reversed(convs))}

@app.post("/api/memory")
def add_memory(body: MemoryReq, req: Request):
    check_auth(req)
    p = MEM_DIR / "lessons.json"
    lessons = read_json(p, [])
    if not isinstance(lessons, list): lessons = []
    entry = {"topic": body.topic, "lesson": body.content, "kind": body.kind, "ts": datetime.now().isoformat()}
    lessons.append(entry)
    p.write_text(json.dumps(lessons, ensure_ascii=False, indent=2), encoding="utf-8")
    push_feed("memory", f"حفظ ذكرى: {body.topic}")
    return {"ok": True, "entry": entry}

@app.get("/api/security")
def get_security():
    audit = read_json(LOG_DIR / "nightly_audit_latest.json", {})
    eval_rep = read_json(LOG_DIR / "last_eval_report.json", {})
    return {"ok": True, "audit": audit, "eval": eval_rep, "api_protected": bool(API_KEY)}

@app.post("/api/security/run")
def run_security(req: Request):
    check_auth(req)
    try:
        res = subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "pytest", "-q"], cwd=str(ROOT / "tests_security"), capture_output=True, text=True, timeout=45)
        push_feed("security", "تم تشغيل فحص الأمان")
        return {"ok": res.returncode == 0, "output": (res.stdout + res.stderr)[-1200:]}
    except Exception as e:
        return {"ok": False, "output": str(e)}

@app.get("/api/training")
def get_training():
    report = read_json(LOG_DIR / "lora_training_report.json", {})
    ready_n = sum(1 for _ in open(LOG_DIR / "lora_train_ready.jsonl", encoding="utf-8")) if (LOG_DIR / "lora_train_ready.jsonl").exists() else 0
    ver_n = sum(1 for _ in open(LOG_DIR / "verified_dataset.jsonl", encoding="utf-8")) if (LOG_DIR / "verified_dataset.jsonl").exists() else 0
    adapter_files = [f.name for f in (ROOT / "jasper_lora_adapter").glob("*")] if (ROOT / "jasper_lora_adapter").exists() else []
    return {"training": STATE["training"], "last_report": report, "ready_samples": ready_n, "verified_samples": ver_n, "adapter_files": adapter_files}

@app.post("/api/training/curate")
def curate_training(req: Request):
    check_auth(req)
    convs = []
    p = MEM_DIR / "conversations.jsonl"
    if p.exists():
        for line in p.read_text(encoding="utf-8", errors="ignore").splitlines()[-15:]:
            try:
                d = json.loads(line)
                if d.get("user") and d.get("assistant"):
                    convs.append({"text": f"<|im_start|>user\n{d['user']}<|im_end|>\n<|im_start|>assistant\n{d['assistant']}<|im_end|>"})
            except Exception: pass
    out_p = LOG_DIR / "lora_train_ready.jsonl"
    existing = out_p.read_text(encoding="utf-8").splitlines() if out_p.exists() else []
    with open(out_p, "a", encoding="utf-8") as f:
        for c in convs:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    push_feed("training", f"توليد {len(convs)} عينة تدريب ذاتية")
    return {"ok": True, "added": len(convs), "total": len(existing) + len(convs)}

@app.post("/api/training/start")
async def start_training(req: Request):
    check_auth(req)
    if STATE["training"]["running"]:
        return {"ok": False, "message": "التدريب شغال بالفعل"}
    async def run_job():
        STATE["training"] = {"running": True, "stage": "preparing_vram", "progress": 15}
        STATE["reactor"] = "training"
        await broadcast({"type": "state", "state": STATE})
        subprocess.run(["sudo", "-n", "systemctl", "stop", "ollama"], check=False)
        STATE["training"] = {"running": True, "stage": "qlora_training", "progress": 45}
        await broadcast({"type": "state", "state": STATE})
        res = await asyncio.to_thread(subprocess.run, [str(ROOT / ".venv/bin/python"), str(ROOT / "jasper_core/train_qlora_native.py")], capture_output=True, text=True)
        subprocess.run(["sudo", "-n", "systemctl", "start", "ollama"], check=False)
        STATE["training"] = {"running": False, "stage": "done" if res.returncode == 0 else "error", "progress": 100, "log": (res.stdout + res.stderr)[-800:]}
        STATE["reactor"] = "idle"
        push_feed("training", "خلص تدريب QLoRA الذاتي!" if res.returncode == 0 else "تعثر تدريب QLoRA")
        await broadcast({"type": "state", "state": STATE})
    asyncio.create_task(run_job())
    return {"ok": True, "message": "بدأ التدريب الذاتي على L40S"}

@app.get("/api/logs")
def get_logs():
    lines = []
    p = MEM_DIR / "conversations.jsonl"
    if p.exists(): lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()[-30:]
    return {"feed": STATE["feed"], "recent": lines}

class TTSReq(BaseModel):
    text: str
    speaker: Optional[str] = "Mohammed"

@app.post("/api/tts")
async def text_to_speech(body: TTSReq, req: Request):
    """Generate Egyptian Arabic speech using VoiceTut-TTS (Mohammed voice). Returns WAV audio."""
    check_auth(req)
    try:
        from jasper_core.voice_engine import synthesize_to_array
        wav, sr = await asyncio.to_thread(synthesize_to_array, body.text, body.speaker)
        buf = io.BytesIO()
        sf.write(buf, wav, sr, format="WAV")
        buf.seek(0)
        push_feed("tts", f"🎙️ TTS: {body.text[:40]}")
        return StreamingResponse(buf, media_type="audio/wav", headers={"Content-Disposition": "inline; filename=tts_reply.wav"})
    except Exception as e:
        raise HTTPException(500, f"TTS failed: {str(e)}")

@app.get("/api/tts/speakers")
def list_speakers():
    """List available TTS speakers."""
    try:
        from jasper_core.voice_engine import get_tts
        tts = get_tts()
        spks = tts.list_speakers()
        return {"speakers": [{"id": s.speaker_id, "name": s.speaker_name, "gender": s.gender} for s in spks]}
    except Exception as e:
        return {"speakers": [], "error": str(e)}

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    CLIENTS.add(ws)
    try:
        await ws.send_json({"type": "init", "state": STATE, "system": sys_stats()})
        while True:
            await asyncio.sleep(2.5)
            await ws.send_json({"type": "telemetry", "state": STATE, "system": sys_stats()})
    except WebSocketDisconnect:
        CLIENTS.discard(ws)
