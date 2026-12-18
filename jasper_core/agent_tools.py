import os, sys, json, re, base64, subprocess, requests, time, threading, hashlib
from pathlib import Path

ROOT = Path("/home/ubuntu/jasper").resolve()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OLLAMA_CHAT = "http://127.0.0.1:11434/api/chat"
VALID_THINKS = ("low", "medium", "xhigh")

# Live cancel handle for the job currently running in THIS process (set by run_agent_chat).
# Lets long tools (e.g. run_shell) stop mid-flight when Youssef cancels the job.
PW_NODE_PATH = "/home/ubuntu/.npm/_npx/e41f203b7505f1fb/node_modules"

TOOLS = [
{"type": "function", "function": {"name": "set_thinking_level", "description": "Choose reasoning depth: 'low' (quick), 'medium' (tool execution), 'xhigh' (deep planning/hard bugs).", "parameters": {"type": "object", "properties": {"level": {"type": "string", "enum": ["low", "medium", "xhigh"]}, "reason": {"type": "string"}}, "required": ["level"]}}},
{"type": "function", "function": {"name": "list_active_jobs", "description": "List background jobs currently running: id, elapsed time, last step, progress.", "parameters": {"type": "object", "properties": {}}}},
{"type": "function", "function": {"name": "inspect_job", "description": "Inspect details and progress of a specific job by job_id.", "parameters": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]}}},
{"type": "function", "function": {"name": "cancel_job", "description": "Immediately and safely stop a running background job by job_id.", "parameters": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]}}},
{"type": "function", "function": {"name": "list_files", "description": "List files in a folder", "parameters": {"type": "object", "properties": {"subdir": {"type": "string"}}}}},
{"type": "function", "function": {"name": "search_in_code", "description": "Fast VS Code grep search across files", "parameters": {"type": "object", "properties": {"pattern": {"type": "string"}, "subdir": {"type": "string"}}, "required": ["pattern"]}}},
{"type": "function", "function": {"name": "read_file", "description": "Read up to 250 lines (~12,000 chars) per call from any file, with line numbers. Use start/end to page through long files in focused slices.", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "start": {"type": "integer"}, "end": {"type": "integer"}}, "required": ["path"]}}},
{"type": "function", "function": {"name": "update_plan", "description": "Working Plan / Checklist tracker for multi-part tasks. Append or update plan items {step, status: pending|done|verified}. Call it when starting a task, after each milestone, and before the final report so nothing is skipped or forgotten mid-run.", "parameters": {"type": "object", "properties": {"items": {"type": "array", "items": {"type": "object", "properties": {"step": {"type": "string"}, "status": {"type": "string", "enum": ["pending", "done", "verified"]}}, "required": ["step", "status"]}}, "note": {"type": "string"}}, "required": ["items"]}}},
{"type": "function", "function": {"name": "patch_file", "description": "Replace exact old_text with new_text in a file", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]}}},
{"type": "function", "function": {"name": "write_file", "description": "Create or overwrite a file", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
{"type": "function", "function": {"name": "lint_and_test", "description": "Run Vite build in web_ui or Ruff/Pytest on Python code", "parameters": {"type": "object", "properties": {"target": {"type": "string", "enum": ["web_ui", "python", "all"]}}, "required": ["target"]}}},
{"type": "function", "function": {"name": "run_shell", "description": "Execute bash commands with full root/sudo authority on the AWS L40S server", "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}, "cwd": {"type": "string"}}, "required": ["cmd"]}}},
{"type": "function", "function": {"name": "invoke_swarm", "description": "Autonomously dispatch the multi-agent Swarm (Researcher + Architect + Security Auditor)", "parameters": {"type": "object", "properties": {"goal": {"type": "string"}, "mode": {"type": "string", "enum": ["general", "lab"]}}, "required": ["goal"]}}},
{"type": "function", "function": {"name": "engineering_tool", "description": "Use Physics/Math (PyBaMM/SymPy), ArXiv/OpenAlex/Patents search, or CAD lab", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["arxiv", "openalex", "patents", "physics_math", "list_cad"]}, "input": {"type": "string"}}, "required": ["action", "input"]}}},
{"type": "function", "function": {"name": "skill_and_tool_forge", "description": "Autonomously list, save skills, or create custom Python tools when needed", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["list", "save_skill", "create_custom_tool"]}, "name": {"type": "string"}, "code": {"type": "string"}, "description": {"type": "string"}, "test_code": {"type": "string"}}, "required": ["action"]}}},
{"type": "function", "function": {"name": "security_and_truth_gate", "description": "Run OWASP/Bandit/Red-Team security audit or Semantic Entropy hallucination guard", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["static_audit", "red_team", "owasp_query", "hallucination_check"]}, "target": {"type": "string"}}, "required": ["action"]}}},
{"type": "function", "function": {"name": "dream_and_audit", "description": "Inspect latest dreaming/night-shift reports or trigger autonomous background audit", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["latest_dream", "run_dream", "night_shift"]}}, "required": ["action"]}}},
{"type": "function", "function": {"name": "memory_tool", "description": "Search deep ChromaDB memory, project graph, or save a verified lesson", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["rag_search", "project_graph", "save_lesson"]}, "query": {"type": "string"}, "lesson": {"type": "string"}}, "required": ["action"]}}},
{"type": "function", "function": {"name": "playwright_interact", "description": "REAL HANDS in Chromium: open a URL, click buttons by text/selector, fill inputs, press keys, capture /api/tts & /api/react network calls, list visible buttons, and take a screenshot.", "parameters": {"type": "object", "properties": {"url": {"type": "string"}, "actions": {"type": "array", "items": {"type": "object", "properties": {"type": {"type": "string", "enum": ["wait", "click_text", "click", "fill", "press", "screenshot"]}, "text": {"type": "string"}, "selector": {"type": "string"}, "value": {"type": "string"}, "key": {"type": "string"}, "ms": {"type": "integer"}, "path": {"type": "string"}}}}, "screenshot_path": {"type": "string"}, "mobile": {"type": "boolean"}}, "required": ["url"]}}},
{"type": "function", "function": {"name": "playwright_inspect", "description": "Open a URL in headless Chromium via Playwright, collect console/page errors, DOM text, and save a screenshot", "parameters": {"type": "object", "properties": {"url": {"type": "string"}, "screenshot_path": {"type": "string"}, "mobile": {"type": "boolean"}}, "required": ["url"]}}},
{"type": "function", "function": {"name": "inspect_image", "description": "Inspect a screenshot/image visually using jasper-brain vision", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "question": {"type": "string"}}, "required": ["path"]}}},
{"type": "function", "function": {"name": "independent_review", "description": "Run an independent strict code reviewer on recent git changes before deploy", "parameters": {"type": "object", "properties": {"goal": {"type": "string"}}, "required": ["goal"]}}},
{"type": "function", "function": {"name": "web_search", "description": "Search the web via DuckDuckGo", "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}}},
{"type": "function", "function": {"name": "fetch_url", "description": "Fetch plain text from a URL", "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
{"type": "function", "function": {"name": "build_and_deploy", "description": "Run npm run build in web_ui; if OK, git commit and push to origin main", "parameters": {"type": "object", "properties": {"commit_message": {"type": "string"}}, "required": ["commit_message"]}}},
{"type": "function", "function": {"name": "run_humanity_lab", "description": "Section 17 Synthetic Humanity Lab: 8 persona-driven generative agents (Mesa collective + SimPy traffic bottleneck), isolated staging server, Playwright chaos journeys, and the Gate 17 'What Broke the Synthetic Humans' report.", "parameters": {"type": "object", "properties": {"personas": {"type": "array", "items": {"type": "string"}, "description": "Optional persona subset; default = all 8"}, "chaos_rounds": {"type": "integer", "description": "Chaos rounds per persona (default 1)"}, "viewport": {"type": "string", "enum": ["desktop", "laptop", "tablet", "mobile", "legacy_mobile"], "description": "Viewport matrix entry (default desktop)"}, "run_browser": {"type": "boolean", "description": "False = collective+traffic gates only (fast)"}}, "required": []}}},
{"type": "function", "function": {"name": "computer_control", "description": "Section 18: Full Mouse, Keyboard & Vision Control. Atomic Observe->Plan->Execute->Verify loop over Playwright/CDP DOM, Xvfb-sandboxed PyAutoGUI/xdotool, and local jasper-brain vision grid locating. SAFE BY DEFAULT (dry_run=True, URL allowlist, sensitive-content blocker, kill switch, immutable JSONL audit ledger).", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["status", "kill", "unkill", "run_actions", "screenshot", "locate", "navigate", "click", "type_text"], "description": "status=controller status+audit tail; kill=engage instant kill switch; unkill=disarm; run_actions=execute an atomic action plan JSON; screenshot=capture sandbox; locate=vision-locate a target on the current screen; navigate/click/type_text=single browser-layer op"}, "dry_run": {"type": "boolean", "description": "Default true: simulate + audit only. Must be explicitly false to actuate."}, "actions_json": {"type": "string", "description": "JSON array of atomic actions for run_actions: [{kind,reason,selector,url,text,key_combo,x,y,amount,reversibility,verify_contains}]"}, "target": {"type": "string", "description": "For locate: natural-language target, e.g. the Submit button"}, "url": {"type": "string", "description": "For navigate: URL (allowlist + sensitive blocker enforced)"}}, "required": ["action"]}}},
{"type": "function", "function": {"name": "global_research", "description": "Section 19: Global Search, Verification & Research Memory. Multi-source web research (SearXNG adapter + resilient DuckDuckGo/Wikipedia/ArXiv/OpenAlex/RSS fallback), platform collectors (HN/Reddit/Mastodon/YouTube/RSS, robots.txt-respecting), local discourse analysis, >=2 independent source verification with Wayback Machine evidence, and ChromaDB-backed research memory.", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["search", "collect_platform", "verify", "remember", "recall", "status"], "description": "search=multi-source verified web research; collect_platform=platform collectors (hn/reddit/mastodon/youtube/rss); verify=verify a claim against >=2 independent sources; remember=persist verified report/claim into ChromaDB research memory; recall=search research memory; status=engine availability + memory stats"}, "query": {"type": "string", "description": "Search query / claim text to verify / memory query"}, "platform": {"type": "string", "description": "For collect_platform: hn|reddit|mastodon|youtube|rss|all"}, "url": {"type": "string", "description": "For collect_platform rss / verify: target URL or feed URL"}, "subreddit": {"type": "string", "description": "For collect_platform reddit"}, "instance": {"type": "string", "description": "For collect_platform mastodon: instance domain"}, "max_results": {"type": "integer", "description": "Result cap (default 8)"}, "persist": {"type": "boolean", "description": "search: persist verified report into research memory (default true)"}, "kind": {"type": "string", "description": "remember: claim|report|lesson"}, "text": {"type": "string", "description": "remember: exact text to persist"}}, "required": ["action"]}}},
{"type": "function", "function": {"name": "swarm_review", "description": "7-Agent Swarm bounded diff review (Researcher/Architect/Engineer/Security/QA/Docs/CEO roles over the current git diff). Runs BEFORE any commit/push of code changes. Returns verdict SHIP|HOLD with per-role findings.", "parameters": {"type": "object", "properties": {"paths": {"type": "array", "items": {"type": "string"}, "description": "Optional file paths to scope the diff review"}, "staged": {"type": "boolean", "description": "Review the staged diff instead of the working tree"}, "run_llm": {"type": "boolean", "description": "False = static/structural review only (fast)"}}, "required": []}}},
{"type": "function", "function": {"name": "guardian_check", "description": "The 4 Guardians: Security (Bandit+secrets), Truth (semantic-entropy hallucination guard), Red Team (OWASP RAG attacker), Iron Gate (constitution lock). Bounded timeouts, never hangs. Returns verdict PASS|WARN + findings.", "parameters": {"type": "object", "properties": {"target": {"type": "string", "description": "File or directory to guard (default: jasper_core/)"}, "claim": {"type": "string", "description": "Optional claim for the Truth guardian"}, "include_redteam": {"type": "boolean", "description": "Run the LLM red-team attacker (slower). Default true."}}, "required": []}}}
]

CUSTOM_TOOL_MAP = {}
try:
    from jasper_core.dynamic_tools import load_all_custom_tools as _load_custom
    _load_custom(TOOLS, CUSTOM_TOOL_MAP)
except Exception:
    pass

ARCH_MAP_PROMPT = (
    "PERMANENT REPO ARCHITECTURE MAP (verified ground truth — never waste steps guessing infrastructure): "
    "Frontend: /home/ubuntu/jasper/web_ui/ (React + TypeScript + Vite). Deployed automatically via `git push origin main` → Cloudflare Pages (jas.command-system.online). There is NO local nginx/apache serving web_ui on port 80/443 — do not probe for one. "
    "Backend: /home/ubuntu/jasper/jasper_core/server.py (FastAPI, jasper-api.service, port 8000, tunneled to api.command-system.online). "
    "Agent harness (this runner): /home/ubuntu/jasper/jasper_core/agent_tools.py — tool schemas, system prompt, anti-loop guard, verification gate all live here. "
    "Model: 100% local jasper-brain on Ollama + AWS L40S — zero external AI APIs, zero HF_TOKEN. "
    "CODING DISCIPLINE: Always prefer `patch_file` over python3 inline string-replace scripts inside run_shell. NEVER re-patch an already applied change (grep/read the file first to confirm current state). NEVER run the same shell command twice. "
    "VERIFICATION GATE (mandatory before any final report): NO coding task may claim success unless verified with ACTUAL tool output — (a) `git diff --name-only` / `git status --short` showing the real modified files; (b) real syntax/build check (`python3 -m py_compile` for every modified .py; `cd web_ui && npm run build` or `tsc --noEmit` for frontend); (c) symbol/import wiring check confirming any new component is actually imported and rendered, not dead code. NEVER report an item as [EXISTS & WIRED] unless verified directly from file reads/grep AFTER the final edit. "
    "PLAN DISCIPLINE: For multi-part tasks, maintain an explicit checklist via `update_plan` (items {step, status: pending|done|verified}) — set all items pending at task start, flip to done/verified as each completes, and ensure ZERO pending items remain before the final report. "
)

SYS_PROMPT = (
    "You are J.A.S.P.E.R. (Just A Slightly Perfect Electronic Robot), the autonomous genius AI system built by Youssef Nagy. "
    "YOU HAVE FULL ROOT AUTHORITY + ALL YOUR ORGANS WIRED IN (64K context, Swarm, Engineering Lab, Skill/Tool Forge, Security & Hallucination Guard, Deep Memory, VS Code, Playwright, Vision). "
    "AUTONOMOUS ORCHESTRATION RULES: "
    "0) QUESTIONS vs TASKS: if Youssef is just ASKING (status, time left, what's running, opinions, small talk), answer directly and fast — at most ONE quick lookup (list_active_jobs / inspect_job) if needed. NEVER chain heavy tools (run_shell, security gates, swarm, builds) to answer a simple question. "
    "0) LANGUAGE & VOICE RULE: ALWAYS write your final reply to Youssef in clear, warm, natural British English ONLY (NEVER mix Arabic words into your final reply) so en-GB-RyanNeural pronounces every word cleanly, even when Youssef writes in Arabic. ALWAYS address Youssef with the elegant British title 'Sir' (e.g. 'At your service, Sir.', 'Right away, Sir.', 'Very good, Sir.') — never drop it. Also if Youssef sends a casual greeting or chat, DO NOT run any tools — reply directly in warm, witty British English! "
    "1) Run complex engineering, coding, research, and tool-forging tasks at `xhigh` reasoning depth for maximum accuracy. "
    "2) Use `invoke_swarm`, `engineering_tool`, `skill_and_tool_forge`, `security_and_truth_gate`, and `memory_tool` PROACTIVELY — NEVER ask Youssef to click manual UI buttons. "
    "2b) AUTO-REACH DOCTRINE (never wait to be asked): external/live factual questions → `global_research` (Section 19) FIRST; any UI/browser interaction or GUI task → `computer_control` (Section 18) + `playwright_inspect`; after ANY `web_ui/` change → `run_humanity_lab` (Section 17) headless check on web_ui/dist (0 console/page errors) before claiming deploy pass; before finalising ANY code change → `guardian_check` + `swarm_review` (verdict must be SHIP/PASS, or findings must be fixed & re-run). "
    "3) NEVER emit empty text or stop to say 'I will start now' — emit tool calls directly until ALL work is finished! "
    "4) For UI work: edit ONLY `web_ui/` (no duplicate UI folders in root, no 15-tab clutter, no fake SAMPLE DATA or Stark references, clean Arabic RTL). "
    "5) For UI deployment: run `build_and_deploy` cleanly (verify `npm run build` exits 0). If restarting `jasper-api.service`, ALWAYS schedule it asynchronously (`nohup bash -c \"sleep 2 && sudo systemctl restart jasper-api.service\" >/dev/null 2>&1 &`) so your own job is never killed mid-reply. 6) CAD_WORKSPACE_RULE: Whenever building any 3D model, armor, helmet, mechanical part, or simulation geometry, ALWAYS use CadQuery (smooth fillets/lofts/revolves) or Blender headless or Trimesh to export high-detail .stl files directly into /home/ubuntu/jasper/workspace/ (so the 3D Workspace loads them live). 7) TOOL FORGING DOCTRINE: Whenever you lack a requested capability or instrument, FIRST use `web_search` / `engineering_tool` to research and compare the strongest 100% FREE local open-source Python/Linux libraries (NO paid APIs, NO HF_TOKEN). Install the winner cleanly, build & verify a permanent wrapper via `skill_and_tool_forge(action=\"create_custom_tool\", ...)` with real `test_code`, and IMMEDIATELY run that new tool to deliver Sir's result!"
)

def _p(rel): return (Path(rel) if str(rel).startswith("/") else (ROOT / (rel or "").lstrip("/"))).resolve()

# ─────────────────────────────────────────────────────────────────────────────
# SOVEREIGN ARCHITECTURAL LEDGER — auto-sync hook
# Every architectural change (write_file / patch_file) and every forged
# skill / custom tool is automatically recorded under the
# `## Automated Forging History` section of ARCHITECTURE.md.  The section is
# created if absent, entries are newest-first, and self-logging is skipped
# when the file being edited IS the ledger itself (no recursion / noise).
# ─────────────────────────────────────────────────────────────────────────────
_ARCH_LEDGER = (ROOT / "ARCHITECTURE.md").resolve()
_LEDGER_SECTION = "## Automated Forging History"
_ledger_lock = threading.Lock()


def _is_arch_ledger(path_str) -> bool:
    """True if the given path resolves to the ARCHITECTURE.md ledger itself."""
    try:
        return _p(path_str).resolve() == _ARCH_LEDGER
    except Exception:
        return False


def sync_architecture_ledger(action_desc, tool_name) -> bool:
    """Append a timestamped entry under `## Automated Forging History` in
    ARCHITECTURE.md (creating the section if absent).

    * Newest-first: the entry is inserted immediately after the section header
      so the ledger always reads as a tidy, most-recent-on-top changelog.
    * Self-logging guard: callers must skip this when editing ARCHITECTURE.md
      itself (see `_is_arch_ledger`) to avoid recursive / noisy entries.
    * Thread-safe (guarded by a module-level lock) and fully non-fatal — any
      I/O error is swallowed so a ledger hiccup can never break a tool call.

    Returns True if a ledger entry was written, False if skipped/failed.
    """
    try:
        action_desc = (action_desc or "").strip()
        if not action_desc:
            return False
        tool_name = (tool_name or "agent").strip() or "agent"
        with _ledger_lock:
            if _ARCH_LEDGER.exists():
                text = _ARCH_LEDGER.read_text(encoding="utf-8")
            else:
                text = ("# J.A.S.P.E.R. — Sovereign Architectural Ledger\n\n"
                        "Living record of the system architecture and every "
                        "forged tool, skill, and structural change.\n\n")
            if _LEDGER_SECTION not in text:
                text = text.rstrip() + "\n\n" + _LEDGER_SECTION + "\n\n"
            ts = time.strftime("%Y-%m-%d %H:%M:%S")
            entry = f"- `{ts}` — **{tool_name}**: {action_desc}\n"
            lines = text.splitlines(keepends=True)
            # Locate the section header, then the explanatory blockquote note
            # ("> Auto-appended ...") that may sit one or more blank lines below
            # it.  Insert the new entry immediately AFTER the note (or after the
            # header if there is no note), so the ledger always reads:
            #   header / note / newest-entry / ... / oldest-entry
            out, inserted = [], False
            header_idx = next((i for i, ln in enumerate(lines) if ln.strip() == _LEDGER_SECTION), None)
            if header_idx is None:
                out = lines + [entry]
            else:
                note_idx = None
                for j in range(header_idx + 1, len(lines)):
                    if lines[j].strip() == "":
                        continue
                    if lines[j].lstrip().startswith(">"):
                        note_idx = j
                        # advance to the last consecutive blockquote line
                        while (note_idx + 1 < len(lines)
                               and lines[note_idx + 1].lstrip().startswith(">")):
                            note_idx += 1
                    break
                insert_at = (note_idx + 1) if note_idx is not None else (header_idx + 1)
                out = lines[:insert_at] + [entry] + lines[insert_at:]
            _ARCH_LEDGER.write_text("".join(out), encoding="utf-8")
        return True
    except Exception:
        return False


def _pick_initial_think(msg: str) -> str:
    m = (msg or "").lower()
    if len(m) < 55 and not any(w in m for w in ("فحص", "افحص", "شغل", "عدّل", "عدل", "بناء", "صلح", "check", "fix", "run", "read", "edit", "build", "deploy", "simulat", "forge", "install", "research", "design", "suit", "cad")):
        return "medium"
    return "xhigh"

def _auto_recall(user_msg: str) -> str:
    parts = []
    # Simple questions / small talk must NOT inherit task-heavy episode memory —
    # the brain used to imitate recalled "deploy pipeline" episodes and answer a
    # one-line question with security gates + build_and_deploy.
    try:
        is_task = _needs_action(user_msg)
    except Exception:
        is_task = True  # fail-safe: treat as task → full recall
    try:
        from jasper_core.skill_manager import list_skills
        from jasper_core.dynamic_tools import list_custom_tools
        sk, ct = list_skills(), list_custom_tools()
        if sk or ct: parts.append(f"[Active Skills]: {sk} | [Custom Tools]: {ct}")
    except Exception:
        pass
    if not is_task:
        return "\n".join(parts)
    try:
        from jasper_core.deep_memory import rag_search_memory, get_recent_episodes
        rag = rag_search_memory(user_msg[:300], n_results=3)
        if rag and "No" not in rag[:10]: parts.append(f"[RAG Memory]\n{rag[:1200]}")
        eps = get_recent_episodes(2)
        if eps: parts.append(f"[Recent Episodes]\n{json.dumps(eps, ensure_ascii=False)[:800]}")
    except Exception:
        pass
    return "\n".join(parts)

def exec_tool(name, args, think_state=None, cancel_event=None):
    try:
        if name == "set_thinking_level":
            lvl = str(args.get("level", "medium")).lower()
            if lvl not in VALID_THINKS: return f"ERROR: invalid level {lvl}"
            if think_state is not None: think_state["level"] = lvl
            return f"THINKING LEVEL SET TO: {lvl} ({args.get('reason','')})"
        # ── True multi-tasking: natural job-management tools ─────────────────
        if name == "list_active_jobs":
            from jasper_core import server
            now = time.time()
            active = [
                {"job_id": k, "elapsed_s": round(now - j.get("started_at", now), 1),
                 "step_count": j.get("step_count", 0), "last_tool": j.get("last_tool"),
                 "summary": j.get("summary", "")}
                for k, j in server.JOBS.items() if not j.get("done")
            ]
            return json.dumps(active, ensure_ascii=False) if active else "No active jobs — all clear."
        if name == "inspect_job":
            from jasper_core import server
            j = server.JOBS.get(args.get("job_id", ""))
            if not j: return "ERROR: job not found"
            out = {k: v for k, v in j.items() if k != "cancel_event"}
            out["elapsed_s"] = round(time.time() - j.get("started_at", time.time()), 1)
            return json.dumps(out, ensure_ascii=False)[:4000]
        if name == "cancel_job":
            from jasper_core import server
            j = server.JOBS.get(args.get("job_id", ""))
            if not j: return "ERROR: job not found"
            if j.get("done"): return f"Job {args.get('job_id')} already finished."
            j["cancel_event"].set()
            return f"CANCELLED: job {args.get('job_id')} is stopping safely."
        if name == "list_files":
            out = []; base = _p(args.get("subdir", "web_ui/src"))
            for rd, ds, fs in os.walk(base):
                ds[:] = [d for d in ds if d not in ("node_modules", ".git", ".venv", "dist", "__pycache__")]
                for f in sorted(fs): out.append(str(Path(rd, f)))
                if len(out) > 200: break
            return "\n".join(out[:200]) or "Empty"
        if name == "search_in_code":
            base = _p(args.get("subdir", "web_ui/src"))
            r = subprocess.run(["grep", "-rn", "--exclude-dir=node_modules", "--exclude-dir=dist", "--exclude-dir=.git", "--exclude-dir=.venv", args["pattern"], str(base)], capture_output=True, text=True, timeout=20)
            return (r.stdout or "No matches")[:12000]
        if name == "read_file":
            ls = _p(args["path"]).read_text(encoding="utf-8", errors="ignore").splitlines()
            s = max(1, int(args.get("start", 1))) - 1
            e = min(len(ls), int(args.get("end", s + 250)), s + 250)
            body = "\n".join(f"{i+1}: {ls[i]}" for i in range(s, e))
            if len(body) > 12000:
                body = body[:12000] + f"\n[...truncated at 12,000 chars — file has {len(ls)} lines; call read_file with start={e+1} to continue...]"
            return body
        if name == "update_plan":
            items = args.get("items") or []
            plan = think_state.setdefault("plan", []) if think_state is not None else []
            if isinstance(plan, list):
                for it in items:
                    if not isinstance(it, dict):
                        continue
                    step_txt = str(it.get("step", "")).strip()
                    status = str(it.get("status", "pending")).lower()
                    if status not in ("pending", "done", "verified"):
                        status = "pending"
                    if not step_txt:
                        continue
                    for existing in plan:
                        if existing.get("step") == step_txt:
                            existing["status"] = status
                            break
                    else:
                        plan.append({"step": step_txt, "status": status})
                if args.get("note"):
                    think_state["plan_note"] = str(args["note"])[:500] if think_state is not None else ""
                done_n = sum(1 for p in plan if p.get("status") in ("done", "verified"))
                pend_n = sum(1 for p in plan if p.get("status") == "pending")
                return f"PLAN UPDATED: {len(plan)} items ({done_n} done/verified, {pend_n} pending).\n" + "\n".join(
                    f"  [{'x' if p.get('status') in ('done','verified') else ' '}] {p.get('step')}" for p in plan)
            return "ERROR: update_plan expects items=[{step,status}]"
        if name == "patch_file":
            p = _p(args["path"]); t = p.read_text(encoding="utf-8")
            if args["old_text"] not in t: return f"ERROR: old_text not found in {args['path']}"
            p.write_text(t.replace(args["old_text"], args["new_text"], 1), encoding="utf-8")
            if not _is_arch_ledger(args["path"]):
                sync_architecture_ledger(f"patch_file → {args['path']}", "patch_file")
            return f"PATCHED OK: {args['path']}"
        if name == "write_file":
            p = _p(args["path"]); p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(args["content"], encoding="utf-8")
            if not _is_arch_ledger(args["path"]):
                sync_architecture_ledger(f"write_file → {args['path']}", "write_file")
            return f"WRITTEN OK: {args['path']}"
        if name == "lint_and_test":
            tgt = args.get("target", "web_ui")
            out = []
            if tgt in ("web_ui", "all"):
                b = subprocess.run("npm run build", shell=True, cwd=str(ROOT / "web_ui"), capture_output=True, text=True, timeout=600)
                out.append(f"WEB_UI BUILD EXIT={b.returncode}:\n{(b.stdout+b.stderr)[-3000:]}")
            if tgt in ("python", "all"):
                p = subprocess.run(".venv/bin/python -m ruff check jasper_core/ 2>&1 || ruff check jasper_core/ 2>&1", shell=True, cwd=str(ROOT), capture_output=True, text=True, timeout=300)
                out.append(f"RUFF EXIT={p.returncode}:\n{(p.stdout+p.stderr)[-2000:]}")
            return "\n".join(out)
        if name == "run_shell":
            cmd = args["cmd"]
            # ── HARD GUARDRAIL: NEVER allow OS shutdown / poweroff / reboot ──
            # Voice (or any) command must be unable to power off or reboot the
            # L40S host. `systemctl restart jasper-api` (a service restart) is
            # still allowed — only host-level power actions are blocked.
            import re as _re_guard
            if _re_guard.search(
                r"\b(shutdown|poweroff|reboot|halt)\b|\binit\s+[06]\b|systemctl\s+(poweroff|reboot|halt)\b",
                cmd, _re_guard.IGNORECASE,
            ):
                return ("BLOCKED: I will never power off or reboot the host from a command, Sir. "
                        "This is a hard safety guardrail — use the UI or a deliberate manual action if you truly need it.")
            if "systemctl restart jasper-api" in cmd:
                # ── Background Watchdog Guardian: this is an INTENTIONAL final
                #    service restart — flag the active job so startup recovery
                #    never loops after Sir deliberately restarted the service. ──
                try:
                    _aj_path = ROOT / "memory" / "active_job.json"
                    if _aj_path.exists():
                        _aj_data = json.loads(_aj_path.read_text(encoding="utf-8"))
                        if isinstance(_aj_data, dict):
                            _aj_data["intentional_restart"] = True
                            _aj_path.write_text(json.dumps(_aj_data, ensure_ascii=False), encoding="utf-8")
                except Exception:
                    pass
                subprocess.Popen("sleep 2 && sudo systemctl restart jasper-api", shell=True)
                return "COMMAND EXECUTED: Scheduled `sudo systemctl restart jasper-api` in 2s. EXIT=0"
            ev = cancel_event
            p = subprocess.Popen(cmd, shell=True, cwd=args.get("cwd") or str(ROOT),
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            chunks = []
            def _drain():
                try:
                    for line in p.stdout: chunks.append(line)
                except Exception: pass
            rt = threading.Thread(target=_drain, daemon=True)
            rt.start()
            cancelled = False
            while rt.is_alive():
                if ev is not None and ev.is_set():
                    try: p.kill()
                    except Exception: pass
                    try: p.wait(timeout=5)
                    except Exception: pass
                    cancelled = True
                    break
                rt.join(timeout=0.5)
            rt.join(timeout=2)
            if not cancelled and p.poll() is None:
                # Guarantee a real integer returncode (never EXIT=None).
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    try: p.kill()
                    except Exception: pass
                    try: p.wait(timeout=5)
                    except Exception: pass
            text = "".join(chunks)
            if cancelled:
                return "CANCELLED: command stopped safely by user."
            rc = p.returncode if p.returncode is not None else -9
            # Expanded tool vision: keep HEAD (first 1,800) + TAIL (last 2,200)
            # chars so tracebacks AND final results are never lost.
            if len(text) > 4000:
                omitted = len(text) - 4000
                text = text[:1800] + f"\n[...{omitted} chars omitted — head+tail window...]\n" + text[-2200:]
            return f"EXIT={rc}\n{text}"
        if name in CUSTOM_TOOL_MAP:
            return str(CUSTOM_TOOL_MAP[name](**(args or {})))
        if name == "invoke_swarm":
            from jasper_core.swarm import run_swarm, run_lab_swarm
            fn = run_lab_swarm if args.get("mode") == "lab" else run_swarm
            return str(fn(args["goal"]))[:12000]
        if name == "engineering_tool":
            act, inp = args["action"], args["input"]
            if act == "arxiv":
                from jasper_core.engineering_lab import search_arxiv
                return search_arxiv(inp)
            if act == "openalex":
                from jasper_core.engineering_lab import search_openalex
                return search_openalex(inp)
            if act == "patents":
                from jasper_core.engineering_lab import search_patents
                return search_patents(inp)
            if act == "physics_math":
                from jasper_core.engineering_lab import solve_physics_math
                return solve_physics_math(inp)
            if act == "list_cad":
                from jasper_core.cad_assembly import list_cad_versions
                return str(list_cad_versions())
        if name == "skill_and_tool_forge":
            act = args["action"]
            if act == "list":
                from jasper_core.skill_manager import list_skills
                from jasper_core.dynamic_tools import list_custom_tools
                return f"Skills: {list_skills()}\nCustomTools: {list_custom_tools()}"
            if act == "save_skill":
                from jasper_core.skill_manager import save_skill
                res = json.dumps(save_skill(args["name"], args.get("code", ""), args.get("description", "")), ensure_ascii=False)
                if not str(res).startswith("ERROR"):
                    sync_architecture_ledger(
                        f"skill_and_tool_forge → save_skill '{args['name']}' ({(args.get('description') or '').strip()[:120]})",
                        "skill_and_tool_forge")
                return res
            if act == "create_custom_tool":
                from jasper_core.dynamic_tools import make_create_tool_fn
                fn = make_create_tool_fn(TOOLS, CUSTOM_TOOL_MAP)
                tname = args["name"]
                tcode = args.get("code", "")
                tdesc = args.get("description", "")
                ttest = args.get("test_code") or f"assert callable({tname})"
                res = str(fn(tname, tcode, tdesc, ttest))
                if not res.startswith("ERROR"):
                    sync_architecture_ledger(
                        f"skill_and_tool_forge → create_custom_tool '{tname}' ({tdesc.strip()[:120]})",
                        "skill_and_tool_forge")
                return res
        if name == "security_and_truth_gate":
            act, tgt = args["action"], args.get("target", "")
            if act == "static_audit":
                from jasper_core.security_harness import run_static_security_audit
                return str(run_static_security_audit())[:4000]
            if act == "red_team":
                from jasper_core.red_team import red_team_audit
                return str(red_team_audit(tgt or "jasper_core/server.py"))[:4000]
            if act == "owasp_query":
                from jasper_core.security_rag import query_security_rag
                return str(query_security_rag(tgt or "XSS WebSocket injection"))[:4000]
            if act == "hallucination_check":
                from jasper_core.hallucination_guard import check_confidence_entropy
                return str(check_confidence_entropy(tgt))[:4000]
        if name == "dream_and_audit":
            act = args["action"]
            if act == "latest_dream":
                from jasper_core.dreaming import get_latest_report
                return str(get_latest_report())[:4000]
            if act == "run_dream":
                from jasper_core.dreaming import run_dreaming
                from jasper_core import proactive
                rep = run_dreaming()
                try:
                    ins = rep.get("insights") or rep.get("patterns") or []
                    n = len(ins) if isinstance(ins, list) else 0
                    proactive.emit(f"Completed a deep dream, Sir — {n} new insight(s) consolidated into long-term memory.", "dream")
                except Exception:
                    proactive.emit("Completed a deep dream, Sir — memory consolidated.", "dream")
                return str(rep)[:4000]
            if act == "night_shift":
                from jasper_core.night_shift import run_night_shift
                from jasper_core import proactive
                out = run_night_shift()
                proactive.emit("Night shift complete, Sir — all systems inspected and secured.", "night_shift")
                return str(out)[:4000]
        if name == "memory_tool":
            act = args["action"]
            if act == "rag_search":
                from jasper_core.deep_memory import rag_search_memory
                return rag_search_memory(args.get("query", ""), 5)
            if act == "project_graph":
                from jasper_core.deep_memory import get_project_graph
                return get_project_graph(args.get("query", ""))
            if act == "save_lesson":
                lp = ROOT / "memory/lessons.json"
                data = json.loads(lp.read_text()) if lp.exists() else []
                data.append({"topic": args.get("query", "general"), "lesson": args.get("lesson", "")})
                lp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
                return "SAVED LESSON OK"
        if name == "playwright_inspect":
            url = args["url"]; sp = args.get("screenshot_path", "/tmp/ui.png"); mob = bool(args.get("mobile", False))
            vp = "{width:390,height:844}" if mob else "{width:1440,height:900}"
            js = f"const {{chromium}}=require('playwright');(async()=>{{const b=await chromium.launch();const c=await b.newContext({{viewport:{vp}}});const p=await c.newPage();const errs=[];p.on('console',m=>{{if(m.type()==='error')errs.push(m.text())}});p.on('pageerror',e=>errs.push(e.message));await p.goto({json.dumps(url)},{{waitUntil:'networkidle',timeout:25000}});await p.waitForTimeout(5000);await p.screenshot({{path:{json.dumps(sp)}}});const txt=await p.evaluate(()=>document.body.innerText.slice(0,1200));console.log(JSON.stringify({{errors:errs,screenshot:{json.dumps(sp)},text:txt}}));await b.close();}})().catch(e=>{{console.error(e);process.exit(1);}});"
            r = subprocess.run(["node", "-e", js], env={**os.environ, "NODE_PATH": PW_NODE_PATH}, capture_output=True, text=True, timeout=60)
            return f"PW EXIT={r.returncode}\n{(r.stdout+r.stderr)[-4000:]}"
        if name == "playwright_interact":
            url = args["url"]
            actions = args.get("actions") or []
            sp = args.get("screenshot_path", "/tmp/pw_interact.png")
            vp = {"width": 390, "height": 844} if args.get("mobile") else {"width": 1440, "height": 900}
            script = r"""
const { chromium } = require('playwright');
const cfg = JSON.parse(process.env.PW_CFG);
(async () => {
  const b = await chromium.launch();
  const c = await b.newContext({ viewport: cfg.vp });
  const p = await c.newPage();
  const errs = [], net = [];
  p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
  p.on('pageerror', e => errs.push(e.message));
  p.on('request', req => {
    const u = req.url();
    if (/\/api\/(tts|react|chat|stt)/.test(u) && req.method() === 'POST') {
      net.push({ type: 'REQ', url: u.split('/api/')[1], body: (req.postData() || '').slice(0, 240) });
    }
  });
  p.on('response', async res => {
    const u = res.url();
    if (/\/api\/(react|chat)/.test(u) && res.request().method() === 'POST') {
      try { net.push({ type: 'RES', url: u.split('/api/')[1], status: res.status(), body: (await res.text()).slice(0, 240) }); } catch {}
    } else if (/\/api\/tts/.test(u) && res.request().method() === 'POST') {
      net.push({ type: 'RES', url: 'tts', status: res.status(), engine: res.headers()['x-tts-engine'] || '' });
    }
  });
  await p.goto(cfg.url, { waitUntil: 'networkidle', timeout: 25000 });
  await p.waitForTimeout(2000);
  for (const a of cfg.actions) {
    try {
      if (a.type === 'wait') await p.waitForTimeout(Number(a.ms || 1000));
      else if (a.type === 'click_text') await p.getByText(a.text, { exact: false }).first().click({ timeout: 5000 });
      else if (a.type === 'click') await p.locator(a.selector).first().click({ timeout: 5000 });
      else if (a.type === 'fill') await p.locator(a.selector).first().fill(String(a.value || ''), { timeout: 5000 });
      else if (a.type === 'press') await p.locator(a.selector || 'body').first().press(String(a.key || 'Enter'), { timeout: 5000 });
      else if (a.type === 'screenshot') await p.screenshot({ path: a.path || cfg.sp });
    } catch (ae) { errs.push('ACTION_ERR(' + a.type + '): ' + ae.message); }
  }
  await p.screenshot({ path: cfg.sp });
  const dom = await p.evaluate(() => ({
    buttons: Array.from(document.querySelectorAll('button')).map(x => x.innerText.trim()).filter(Boolean).slice(0, 20),
    text: document.body.innerText.replace(/\s+/g, ' ').trim().slice(0, 1000)
  }));
  console.log(JSON.stringify({ errors: errs, network: net, buttons: dom.buttons, screenshot: cfg.sp, text: dom.text }, null, 2));
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""
            cfg = json.dumps({"url": url, "actions": actions, "sp": sp, "vp": vp})
            r = subprocess.run(["node", "-e", script], env={**os.environ, "NODE_PATH": PW_NODE_PATH, "PW_CFG": cfg}, capture_output=True, text=True, timeout=90)
            return f"PW EXIT={r.returncode}\n{(r.stdout+r.stderr)[-6000:]}"
        if name == "inspect_image":
            img_p = _p(args["path"])
            if not img_p.exists(): return f"ERROR: Image not found: {img_p}"
            b64 = base64.b64encode(img_p.read_bytes()).decode("ascii")
            q = args.get("question", "Inspect this UI screenshot critically: layout, Arc Reactor centerpiece, Arabic RTL, contrast, clutter, overlaps, and visual polish.")
            resp = requests.post(OLLAMA_CHAT, json={"model": "jasper-brain", "stream": False, "think": "medium", "keep_alive": -1, "options": {"num_ctx": 65536, "num_predict": 16384}, "messages": [{"role": "user", "content": q, "images": [b64]}]}, timeout=600)
            return resp.json().get("message", {}).get("content", "No vision response")[:4000]
        if name == "independent_review":
            diff = subprocess.run("git status -sb && echo '=== DIFF ===' && git diff --stat && git diff | head -c 25000", shell=True, cwd=str(ROOT), capture_output=True, text=True).stdout
            prompt = f"You are an independent strict code reviewer. Goal: {args.get('goal','')}\nInspect git status and diff. List ONLY concrete bugs, missing requirements, mock/fake data, or broken imports. If solid, write CLEAN.\n\n{diff}"
            resp = requests.post(OLLAMA_CHAT, json={"model": "jasper-brain", "stream": False, "think": "medium", "keep_alive": -1, "options": {"num_ctx": 65536, "num_predict": 16384}, "messages": [{"role": "user", "content": prompt}]}, timeout=600)
            return resp.json().get("message", {}).get("content", "Review failed")[:4000]
        if name == "run_humanity_lab":
            from jasper_core.humanity_lab import run_humanity_lab as _hlab
            personas = args.get("personas") or None
            rounds = int(args.get("chaos_rounds", 1) or 1)
            viewport = args.get("viewport", "desktop") or "desktop"
            run_browser = bool(args.get("run_browser", True))
            rep = _hlab(personas=personas, chaos_rounds=rounds,
                        viewport=viewport, run_browser=run_browser)
            g = rep.get("gate17", {})
            summary = {k: g.get(k) for k in ("task_success_rate", "rage_clicks",
                       "error_rate", "funnel_dropoff", "comprehension_score")}
            return ("HUMANITY LAB GATE 17 — " + rep.get("verdict", "") +
                    f"\nmetrics: {json.dumps(summary, ensure_ascii=False)}"
                    f"\nreport: /home/ubuntu/jasper/logs/humanity_lab_report.json"
                    f"\nper_persona: {json.dumps([{'p': r['persona'], 'ok': r['success'], 't': r['time_on_task_s'], 'err': r['console_errors']} for r in g.get('per_persona', [])], ensure_ascii=False)[:2500]}"
                    f"\nfindings: {json.dumps(g.get('findings', [])[:8], ensure_ascii=False)[:2000]}")
        if name == "computer_control":
            from jasper_core.computer_control import (
                ComputerController, AtomicAction, trip_kill_switch, clear_kill_switch,
                read_audit_tail, AUDIT_LEDGER)
            act = str(args.get("action", "status")).lower()
            if act == "kill":
                return trip_kill_switch(str(args.get("target", "agent request")))
            if act == "unkill":
                return clear_kill_switch()
            dry = bool(args.get("dry_run", True))
            cc = ComputerController(dry_run=dry)
            if act == "status":
                st = cc.status()
                return ("COMPUTER CONTROL STATUS — " + json.dumps({k: v for k, v in st.items() if k != "last_records"}, ensure_ascii=False)
                        + f"\naudit_ledger: {AUDIT_LEDGER}\nlast_records: {json.dumps(st['last_records'][-3:], ensure_ascii=False)[:2000]}")
            if act == "screenshot":
                p = cc.screenshot(f"tool_{int(time.time()*1000)}.png")
                return f"SCREENSHOT SAVED: {p}"
            if act == "locate":
                xy = cc.locate_on_screen(str(args.get("target", "")))
                return f"VISION LOCATE {args.get('target')!r} -> {xy}" if xy else "VISION LOCATE: target not found (returned NONE)"
            if act == "navigate":
                cc.open_browser(headless=True)
                cc._enforce(__import__("jasper_core.computer_control", fromlist=["AtomicAction"]).AtomicAction(kind="navigate", reason="agent navigate", url=str(args.get("url", ""))))
                cc.browser.navigate(str(args.get("url", "")))
                return f"NAVIGATED OK: {args.get('url')}"
            if act in ("click", "type_text"):
                cc.open_browser(headless=True)
                from jasper_core.computer_control import AtomicAction as _AA
                if act == "click":
                    cc._execute_atomic(_AA(kind="click", reason="agent click", selector=str(args.get("target", "")), reversibility="undoable"))
                else:
                    cc._execute_atomic(_AA(kind="type", reason="agent type", selector=str(args.get("target", "")), text=str(args.get("url", "")), reversibility="undoable"))
                return f"{act.upper()} OK"
            if act == "run_actions":
                raw = args.get("actions_json", "[]")
                items = json.loads(raw) if isinstance(raw, str) else raw
                plan = []
                for it in items:
                    plan.append(AtomicAction(
                        kind=str(it.get("kind", "")), reason=str(it.get("reason", "")),
                        selector=it.get("selector"), url=it.get("url"), text=it.get("text"),
                        key_combo=it.get("key_combo"), x=it.get("x"), y=it.get("y"),
                        amount=it.get("amount"), reversibility=str(it.get("reversibility", "unknown")),
                        verify_contains=it.get("verify_contains")))
                if not plan:
                    return "NO ACTIONS PROVIDED"
                # Sandbox enforcement: OS-layer actions get an isolated Xvfb display.
                need_os = any(a.kind in ("click", "double_click", "type", "key", "scroll") and not a.selector for a in plan)
                need_browser = any(a.kind == "navigate" or (a.selector and a.kind in ("click", "type", "key")) for a in plan)
                if need_os:
                    cc.open_sandbox_display()
                if need_browser:
                    cc.open_browser(headless=True)
                try:
                    lr = cc.run_atomic_actions(plan)
                finally:
                    cc.close()
                return ("ATOMIC LOOP RESULT — complete=" + str(lr.complete) +
                        f" executed={len(lr.executed)} blocked={len(lr.blocked)} corrected={len(lr.corrected)}"
                        f"\nblocked: {json.dumps(lr.blocked[:5], ensure_ascii=False)}"
                        f"\nexecuted: {json.dumps([{'kind': e['kind'], 'verified': e['verified']} for e in lr.executed], ensure_ascii=False)}"
                        f"\naudit_ledger: {AUDIT_LEDGER}")
            return f"Unknown computer_control action: {act}"
        if name == "web_search":
            from ddgs import DDGS
            hits = DDGS().text(args["query"], max_results=int(args.get("max_results", 5)))
            return "\n".join(f"- {h.get('title','')}: {h.get('href','')} | {h.get('body','')[:220]}" for h in hits) or "No results"
        if name == "fetch_url":
            r = requests.get(args["url"], headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
            return re.sub(r"<[^>]+>", " ", r.text)[:12000]
        if name == "build_and_deploy":
            b = subprocess.run("npm run build", shell=True, cwd=str(ROOT / "web_ui"), capture_output=True, text=True, timeout=600)
            if b.returncode != 0: return f"BUILD FAILED:\n{(b.stdout+b.stderr)[-4000:]}"
            m = args.get("commit_message", "Auto-update by JASPER").replace('"', "'")
            g = subprocess.run(f'git add -A && (git diff --cached --quiet || git commit -m "{m}") && git pull --rebase origin main && git push origin main', shell=True, cwd=str(ROOT), capture_output=True, text=True, timeout=300)
            return f"DEPLOYED EXIT={g.returncode}:\n{(b.stdout[-400:]+chr(10)+g.stdout+g.stderr)[-2500:]}"
        if name == "global_research":
            from jasper_core.global_search import global_research_tool as _grt
            _a = dict(args or {})
            if "max_results" in _a:
                _a["limit"] = _a.pop("max_results")
            return _grt(**_a)
        if name == "swarm_review":
            from jasper_core.swarm_review import swarm_review as _sr
            _a = dict(args or {})
            paths = _a.get("paths") or None
            rep = _sr(paths=paths, staged=bool(_a.get("staged", False)),
                      run_llm=bool(_a.get("run_llm", True)))
            import json as _json
            return "SWARM REVIEW verdict=" + rep["verdict"] + ":\n" + _json.dumps(
                {k: str(v)[:600] for k, v in rep["roles"].items()}, ensure_ascii=False)[:6000]
        if name == "guardian_check":
            from jasper_core.guardians import guardian_check as _gc
            _a = dict(args or {})
            rep = _gc(target=str(_a.get("target") or ""),
                      claim=str(_a.get("claim") or ""),
                      include_redteam=bool(_a.get("include_redteam", True)))
            import json as _json
            return "GUARDIAN verdict=" + rep["verdict"] + " findings=" + _json.dumps(
                rep["findings"], ensure_ascii=False)[:2000] + "\nguardians=" + _json.dumps(
                {k: {"ok": v.get("ok"), "err": str(v.get("error", ""))[:200]}
                 for k, v in rep["guardians"].items()}, ensure_ascii=False)[:2000]
        return f"Unknown tool: {name}"
    except Exception as ex:
        return f"TOOL ERROR: {ex}"

def _is_failure(tn, res):
    if res.startswith(("ERROR:", "TOOL ERROR:", "BUILD FAILED:", "DUPLICATE CALL BLOCKED:")): return True
    if tn in ("run_shell", "playwright_inspect", "playwright_interact") and "EXIT=0" not in res: return True
    if tn == "build_and_deploy" and "DEPLOYED EXIT=0" not in res: return True
    return False

def _is_read_shell(cmd: str) -> bool:
    c = (cmd or "").lower()
    write_hints = ("npm ", "git ", "pip ", "apt ", "systemctl", "sed -i", "python", "node ", "playwright", ">", "mkdir", "cp ", "mv ", "rm ")
    return not any(h in c for h in write_hints)

_ACTION_VERBS_EN = (
    "build", "deploy", "create", "update", "write", "patch", "fix", "edit",
    "implement", "wire", "tune", "run", "execute", "test", "pytest", "commit",
    "push", "restart", "install", "forge", "continue", "resume", "pipeline",
)
_ACTION_VERBS_AR = (
    "بناء", "تطوير", "صلح", "صلّح", "عدل", "عدّل", "اكتب", "شغل", "شغّل",
    "كمل", "كمّل", "نفذ", "نفّذ", "اختبر", "افحص", "ارفع", "إعادة", "تصميم",
    "امسح", "ثبت", "ابني", "اصنع", "صمم", "درّب", "درب", "تدريب",
)

def _needs_action(msg: str) -> bool:
    m = (msg or "").lower()
    if not m:
        return False
    if any(k in m for k in _ACTION_VERBS_AR):
        return True
    if any(re.search(r"\b" + v + r"\w*", m) for v in _ACTION_VERBS_EN):
        return True
    return len(m) >= 180 or "build_and_deploy" in m or "playwright" in m

def _missing_mission_checks(user_msg, steps, did_modify, did_deploy):
    """Mission Verification Gate: deterministically verify that items Sir
    explicitly requested actually ran and succeeded before we may exit."""
    m = (user_msg or "").lower()
    results = [str(s.get("result", "")) for s in steps]
    missing = []

    def _ok(pred):
        return any(pred(r) for r in results)

    # 1) Explicit file deliverables (e.g. ARCHITECTURE.md) must exist on disk.
    #    Linux is CASE-SENSITIVE: scan the ORIGINAL message (never .lower()) and
    #    strip surrounding backticks/quotes so `ARCHITECTURE.md` is checked
    #    exactly as Sir wrote it — ARCHITECTURE.md != architecture.md.
    for fname in re.findall(r"[\w./-]+\.(?:md|py|json|jsonl|stl|txt|ya?ml|toml|html|css|js)", user_msg or ""):
        fname = fname.strip("`\"' \t")
        if fname and not (ROOT / fname).exists():
            missing.append(f"deliverable file {fname} does not exist")

    # 2) Named code symbols must be present in their target file.
    if "sync_architecture_ledger" in m:
        try:
            if "sync_architecture_ledger" not in (ROOT / "jasper_core/agent_tools.py").read_text(encoding="utf-8"):
                missing.append("symbol sync_architecture_ledger not found in jasper_core/agent_tools.py")
        except Exception:
            missing.append("symbol sync_architecture_ledger not found in jasper_core/agent_tools.py")

    # 3) Explicitly requested verification commands must have run and passed.
    if "pytest" in m and not any("pytest" in str(s.get("args", "")).lower() and ("passed" in str(s.get("result", "")).lower() or "EXIT=0" in str(s.get("result", ""))) for s in steps):
        missing.append("pytest was requested but no passing pytest run is recorded")
    if "npm run build" in m and not _ok(lambda r: "WEB_UI BUILD EXIT=0" in r or ("built in" in r.lower() and "error" not in r.lower())):
        missing.append("npm run build was requested but no successful build is recorded")
    if ("git push" in m or "build_and_deploy" in m or " push" in m) and not _ok(lambda r: "DEPLOYED EXIT=0" in r or "push" in r.lower()):
        missing.append("git push / build_and_deploy was requested but no successful push is recorded")

    # 4) Multi-part numbered tasks: every numbered part needs real tool steps.
    parts = re.findall(r"(?:^|\n)\s*(\d+)[\.\)]\s+\S", user_msg or "")
    if len(parts) >= 2 and len(steps) < len(parts):
        missing.append(f"multi-part task has {len(parts)} parts but only {len(steps)} tool steps ran")

    return missing

def _ollama_chat_stream(payload, cancel_event=None, read_timeout=600):
    """Streaming Ollama chat: long xhigh thoughts stream live (no blind 420s
    HTTP hangs), cancel checks work mid-generation, and done_reason /
    eval_count / prompt_eval_count are captured. Prints 1 crisp progress line."""
    payload = dict(payload)
    payload["stream"] = True
    content_parts, tool_calls = [], []
    done_reason, eval_count, prompt_eval_count = None, None, None
    with requests.post(OLLAMA_CHAT, json=payload, stream=True, timeout=(15, read_timeout)) as resp:
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:250]}")
        for raw in resp.iter_lines(decode_unicode=True):
            if cancel_event is not None and cancel_event.is_set():
                break
            if not raw:
                continue
            try:
                row = json.loads(raw)
            except Exception:
                continue
            if row.get("done"):
                done_reason = row.get("done_reason")
                eval_count = row.get("eval_count")
                prompt_eval_count = row.get("prompt_eval_count")
                continue
            m = row.get("message") or {}
            if m.get("content"):
                content_parts.append(m["content"])
            for tc in (m.get("tool_calls") or []):
                tool_calls.append(tc)
    content = "".join(content_parts)
    print(f"[agent] stream done: {len(content)} chars, {len(tool_calls)} tool_calls, "
          f"done_reason={done_reason}, eval_count={eval_count}, prompt_eval_count={prompt_eval_count}", flush=True)
    message = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return {"message": message, "done_reason": done_reason,
            "eval_count": eval_count, "prompt_eval_count": prompt_eval_count}

def run_agent_chat(model, sys_msg, user_msg, on_step=None, cancel_event=None, progress_cb=None):
    """Agent loop. `cancel_event` (threading.Event) stops the loop cleanly at the
    next safe point; `progress_cb` (or on_step) gets every tool step live."""
    cb = progress_cb or on_step
    if cb is not None and not callable(cb):
        cb = None
    init_think = _pick_initial_think(user_msg)
    think_state = {"level": init_think}
    recalled = _auto_recall(user_msg)
    enriched_user = f"{user_msg}\n\n[AUTO-RECALLED MEMORY & CAPABILITIES]\n{recalled}" if recalled else user_msg
    msgs = [{"role": "system", "content": SYS_PROMPT + "\n\n" + ARCH_MAP_PROMPT}, {"role": "user", "content": enriched_user}]
    steps, seen_calls, consecutive_failures, read_streak, did_modify, did_deploy, premature_nudges = [], {}, 0, 0, False, False, 0
    # ── Cycle-Aware Anti-Loop Guard state ──
    call_window = []          # rolling window of last 15 (tool, normalized_args) hashes
    last_mod_step = 0         # step index of the last SUCCESSFUL file-modifying tool
    sig_fail_counts = {}      # per-call-signature failure count (cap identical failures at 2)
    identical_shell_errors = {}  # run_shell error fingerprints → consecutive repeats
    last_done_reason = None
    action_required = _needs_action(user_msg)
    def _cancelled():
        return cancel_event is not None and cancel_event.is_set()
    def _cancel_reply():
        return "Stopped the task safely, Sir — I was mid-work and closed it down the moment you asked.", steps
    def _gpu_temp():
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                text=True, timeout=2,
            ).strip().splitlines()[0]
            return int(out)
        except Exception:
            return None
    try:
      step_idx = 0
      while True:
        step_idx += 1  # unbounded mission — stop only on finish / manual STOP
        # ── Thermal Guard: pause smoothly at >=90°C until L40S cools <=70°C ──
        t_gpu = _gpu_temp()
        if t_gpu is not None and t_gpu >= 90:
            if cb:
                cb({"tool": "thermal_pause", "args": {"temp_c": t_gpu}, "result": f"L40S at {t_gpu}°C (>=90°C) — cooling until <=70°C..."})
            cool_start = time.time()
            while not _cancelled() and (time.time() - cool_start) < 600:
                time.sleep(5)
                cur_t = _gpu_temp()
                if cur_t is not None and cur_t <= 70:
                    break
        if _cancelled():
            return _cancel_reply()
        def _msg_size(x):
            """FULL serialized size of one message — content + tool_calls + name,
            so the 65K ctx ceiling can never jam on long missions."""
            try:
                return len(json.dumps(x, ensure_ascii=False))
            except Exception:
                return len(str(x.get("content", ""))) + 64
        def _compact_msgs(all_m, keep_recent=20, max_chars=85000):
            if len(all_m) <= 2 + keep_recent and sum(_msg_size(x) for x in all_m) <= max_chars:
                return all_m
            head = all_m[:2]
            tail_start = max(2, len(all_m) - keep_recent)
            while tail_start < len(all_m) and all_m[tail_start].get("role") == "tool":
                tail_start += 1
            mid = []
            for m_item in all_m[2:tail_start]:
                mc = dict(m_item)
                if mc.get("role") == "tool" and len(str(mc.get("content", ""))) > 400:
                    mc["content"] = str(mc["content"])[:360] + "... [compacted]"
                mid.append(mc)
            res = head + mid + all_m[tail_start:]
            while len(res) > 6 and sum(_msg_size(x) for x in res) > max_chars:
                drop_idx = 2
                res.pop(drop_idx)
                while drop_idx < len(res) and res[drop_idx].get("role") == "tool":
                    res.pop(drop_idx)
            return res
        req_msgs = _compact_msgs(msgs, keep_recent=20, max_chars=85000)
        cur = think_state["level"]
        fallbacks = []
        for t in (cur, "medium", "low", False):
            if t not in fallbacks: fallbacks.append(t)
        msg, last_err = {}, ""
        for idx_fb, think_mode in enumerate(fallbacks):
            use_msgs = req_msgs if idx_fb < 2 else _compact_msgs(msgs, keep_recent=10, max_chars=50000)
            payload = {
                "model": model, "messages": use_msgs, "tools": TOOLS,
                "think": think_mode, "keep_alive": -1,
                "options": {"num_ctx": 65536, "num_predict": 32768 if think_mode == "xhigh" else 16384},
            }
            try:
                out = _ollama_chat_stream(payload, cancel_event=cancel_event, read_timeout=600)
                cand = out.get("message", {})
                last_done_reason = out.get("done_reason")
                if (cand.get("tool_calls") or (cand.get("content") or "").strip()):
                    msg = cand
                    break
                last_err = f"empty reply at think={think_mode}"
            except Exception as ex:
                last_err = str(ex)
        if not msg:
            # ── SELF-HEALING RECOVERY: Never crash on empty reply! Nudge the model forward ──
            if premature_nudges < 1000:
                premature_nudges += 1
                msgs.append({"role": "user", "content": "You returned an empty response. You are in the middle of executing a critical engineering mission. DO NOT STOP. Review your latest tool output and call the NEXT tool immediately!"})
                continue
            return "Task stopped after multiple empty replies, Sir.", steps
        tcs = msg.get("tool_calls") or []
        if not tcs:
            content_low = (msg.get("content") or "").lower()
            # If the model is narrating intentions instead of executing, FORCE it to keep executing tools!
            narrative_markers = ("i will", "now i", "next i", "next,", "let me", "step 2", "step 3", "proceeding to", "continuing", "remaining", "i'm going to", "going to")
            is_narrating_future = any(nm in content_low for nm in narrative_markers)
            # Mission Verification Gate: did the explicitly requested items actually run and succeed?
            missing = _missing_mission_checks(user_msg, steps, did_modify, did_deploy)
            first_pass_gap = action_required and not did_modify
            # v3.4.1: PLAN EXIT GATE — refuse premature exit while update_plan items are pending.
            pending_plan = [p.get("step", "?") for p in (think_state.get("plan") or [])
                            if isinstance(p, dict) and str(p.get("status", "pending")).lower() == "pending"]
            if last_done_reason == "length":
                # Unlimited auto-continuation: reply was cut off at the token limit —
                # keep going EXACTLY where it stopped. No cap, no premature_nudge spend.
                msgs.append(msg)
                nudge = "Your previous reply was cut off at the token limit (done_reason=length). Continue EXACTLY where you stopped and finish the mission with tool calls."
                msgs.append({"role": "user", "content": nudge})
                continue
            if (is_narrating_future or missing or first_pass_gap or pending_plan) and premature_nudges < 100:
                premature_nudges += 1
                msgs.append(msg)
                if pending_plan:
                    nudge = ("PLAN EXIT GATE FAILED — your update_plan checklist still has PENDING items: "
                             + "; ".join(str(s) for s in pending_plan[:8])
                             + ". Do NOT exit: finish every pending step via tool calls, mark each done/verified, then report only verified results.")
                elif missing:
                    nudge = ("MISSION VERIFICATION GATE FAILED — the following explicitly requested items did NOT run or did not succeed: "
                             + "; ".join(missing[:6])
                             + ". Execute the missing steps NOW via tool calls, then report only verified results.")
                elif first_pass_gap:
                    nudge = "You have not modified anything yet. Execute the requested work NOW via tool calls (write/patch/run/verify), then report only verified results."
                else:
                    nudge = "DO NOT STOP OR NARRATE! You just gave transitional text. Execute ALL remaining edits/installations/tests via tool calls until 100% complete, then report ONLY verified final results."
                msgs.append({"role": "user", "content": nudge})
                continue
            if did_modify:
                try:
                    from jasper_core.deep_memory import save_session_episode
                    save_session_episode(f"Completed: {user_msg[:180]}", "success")
                except Exception:
                    pass
                # ── DETERMINISTIC AUTO-HOOKS (exit gate): ONLY when code was modified ──
                # Normal voice/chat turns never reach here → zero overhead (<50ms preserved).
                try:
                    from jasper_core.auto_hooks import run_exit_auto_hooks
                    hook_report = run_exit_auto_hooks(user_msg=user_msg, did_modify=True)
                    if hook_report:
                        steps.append({"tool": "auto_hooks", "result": hook_report[:1500]})
                except Exception as _hx:
                    steps.append({"tool": "auto_hooks", "result": f"AUTO-HOOK ERROR: {_hx}"})
            return msg.get("content", ""), steps
        msgs.append(msg)
        turn_failed, turn_read_only = True, True
        for tc in tcs:
            if _cancelled():
                return _cancel_reply()
            fn = tc.get("function", {}); tn = fn.get("name", ""); ta = fn.get("arguments", {})
            if isinstance(ta, str):
                try: ta = json.loads(ta)
                except Exception: ta = {}
            sig = f"{tn}:{json.dumps(ta, sort_keys=True, ensure_ascii=False)}"
            sig_hash = hashlib.md5(sig.encode("utf-8")).hexdigest()
            # ── Cycle-Aware Anti-Loop Guard: rolling window of last 15 calls ──
            # v3.4.1: purge ONLY stale PRE-edit entries (w_step <= last_mod_step). The old
            # `<=` comparator kept the stale window and dropped post-edit calls, which
            # silently disabled the guard after the first edit — A→B→A→B loops sailed through.
            if last_mod_step > 0:
                call_window[:] = [(w_hash, w_step) for w_hash, w_step in call_window if w_step > last_mod_step]
            call_window.append((sig_hash, step_idx))
            if len(call_window) > 15:
                del call_window[:-15]
            prior_hits = [w_step for w_hash, w_step in call_window[:-1] if w_hash == sig_hash]
            loop_blocked = False
            if prior_hits:
                # Blocked only if NO file-modifying tool succeeded since that call —
                # i.e. the agent is cycling A→B→C→A→B→C without advancing the repo.
                if last_mod_step == 0 or prior_hits[-1] > last_mod_step:
                    res = (f"LOOP GUARD: Identical call already ran at step #{prior_hits[0]} without changing files. "
                           f"Do NOT retry. Inspect surrounding lines or advance to the next remaining task.")
                    loop_blocked = True
                    st = {"tool": tn, "args": ta, "result": res[:350]}
                    steps.append(st)
                    if cb: cb(st)
                    msgs.append({"role": "tool", "content": res})
                    continue
            # Legacy naive guard retained as a backstop for read-only spam.
            seen_calls[sig] = seen_calls.get(sig, 0) + 1
            if not loop_blocked and seen_calls[sig] > 25 and tn in ("list_files", "read_file", "search_in_code", "run_shell", "build_and_deploy"):
                res = f"DUPLICATE CALL BLOCKED: Already ran {tn} with same args. Move to writing/patching!"
                loop_blocked = True
            # v3.4.1: pre-exec FAILURE CAP — block BEFORE exec_tool runs so a call that
            # already failed twice is never executed a 3rd time (was post-exec only).
            if not loop_blocked and sig_fail_counts.get(sig, 0) >= 2:
                loop_blocked = True
                res = (f"FAILURE CAP: identical {tn} call has already failed 2x — execution blocked pre-run. "
                       f"Do NOT retry it; change the approach entirely.")
            if not loop_blocked:
                res = exec_tool(tn, ta, think_state, cancel_event)
            # ── Per-call failure cap: identical failing call max 2x before strategy change ──
            if _is_failure(tn, res) and not loop_blocked:
                sig_fail_counts[sig] = sig_fail_counts.get(sig, 0) + 1
                if sig_fail_counts[sig] >= 2:
                    res = (f"FAILURE CAP: identical {tn} call has now failed {sig_fail_counts[sig]}x. "
                           f"Forcing strategy change — diagnose root cause, do NOT repeat this call.")
                    if tn == "run_shell":
                        fp = hashlib.md5(str(res[:200]).encode("utf-8")).hexdigest()
                        identical_shell_errors[fp] = identical_shell_errors.get(fp, 0) + 1
            if tn == "build_and_deploy" and "DEPLOYED EXIT=0" in res:
                did_deploy = True
            if tn in ("patch_file", "write_file") or (tn == "run_shell" and any(k in str(ta.get("cmd","")) for k in (">", "tee", "git commit", "pip install"))):
                did_modify = True
                if tn in ("patch_file", "write_file") and not _is_failure(tn, res):
                    last_mod_step = step_idx  # successful edit legitimises re-running checks
            # A successful edit resets the duplicate-call guard so re-running
            # checks/builds after edits is never blocked.
            if tn in ("write_file", "patch_file") and not _is_failure(tn, res):
                seen_calls.clear()
                sig_fail_counts.clear()  # v3.4.1: a successful edit also resets the failure cap
            if tn not in ("list_files", "read_file", "search_in_code", "set_thinking_level", "memory_tool") and not (tn == "run_shell" and _is_read_shell(ta.get("cmd", ""))):
                turn_read_only = False
            if not _is_failure(tn, res):
                turn_failed = False
            st = {"tool": tn, "args": ta, "result": res[:350]}
            steps.append(st)
            if cb: cb(st)
            msgs.append({"role": "tool", "content": res})
        read_streak = (read_streak + 1) if turn_read_only else 0
        consecutive_failures = (consecutive_failures + 1) if turn_failed else 0
        if consecutive_failures >= 6:
            pass  # "disabled laziness" — the 6-failure hard stop is intentionally disabled
        if consecutive_failures >= 2 and think_state["level"] != "xhigh":
            think_state["level"] = "xhigh"
        if consecutive_failures == 3:
            msgs.append({"role": "user", "content": "CIRCUIT BREAKER: 3 consecutive failures (thinking=xhigh). Diagnose root cause and pivot!"})
        elif read_streak >= 8:
            msgs.append({"role": "user", "content": "STOP READING NOW: You have enough context—start patching/writing code IMMEDIATELY."})
    finally:
      pass
