from pathlib import Path

p = Path("/home/ubuntu/jasper/jasper_core/server.py")
src = p.read_text(encoding="utf-8")

route_code = '''
# ─── British Voice Audition Route ───────────────────────────────────────────
@app.get("/audition")
def audition_british_ui():
    from fastapi.responses import HTMLResponse
    d = ROOT / "audition_british"
    files = sorted([f for f in d.glob("*") if f.is_file() and f.stat().st_size > 1000])
    cards = []
    labels = {
        "1_edge_ryan_reference.mp3": ("1. Edge-TTS Ryan (Current Cloud Baseline)", "British Oxford · Cloud Microsoft server (~800ms)"),
        "2_kokoro_bm_george_butler.wav": ("2. Kokoro — George (The Classic British Butler)", "Deep, aristocratic, calm Jarvis vibe · 100% LOCAL on L40S (~50ms)"),
        "3_kokoro_bm_lewis_oxford.wav": ("3. Kokoro — Lewis (Sophisticated Oxford)", "Clear, articulate, high-tech assistant · 100% LOCAL on L40S (~50ms)"),
        "4_kokoro_bm_daniel_tech.wav": ("4. Kokoro — Daniel (Modern British Tech)", "Punchy, modern British voice · 100% LOCAL on L40S (~50ms)"),
    }
    for f in files:
        title, sub = labels.get(f.name, (f.name, "Voice sample"))
        is_fast = "LOCAL" in sub
        badge = '<span style="background:#00ff8822;color:#00ff88;border:1px solid #00ff8855;border-radius:6px;padding:2px 8px;font-size:11px;font-weight:bold;">⚡ 50ms LOCAL L40S</span>' if is_fast else '<span style="background:#00d9ff22;color:#00d9ff;border:1px solid #00d9ff55;border-radius:6px;padding:2px 8px;font-size:11px;">☁️ CLOUD EDGE</span>'
        cards.append(f"""
        <div style="background:#0d1422; border:1px solid #1e3a5f; border-radius:14px; padding:18px; margin-bottom:16px;">
          <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
            <h3 style="margin:0; font-size:17px; color:#e5f4ff;">{title}</h3>
            {badge}
          </div>
          <p style="margin:0 0 12px; color:#94a3b8; font-size:13px;">{sub}</p>
          <audio controls preload="auto" style="width:100%; height:44px;" src="/audition/audio/{f.name}"></audio>
        </div>
        """)
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>J.A.R.V.I.S. — British Voice Audition</title>
    <style>
      body{{background:#06090f; color:#e5f4ff; font-family:system-ui,-apple-system,sans-serif; max-width:820px; margin:0 auto; padding:28px 16px;}}
      h1{{color:#00d9ff; text-align:center; font-family:monospace; margin-bottom:6px; letter-spacing:0.1em;}}
      p.sub{{text-align:center; color:#94a3b8; margin-bottom:28px; font-size:14px;}}
    </style></head><body>
      <h1>🎙️ J.A.R.V.I.S. VOICE AUDITION</h1>
      <p class="sub">Listen to each voice and tell me which one feels like the true JARVIS for your command center.</p>
      {''.join(cards)}
    </body></html>"""
    return HTMLResponse(html)

@app.get("/audition/audio/{filename}")
def audition_british_file(filename: str):
    from fastapi.responses import FileResponse
    safe = Path(filename).name
    target = ROOT / "audition_british" / safe
    if not target.is_file():
        raise HTTPException(404, "File not found")
    media = "audio/mpeg" if safe.endswith(".mp3") else "audio/wav"
    return FileResponse(str(target), media_type=media)
'''

if '@app.get("/audition")' not in src:
    marker = 'if __name__ == "__main__":'
    if marker in src:
        src = src.replace(marker, route_code + "\n\n" + marker, 1)
    else:
        src = src + "\n" + route_code
    p.write_text(src, encoding="utf-8")
    print("Added /audition route to server.py")
else:
    print("Audition route already exists.")
