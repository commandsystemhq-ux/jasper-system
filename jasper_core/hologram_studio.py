import os, re, json, time, shutil, base64, asyncio, threading, subprocess, requests
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse
import uvicorn
import jasper_core.jasper_v3 as jv3
import jasper_core.voice_engine as jvoice
import jasper_core.cad_assembly as jcad
import jasper_core.ar_pose_lab as jar

ASM_DIR = jcad.ASM_DIR
HTML_FILE = f"{jv3.WORKSPACE}/hologram_studio.html"
_server = None

def launch_studio(port: int = 8099):
    global _server
    jv3.ensure_jasper_server()
    if not os.path.exists(jcad.STATE_FILE):
        jcad.build_parametric_assembly(note="Initial baseline design")

    print("🔥 تسخين مخ JASPER في الكارتين...")
    requests.post("http://127.0.0.1:11434/api/chat", json={
        "model": "jasper-brain", "messages": [{"role": "user", "content": "OK"}],
        "think": False, "stream": False, "keep_alive": -1, "options": {"num_ctx": 4096, "num_predict": 10}
    }, timeout=180)
    jvoice.get_tts()
    jvoice.get_ear()

    app = FastAPI()

    @app.get("/", response_class=HTMLResponse)
    def index():
        st = json.load(open(jcad.STATE_FILE, encoding="utf-8"))
        return open(HTML_FILE, encoding="utf-8").read().replace("__STATE_JSON__", json.dumps(st, ensure_ascii=False))

    @app.get("/api/part/{part_name}")
    def get_part_stl(part_name: str):
        p = os.path.join(ASM_DIR, os.path.basename(part_name))
        return FileResponse(p, media_type="application/octet-stream") if os.path.exists(p) else JSONResponse({"error": "404"}, status_code=404)

    @app.get("/api/blueprint.png")
    def get_blueprint():
        bp = f"{ASM_DIR}/blueprint_2d.png"
        return FileResponse(bp, media_type="image/png") if os.path.exists(bp) else JSONResponse({"error": "404"}, status_code=404)

    @app.get("/ar", response_class=HTMLResponse)
    def ar_page():
        return open(jar.HTML_AR_FILE, encoding="utf-8").read()

    @app.get("/api/ar/models")
    def ar_models():
        return jar.list_workspace_models()

    @app.get("/api/ar/stl/{rel_path:path}")
    def ar_stl(rel_path: str):
        p = jar.resolve_safe_stl(rel_path)
        return FileResponse(p, media_type="application/octet-stream") if p else JSONResponse({"error": "404"}, status_code=404)

    @app.get("/api/versions")
    def api_versions():
        return jcad.list_cad_versions()

    @app.post("/api/restore/{version}")
    def api_restore(version: str):
        return jcad.restore_cad_version(version)

    @app.post("/api/voice")
    def handle_voice(audio: UploadFile = File(...), selected_part: str = Form("")):
        try:
            tmp_in = "/tmp/youssef_live_mic.webm"
            open(tmp_in, "wb").write(audio.file.read())
            transcript = jvoice.listen_audio(tmp_in) or "(لم أسمع صوتاً واضحاً)"
            print(f"👂 [سمع أستاذ يوسف | يشاور على: {selected_part or 'لا شيء'}]: {transcript}")

            cur_state = json.load(open(jcad.STATE_FILE, encoding="utf-8"))
            sys_prompt = (
                "أنت جاسبر، المساعد الهندسي لـ أستاذ يوسف في ورشة CAD 3D. دايماً ناديه 'أستاذ يوسف'. "
                f"القطعة اللي بيشاور عليها بصباعه دلوقتي: '{selected_part}'. "
                f"المقاسات الحالية (mm): {json.dumps(cur_state['params'])}. "
                "لو طلب تعديل هندسي (مثلاً: خلي القاعدة 10 مل، كبر الضلع، زود سمك الجدار)، استخدم action='update_cad' وحط المقاسات المعدلة في cad_changes. "
                "لو طلب تراجع لنسخة قديمة استخدم action='restore_prev'. "
                "رد بجملة مصري طبيعي من غير رموز. رجع JSON فقط:\n"
                '{"action": "paint|explode|assemble|hide_part|show_all|xray|stress|pyramid|blueprint|update_cad|restore_prev|wireframe|rotate|stop|none", '
                '"color": "gold|crimson|silver|cyan|", '
                '"target": "base_plate|vertical_wall|gusset_rib|motor_core|bolts_m4|", '
                '"cad_changes": {}, "reply": "..."}'
            )
            r = requests.post("http://127.0.0.1:11434/api/chat", json={
                "model": "jasper-brain",
                "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": transcript}],
                "think": False, "stream": False, "keep_alive": -1, "format": "json",
                "options": {"num_ctx": 4096, "num_predict": 220}
            }, timeout=180)
            parsed = json.loads(r.json()["message"]["content"])
            action = parsed.get("action", "none")
            new_state = None

            if action == "update_cad" and parsed.get("cad_changes"):
                merged = {**cur_state["params"], **parsed["cad_changes"]}
                new_state = jcad.build_parametric_assembly(merged, note=f"Voice: {transcript[:40]}")
            elif action == "restore_prev":
                new_state = jcad.restore_cad_version("prev")

            reply = parsed.get("reply", "تحت أمرك يا أستاذ يوسف.")
            wav_path = "/tmp/jasper_live_reply.wav"
            jvoice.speak_egyptian(reply, wav_path, speaker="Mohammed")
            return {
                "transcript": transcript, "action": action,
                "color": parsed.get("color", ""), "target": parsed.get("target") or selected_part,
                "new_state": new_state, "reply": reply,
                "audio_b64": base64.b64encode(open(wav_path, "rb").read()).decode("utf-8")
            }
        except Exception as e:
            return {"error": str(e)}

    if _server is not None:
        _server.should_exit = True
        time.sleep(1.2)
    _server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=lambda: asyncio.run(_server.run()), daemon=True).start()
    time.sleep(1.5)

    if shutil.which("cloudflared") is None:
        subprocess.run("wget -q -O /usr/local/bin/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 && chmod +x /usr/local/bin/cloudflared", shell=True, check=True)
    subprocess.run("pkill -f cloudflared || true", shell=True)
    cf_log = open("/tmp/cloudflared.log", "w")
    subprocess.Popen(["cloudflared", "tunnel", "--url", f"http://127.0.0.1:{port}", "--no-autoupdate"], stdout=cf_log, stderr=cf_log)
    for _ in range(25):
        time.sleep(1)
        m = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", open("/tmp/cloudflared.log", errors="ignore").read())
        if m:
            print(f"\n🚀🔥 ورشة الهولوجرام v3.0 (الهرم + الأشعة + CAD الحي + الزمن) جاهزة:\n👉 {m.group(0)}")
            return m.group(0)
    print("⚠️ تعذر فتح رابط Cloudflare!")
