"""JASPER Command Center — FastAPI dashboard app."""

import json
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

MEMORY_DIR = Path("/kaggle/working/jasper/memory")
WORKSPACE = Path("/kaggle/working/jasper/workspace")

app = FastAPI(title="JASPER Command Center", version="1.0.0")


def _load_json(path: Path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def get_facts() -> dict:
    return _load_json(MEMORY_DIR / "facts.json", {})


def get_lessons() -> list:
    return _load_json(MEMORY_DIR / "lessons.json", [])


def get_workspace_files() -> list:
    """Top-level files in the workspace, excluding hidden dirs/files."""
    files = []
    if WORKSPACE.exists():
        for entry in sorted(WORKSPACE.iterdir()):
            if entry.name.startswith("."):
                continue
            if entry.is_file():
                files.append(
                    {
                        "name": entry.name,
                        "size_kb": round(entry.stat().st_size / 1024, 1),
                    }
                )
    return files


def _esc(value) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _render_lessons(lessons: list) -> str:
    if not lessons:
        return '<p class="text-slate-500 font-mono text-sm">No lessons recorded yet.</p>'
    items = []
    for i, lesson in enumerate(lessons, 1):
        topic = _esc(lesson.get("topic", "Untitled"))
        body = _esc(lesson.get("lesson", ""))
        date = _esc(lesson.get("date", "")[:10])
        items.append(
            f'''<div class="flex gap-4 p-4 border border-slate-800 rounded-lg bg-slate-900/40 hover:border-cyan-500/40 transition-colors">
                <div class="flex-shrink-0 w-8 h-8 rounded-md bg-cyan-500/10 border border-cyan-500/30 flex items-center justify-center font-mono text-cyan-400 text-sm">{i:02d}</div>
                <div>
                    <div class="flex items-center gap-3 flex-wrap">
                        <span class="text-cyan-300 font-semibold text-sm tracking-wide uppercase">{topic}</span>
                        <span class="font-mono text-xs text-slate-500">{date}</span>
                    </div>
                    <p class="text-slate-300 text-sm mt-1 leading-relaxed">{body}</p>
                </div>
            </div>'''
        )
    return "\n".join(items)


def _render_files(files: list) -> str:
    if not files:
        return '<p class="text-slate-500 font-mono text-sm">Workspace is empty.</p>'
    items = []
    for f in files:
        ext = f["name"].rsplit(".", 1)[-1].upper() if "." in f["name"] else "FILE"
        items.append(
            f'''<div class="flex items-center justify-between px-4 py-2.5 border-b border-slate-800/60 last:border-0 hover:bg-slate-800/30 transition-colors">
                <div class="flex items-center gap-3">
                    <span class="font-mono text-[10px] px-2 py-0.5 rounded bg-amber-500/10 border border-amber-500/30 text-amber-400">{ext}</span>
                    <span class="font-mono text-sm text-slate-200">{_esc(f["name"])}</span>
                </div>
                <span class="font-mono text-xs text-slate-500">{f["size_kb"]} KB</span>
            </div>'''
        )
    return "\n".join(items)


def _render_list_chips(values: list, color: str) -> str:
    if not values:
        return '<span class="text-slate-500 text-sm">—</span>'
    chips = [
        f'<span class="px-3 py-1 rounded-full text-xs font-mono border {color}">{_esc(v)}</span>'
        for v in values
    ]
    return " ".join(chips)


def build_html() -> str:
    facts = get_facts()
    lessons = get_lessons()
    files = get_workspace_files()
    tools = facts.get("preferred_tools", [])
    goals = facts.get("goals", [])
    rules = facts.get("rules", [])

    system_name = facts.get("system_name", "JASPER")
    owner = facts.get("creator", "Unknown")
    environment = facts.get("environment", "Unknown")
    repo = facts.get("github_repo", "#")

    return f"""<!DOCTYPE html>
<html lang="en" class="dark">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>JASPER Command Center</title>
<script src="https://cdn.tailwindcss.com"></script>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500;700&display=swap" rel="stylesheet">
<style>
  body {{ font-family: 'Inter', sans-serif; background-color: #05070d; }}
  .font-mono {{ font-family: 'JetBrains Mono', monospace; }}
  .grid-bg {{
    background-image:
      linear-gradient(rgba(34,211,238,0.04) 1px, transparent 1px),
      linear-gradient(90deg, rgba(34,211,238,0.04) 1px, transparent 1px);
    background-size: 42px 42px;
  }}
  .glow-line {{
    height: 2px;
    background: linear-gradient(90deg, transparent, #22d3ee 30%, #f59e0b 70%, transparent);
  }}
  .panel {{
    background: linear-gradient(180deg, rgba(15,23,42,0.75), rgba(8,12,24,0.9));
    border: 1px solid #1e2a45;
    border-radius: 0.75rem;
  }}
  .stat-card {{
    background: linear-gradient(180deg, rgba(15,23,42,0.8), rgba(8,12,24,0.95));
    border: 1px solid #1e2a45;
    border-radius: 0.75rem;
    position: relative;
    overflow: hidden;
  }}
  .stat-card::before {{
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 2px;
    background: linear-gradient(90deg, #22d3ee, transparent);
  }}
  .pulse-dot {{
    width: 8px; height: 8px; border-radius: 9999px;
    background: #22d3ee;
    box-shadow: 0 0 0 0 rgba(34,211,238,0.6);
    animation: pulse 2s infinite;
  }}
  @keyframes pulse {{
    0% {{ box-shadow: 0 0 0 0 rgba(34,211,238,0.6); }}
    70% {{ box-shadow: 0 0 0 8px rgba(34,211,238,0); }}
    100% {{ box-shadow: 0 0 0 0 rgba(34,211,238,0); }}
  }}
</style>
</head>
<body class="grid-bg min-h-screen text-slate-200 antialiased">

<!-- ============ HEADER ============ -->
<header class="border-b border-slate-800/80 bg-slate-950/60 backdrop-blur sticky top-0 z-10">
  <div class="max-w-6xl mx-auto px-6 py-5 flex items-center justify-between flex-wrap gap-4">
    <div class="flex items-center gap-4">
      <div class="w-12 h-12 rounded-lg border border-cyan-500/40 bg-cyan-500/10 flex items-center justify-center">
        <span class="font-mono font-bold text-cyan-400 text-lg">J</span>
      </div>
      <div>
        <h1 class="text-xl font-extrabold tracking-tight text-white">
          JASPER <span class="text-cyan-400 font-mono text-sm font-medium">// COMMAND CENTER</span>
        </h1>
        <p class="text-xs text-slate-400 font-mono mt-0.5">{_esc(system_name)}</p>
      </div>
    </div>
    <div class="flex items-center gap-4 flex-wrap">
      <div class="flex items-center gap-2 px-3 py-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10">
        <span class="pulse-dot"></span>
        <span class="text-xs font-mono text-emerald-400 uppercase tracking-wider">System Online</span>
      </div>
      <a href="{_esc(repo)}" target="_blank" class="px-3 py-1.5 rounded-md border border-slate-700 hover:border-cyan-500/50 text-xs font-mono text-slate-300 transition-colors">
        GitHub ↗
      </a>
    </div>
  </div>
  <div class="glow-line"></div>
</header>

<main class="max-w-6xl mx-auto px-6 py-10 space-y-8">

  <!-- ============ IDENTITY STRIP ============ -->
  <section class="grid grid-cols-1 md:grid-cols-3 gap-4">
    <div class="stat-card p-5">
      <p class="text-[10px] font-mono uppercase tracking-[0.2em] text-slate-500">Operator</p>
      <p class="text-lg font-bold text-white mt-1">{_esc(owner)}</p>
      <p class="text-xs text-slate-400 mt-1">Full system authority</p>
    </div>
    <div class="stat-card p-5">
      <p class="text-[10px] font-mono uppercase tracking-[0.2em] text-slate-500">Environment</p>
      <p class="text-lg font-bold text-white mt-1">{_esc(environment)}</p>
      <p class="text-xs text-slate-400 mt-1">Compute substrate</p>
    </div>
    <div class="stat-card p-5">
      <p class="text-[10px] font-mono uppercase tracking-[0.2em] text-slate-500">API Endpoint</p>
      <p class="text-lg font-bold text-cyan-300 mt-1 font-mono text-base">/api/status</p>
      <p class="text-xs text-slate-400 mt-1">Live JSON telemetry</p>
    </div>
  </section>

  <!-- ============ STATS ROW ============ -->
  <section class="grid grid-cols-2 md:grid-cols-4 gap-4">
    <div class="stat-card p-5 text-center">
      <p class="text-4xl font-extrabold font-mono text-cyan-400">{len(lessons)}</p>
      <p class="text-xs font-mono uppercase tracking-widest text-slate-400 mt-2">Lessons Learned</p>
    </div>
    <div class="stat-card p-5 text-center">
      <p class="text-4xl font-extrabold font-mono text-amber-400">{len(files)}</p>
      <p class="text-xs font-mono uppercase tracking-widest text-slate-400 mt-2">Workspace Files</p>
    </div>
    <div class="stat-card p-5 text-center">
      <p class="text-4xl font-extrabold font-mono text-cyan-400">{len(tools)}</p>
      <p class="text-xs font-mono uppercase tracking-widest text-slate-400 mt-2">Core Tools</p>
    </div>
    <div class="stat-card p-5 text-center">
      <p class="text-4xl font-extrabold font-mono text-amber-400">{len(goals)}</p>
      <p class="text-xs font-mono uppercase tracking-widest text-slate-400 mt-2">Active Goals</p>
    </div>
  </section>

  <!-- ============ LESSONS + FILES ============ -->
  <section class="grid grid-cols-1 lg:grid-cols-2 gap-6">
    <div class="panel">
      <div class="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
        <h2 class="text-sm font-bold uppercase tracking-[0.2em] text-cyan-300">▸ Lessons Database</h2>
        <span class="font-mono text-xs text-slate-500">{len(lessons)} record(s)</span>
      </div>
      <div class="p-4 space-y-3">
        {_render_lessons(lessons)}
      </div>
    </div>

    <div class="panel">
      <div class="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
        <h2 class="text-sm font-bold uppercase tracking-[0.2em] text-amber-300">▸ Workspace Files</h2>
        <span class="font-mono text-xs text-slate-500">{len(files)} file(s)</span>
      </div>
      <div class="p-2">
        {_render_files(files)}
      </div>
    </div>
  </section>

  <!-- ============ GOALS + RULES + TOOLS ============ -->
  <section class="grid grid-cols-1 lg:grid-cols-3 gap-6">
    <div class="panel p-5">
      <h2 class="text-sm font-bold uppercase tracking-[0.2em] text-cyan-300 mb-4">▸ Mission Goals</h2>
      <ul class="space-y-3">
        {''.join(f'<li class="flex gap-2 text-sm text-slate-300"><span class="text-cyan-400 font-mono">›</span>{_esc(g)}</li>' for g in goals) or '<li class="text-slate-500 text-sm">—</li>'}
      </ul>
    </div>
    <div class="panel p-5">
      <h2 class="text-sm font-bold uppercase tracking-[0.2em] text-amber-300 mb-4">▸ Operating Rules</h2>
      <ul class="space-y-3">
        {''.join(f'<li class="flex gap-2 text-sm text-slate-300"><span class="text-amber-400 font-mono">§</span>{_esc(r)}</li>' for r in rules) or '<li class="text-slate-500 text-sm">—</li>'}
      </ul>
    </div>
    <div class="panel p-5">
      <h2 class="text-sm font-bold uppercase tracking-[0.2em] text-cyan-300 mb-4">▸ Toolchain</h2>
      <div class="flex flex-wrap gap-2">
        {_render_list_chips(tools, "border-cyan-500/30 bg-cyan-500/10 text-cyan-300")}
      </div>
    </div>
  </section>

</main>

<!-- ============ FOOTER ============ -->
<footer class="border-t border-slate-800/80 mt-4">
  <div class="max-w-6xl mx-auto px-6 py-6 flex items-center justify-between flex-wrap gap-2">
    <p class="font-mono text-xs text-slate-500">JASPER v1.0 — Built by JASPER for {_esc(owner)}</p>
    <p class="font-mono text-xs text-slate-600">FastAPI · Tailwind CSS · Dark Engineering Mode</p>
  </div>
</footer>

</body>
</html>"""


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    """Main dashboard page."""
    return build_html()


@app.get("/api/status")
def api_status() -> JSONResponse:
    """Live system status as JSON."""
    facts = get_facts()
    lessons = get_lessons()
    files = get_workspace_files()
    return JSONResponse(
        {
            "status": "online",
            "system": facts.get("system_name", "JASPER"),
            "owner": facts.get("creator", "Unknown"),
            "environment": facts.get("environment", "Unknown"),
            "lessons_count": len(lessons),
            "files_count": len(files),
            "tools": facts.get("preferred_tools", []),
            "timestamp": datetime.now(UTC).isoformat(),
        }
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8088)
