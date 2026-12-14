import os, json, time, uuid, asyncio, subprocess, tempfile
from pathlib import Path
from datetime import datetime
from typing import Optional
import requests
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel

ROOT = Path("/home/ubuntu/jasper").resolve()
MEM_DIR, LOG_DIR = ROOT / "memory", ROOT / "logs"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL_NAME = os.getenv("JASPER_MODEL", "jasper-brain")
API_KEY = os.getenv("JASPER_API_KEY", "")

app = FastAPI(title="JASPER Self-Builder", version="3.3")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
STATE = {"status": "online", "reactor": "idle", "mood": "friend", "training": {"running": False, "stage": "idle", "progress": 0}, "feed": []}
CLIENTS = set()
JOBS = {}

def push_feed(kind: str, text: str):
    STATE["feed"] = ([{"id": int(time.time()*1000), "kind": kind, "text": text, "ts": datetime.now().strftime("%H:%M:%S")}] + STATE["feed"])[:12]

async def broadcast(payload: dict):
    for ws in list(CLIENTS):
        try: await ws.send_json(payload)
        except Exception: CLIENTS.discard(ws)

def read_json(path: Path, default):
    try: return json.loads(path.read_text(encoding="utf-8"))
    except Exception: return default

def sys_stats():
    gpu = {"name": "N/A", "temp_c": None, "vram_used_mb": None, "vram_total_mb": None, "util_pct": None}
    try:
        n, t, u, tot, ut = [x.strip() for x in subprocess.check_output(["nvidia-smi", "--query-gpu=name,temperature.gpu,memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"], text=True, timeout=3).strip().split(",")]
        gpu = {"name": n, "temp_c": int(t), "vram_used_mb": int(u), "vram_total_mb": int(tot), "util_pct": int(ut)}
    except Exception: pass
    mt, ma = 1, 1
    try:
        for l in Path("/proc/meminfo").read_text().splitlines():
            if l.startswith("MemTotal:"): mt = int(l.split()[1])
            elif l.startswith("MemAvailable:"): ma = int(l.split()[1])
    except Exception: pass
    return {"ram_pct": round((1 - ma / max(mt, 1)) * 100, 1), "load_1m": round(os.getloadavg()[0], 2), "gpu": gpu}

def check_auth(req: Request):
    if API_KEY and req.headers.get("x-jasper-key") != API_KEY: raise HTTPException(401, "Invalid key")

class ChatReq(BaseModel):
    message: str; mood: Optional[str] = None; web_search: bool = False
class MemoryReq(BaseModel):
    topic: str; content: str; kind: str = "lesson"
class MoodReq(BaseModel):
    mood: str
class TTSReq(BaseModel):
    text: str; lang: str = "ar"; voice: Optional[str] = None

@app.get("/api/status")
def get_status():
    ok = False
    try: ok = requests.get("http://127.0.0.1:11434/api/tags", timeout=1.5).ok
    except Exception: pass
    return {"ok": True, "version": "JASPER v3.3", "ollama": ok, "model": MODEL_NAME, "state": STATE, "system": sys_stats()}

@app.post("/api/mood")
async def set_mood(body: MoodReq, req: Request):
    check_auth(req); STATE["mood"] = body.mood; await broadcast({"type": "state", "state": STATE}); return {"mood": STATE["mood"]}

# ─── TTS: Egyptian Arabic Natural Voice via edge-tts ───────────────────────────
EGYPTIAN_VOICES = {
    "ar": "ar-EG-SanaNeural",       # سارة — صوت مصري طبيعي جداً
    "en": "en-GB-SoniaNeural",      # Sonia — British for English
}
@app.post("/api/tts")
async def tts_synthesize(body: TTSReq, req: Request):
    """Generate natural Egyptian Arabic speech as MP3 audio stream."""
    check_auth(req)
    voice = body.voice or EGYPTIAN_VOICES.get(body.lang, EGYPTIAN_VOICES["ar"])
    text = body.text[:2000]  # safety cap
    try:
        import edge_tts
        communicate = edge_tts.Communicate(text, voice, rate="+5%", pitch="+0Hz")
        # Stream the MP3 chunks directly
        async def audio_stream():
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    yield chunk["data"]
        return StreamingResponse(audio_stream(), media_type="audio/mpeg")
    except Exception as e:
        raise HTTPException(500, f"TTS failed: {str(e)}")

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
            web_ctx = "\n[Web]:\n" + "\n".join(f"- {r['title']}: {r['body'][:140]}" for r in DDGS().text(body.message, max_results=3))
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
            f.write(json.dumps({"ts": datetime.now().isoformat(), "user": body.message, "assistant": reply, "steps": len(steps)}, ensure_ascii=False) + "\n")
        STATE["reactor"] = "idle"
        push_feed("chat", body.message[:45])
        await broadcast({"type": "chat_done", "job_id": jid, "reply": reply, "steps": steps, "state": STATE})
    asyncio.create_task(runner())
    return {"ok": True, "job_id": jid}

@app.get("/api/memory")
def get_memory(): return {"facts": read_json(MEM_DIR / "facts.json", {}), "lessons": read_json(MEM_DIR / "lessons.json", [])[-30:], "recent_conversations": []}

@app.post("/api/memory")
def add_memory(body: MemoryReq, req: Request):
    check_auth(req); p = MEM_DIR / "lessons.json"; ls = read_json(p, []); ls.append({"topic": body.topic, "lesson": body.content, "ts": datetime.now().isoformat()}); p.write_text(json.dumps(ls, ensure_ascii=False, indent=2), encoding="utf-8"); return {"ok": True}

@app.get("/api/security")
def get_security(): return {"ok": True, "audit": read_json(LOG_DIR / "nightly_audit_latest.json", {}), "eval": read_json(LOG_DIR / "last_eval_report.json", {}), "api_protected": bool(API_KEY)}

@app.post("/api/security/run")
def run_security(req: Request):
    check_auth(req); r = subprocess.run([str(ROOT / ".venv/bin/python"), "-m", "pytest", "-q"], cwd=str(ROOT / "tests_security"), capture_output=True, text=True, timeout=45); return {"ok": r.returncode == 0, "output": (r.stdout + r.stderr)[-1200:]}

@app.get("/api/training")
def get_training():
    r_n = sum(1 for _ in open(LOG_DIR / "lora_train_ready.jsonl", encoding="utf-8")) if (LOG_DIR / "lora_train_ready.jsonl").exists() else 0
    v_n = sum(1 for _ in open(LOG_DIR / "verified_dataset.jsonl", encoding="utf-8")) if (LOG_DIR / "verified_dataset.jsonl").exists() else 0
    return {"training": STATE["training"], "last_report": read_json(LOG_DIR / "lora_training_report.json", {}), "ready_samples": r_n, "verified_samples": v_n}

@app.post("/api/training/curate")
def curate_training(req: Request):
    check_auth(req); convs = []
    p = MEM_DIR / "conversations.jsonl"
    if p.exists():
        for l in p.read_text(encoding="utf-8", errors="ignore").splitlines()[-15:]:
            try:
                d = json.loads(l)
                if d.get("user") and d.get("assistant"): convs.append({"text": f"<|im_start|>user\n{d['user']}<|im_end|>\n<|im_start|>assistant\n{d['assistant']}<|im_end|>"})
            except Exception: pass
    with open(LOG_DIR / "lora_train_ready.jsonl", "a", encoding="utf-8") as f:
        for c in convs: f.write(json.dumps(c, ensure_ascii=False) + "\n")
    return {"ok": True, "added": len(convs)}

@app.post("/api/training/start")
async def start_training(req: Request):
    check_auth(req)
    if STATE["training"]["running"]: return {"ok": False, "message": "Busy"}
    async def job():
        STATE["training"] = {"running": True, "stage": "qlora_training", "progress": 45}; await broadcast({"type": "state", "state": STATE})
        subprocess.run(["sudo", "-n", "systemctl", "stop", "ollama"], check=False)
        r = await asyncio.to_thread(subprocess.run, [str(ROOT / ".venv/bin/python"), str(ROOT / "jasper_core/train_qlora_native.py")], capture_output=True, text=True)
        subprocess.run(["sudo", "-n", "systemctl", "start", "ollama"], check=False)
        STATE["training"] = {"running": False, "stage": "done" if r.returncode == 0 else "error", "progress": 100, "log": (r.stdout + r.stderr)[-800:]}; await broadcast({"type": "state", "state": STATE})
    asyncio.create_task(job()); return {"ok": True, "message": "Started"}

@app.get("/api/logs")
def get_logs():
    p = MEM_DIR / "conversations.jsonl"
    return {"feed": STATE["feed"], "recent": p.read_text(encoding="utf-8", errors="ignore").splitlines()[-30:] if p.exists() else []}

# ─── Wake-up briefing + real workspace CAD models ─────────────────────────────
WORKSPACE = ROOT / "workspace"

def _git_last_commit():
    try:
        out = subprocess.check_output(
            ["git", "log", "-1", "--pretty=format:%h|%an|%ad|%s", "--date=short"],
            cwd=str(ROOT), text=True, timeout=5,
        ).strip()
        h, an, ad, s = out.split("|", 3)
        return {"hash": h, "author": an, "date": ad, "subject": s}
    except Exception:
        return None

def _workspace_models():
    out = []
    if not WORKSPACE.exists():
        return out
    for p in WORKSPACE.rglob("*"):
        if p.is_file() and p.suffix.lower() in (".stl", ".step", ".stp"):
            try:
                st = p.stat()
                out.append({
                    "relpath": str(p.relative_to(ROOT)),
                    "name": p.name,
                    "ext": p.suffix.lower(),
                    "size": st.st_size,
                    "mtime": int(st.st_mtime),
                    "is_stl": p.suffix.lower() == ".stl",
                })
            except Exception:
                pass
    out.sort(key=lambda x: x["mtime"], reverse=True)
    return out

@app.get("/api/briefing")
def get_briefing(req: Request):
    """L40S status + last git commit + last training — for the smart wake-up briefing."""
    check_auth(req)
    stats = sys_stats()
    return {
        "ok": True,
        "gpu": stats["gpu"],
        "ram_pct": stats.get("ram_pct"),
        "load_1m": stats.get("load_1m"),
        "last_commit": _git_last_commit(),
        "last_training": read_json(LOG_DIR / "lora_training_report.json", {}),
        "latest_model": _workspace_models()[0] if _workspace_models() else None,
    }

@app.get("/api/workspace/models")
def list_workspace_models(req: Request):
    """List every real .stl/.step model in workspace/ (newest first)."""
    check_auth(req)
    return {"ok": True, "models": _workspace_models()}

@app.get("/api/workspace/models/download")
def download_workspace_model(req: Request, path: str):
    """Serve a real CAD model binary. Path must stay inside workspace/ (no traversal)."""
    check_auth(req)
    safe = (path or "").replace("\\", "/")
    if ".." in safe or not safe.startswith("workspace/"):
        raise HTTPException(400, "Bad path")
    fp = (ROOT / safe).resolve()
    if not str(fp).startswith(str(WORKSPACE.resolve())) or not fp.is_file():
        raise HTTPException(404, "Not found")
    media = "model/stl" if fp.suffix.lower() == ".stl" else "application/octet-stream"
    return FileResponse(str(fp), media_type=media, filename=fp.name)

@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept(); CLIENTS.add(ws)
    try:
        await ws.send_json({"type": "init", "state": STATE, "system": sys_stats()})
        while True: await asyncio.sleep(2.5); await ws.send_json({"type": "telemetry", "state": STATE, "system": sys_stats()})
    except WebSocketDisconnect: CLIENTS.discard(ws)
