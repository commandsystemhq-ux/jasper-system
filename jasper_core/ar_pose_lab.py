import os, re, json, time, shutil, asyncio, threading, subprocess
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
import uvicorn
import jasper_core.jasper_v3 as jv3

HTML_AR_FILE = f"{jv3.WORKSPACE}/ar_pose_studio.html"
_ar_server = None

def list_workspace_models() -> list:
    """يكتشف تلقائياً أي ملف 3D (.stl) في workspace لأي مشروع تصنعه مستقبلاً"""
    ws = os.path.realpath(jv3.WORKSPACE)
    models = []
    for root, dirs, files in os.walk(ws):
        dirs[:] = [d for d in dirs if d not in ("history", "__pycache__", ".git", "node_modules")]
        for fn in sorted(files):
            if fn.lower().endswith(".stl"):
                full = os.path.join(root, fn)
                rel = os.path.relpath(full, ws).replace("\\", "/")
                models.append({
                    "name": fn,
                    "path": rel,
                    "url": f"/api/ar/stl/{rel}",
                    "size_kb": round(os.path.getsize(full) / 1024.0, 1)
                })
    return models

def resolve_safe_stl(rel_path: str):
    ws = os.path.realpath(jv3.WORKSPACE)
    target = os.path.realpath(os.path.join(ws, rel_path))
    if not target.startswith(ws + os.sep) or not os.path.exists(target) or not target.lower().endswith(".stl"):
        return None
    return target

def launch_ar_pose(port: int = 8100):
    global _ar_server
    app = FastAPI()

    @app.get("/", response_class=HTMLResponse)
    def index():
        return open(HTML_AR_FILE, encoding="utf-8").read()

    @app.get("/api/ar/models")
    def api_models():
        return list_workspace_models()

    @app.get("/api/ar/stl/{rel_path:path}")
    def api_stl(rel_path: str):
        p = resolve_safe_stl(rel_path)
        return FileResponse(p, media_type="application/octet-stream") if p else JSONResponse({"error": "Not found"}, status_code=404)

    if _ar_server is not None:
        _ar_server.should_exit = True
        time.sleep(1.0)
    _ar_server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=lambda: asyncio.run(_ar_server.run()), daemon=True).start()
    time.sleep(1.2)

    if shutil.which("cloudflared") is None:
        subprocess.run("wget -q -O /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x /usr/local/bin/cloudflared", shell=True, check=True)
    subprocess.run("pkill -f cloudflared || true", shell=True)
    cf_log = open("/tmp/cloudflared_ar.log", "w")
    subprocess.Popen(["cloudflared", "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"], stdout=cf_log, stderr=cf_log)
    for _ in range(25):
        time.sleep(1)
        m = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", open("/tmp/cloudflared_ar.log", errors="ignore").read())
        if m:
            print(f"\n📱🦾 مختبر الـ AR والقياس العام على الجسم جاهز يا أستاذ يوسف:\n👉 {m.group(0)}")
            return m.group(0)
    print("⚠️ تعذر فتح رابط Cloudflare!")
