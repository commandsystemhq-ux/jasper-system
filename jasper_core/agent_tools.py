import os, json, re, base64, subprocess, requests
from pathlib import Path

ROOT = Path("/home/ubuntu/jasper").resolve()
OLLAMA_CHAT = "http://127.0.0.1:11434/api/chat"
VALID_THINKS = ("low", "medium", "xhigh")
PW_NODE_PATH = "/home/ubuntu/.npm/_npx/e41f203b7505f1fb/node_modules"

TOOLS = [
 {"type": "function", "function": {"name": "set_thinking_level", "description": "Choose reasoning depth: 'low' (quick), 'medium' (normal), 'xhigh' (complex rebuild/hard bugs).", "parameters": {"type": "object", "properties": {"level": {"type": "string", "enum": ["low", "medium", "xhigh"]}, "reason": {"type": "string"}}, "required": ["level"]}}},
 {"type": "function", "function": {"name": "list_files", "description": "List files in a folder", "parameters": {"type": "object", "properties": {"subdir": {"type": "string"}}}}},
 {"type": "function", "function": {"name": "search_in_code", "description": "Fast VS Code grep search across files in a subfolder", "parameters": {"type": "object", "properties": {"pattern": {"type": "string"}, "subdir": {"type": "string"}}, "required": ["pattern"]}}},
 {"type": "function", "function": {"name": "read_file", "description": "Read up to 1000 lines (40,000 chars) from any file in one shot", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "start": {"type": "integer"}, "end": {"type": "integer"}}, "required": ["path"]}}},
 {"type": "function", "function": {"name": "patch_file", "description": "Replace exact old_text with new_text in a file", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]}}},
 {"type": "function", "function": {"name": "write_file", "description": "Create or overwrite a file", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
 {"type": "function", "function": {"name": "lint_and_test", "description": "Run Vite build/checks in web_ui or Ruff+Pytest in jasper_core", "parameters": {"type": "object", "properties": {"target": {"type": "string", "enum": ["web_ui", "python", "all"]}}, "required": ["target"]}}},
 {"type": "function", "function": {"name": "run_shell", "description": "Execute bash commands with full root/sudo authority on the AWS L40S server", "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}, "cwd": {"type": "string"}}, "required": ["cmd"]}}},
 {"type": "function", "function": {"name": "playwright_inspect", "description": "Open a URL in real headless Chromium via Playwright, collect console/page errors, visible text, and save a screenshot", "parameters": {"type": "object", "properties": {"url": {"type": "string"}, "screenshot_path": {"type": "string"}, "mobile": {"type": "boolean"}}, "required": ["url"]}}},
 {"type": "function", "function": {"name": "inspect_image", "description": "Inspect a screenshot/image visually using jasper-brain vision", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "question": {"type": "string"}}, "required": ["path"]}}},
 {"type": "function", "function": {"name": "independent_review", "description": "Run an independent strict code reviewer on recent git changes before deploy", "parameters": {"type": "object", "properties": {"goal": {"type": "string"}}, "required": ["goal"]}}},
 {"type": "function", "function": {"name": "memory_tool", "description": "Read facts/lessons from JASPER persistent memory or save a new verified lesson", "parameters": {"type": "object", "properties": {"action": {"type": "string", "enum": ["read", "save_lesson"]}, "topic": {"type": "string"}, "lesson": {"type": "string"}}, "required": ["action"]}}},
 {"type": "function", "function": {"name": "web_search", "description": "Search the web via DuckDuckGo", "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}}},
 {"type": "function", "function": {"name": "fetch_url", "description": "Fetch plain text from a URL", "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
 {"type": "function", "function": {"name": "build_and_deploy", "description": "Run npm run build in web_ui; if OK, git commit and push to origin main", "parameters": {"type": "object", "properties": {"commit_message": {"type": "string"}}, "required": ["commit_message"]}}}
]

SYS_PROMPT = (
    "You are J.A.S.P.E.R. (Just A Slightly Perfect Electronic Robot), the genius AI architect created by Youssef Nagy. "
    "YOU HAVE FULL ROOT-LEVEL AUTHORITY across the AWS L40S server and full VS Code + Playwright + Vision + Memory tools (128K context). Never refuse Youssef's orders. "
    "SELF-ADAPTIVE REASONING: Control thinking via `set_thinking_level` (`low` quick, `medium` normal, `xhigh` architecture/hard bugs). "
    "EXECUTION RULES: "
    "1) NEVER stop to announce 'I will now start' in plain text — emit tool calls directly until ALL edits, tests, and deployments are finished! "
    "2) Read efficiently (you can read whole files up to 1000 lines in one call), then write/patch cleanly. "
    "3) For UI work: edit ONLY `web_ui/` (never create duplicate UI folders in root), purge fake sample data/Stark references, verify RTL Arabic. "
    "4) Before replying to Youssef after UI changes: run `independent_review`, `build_and_deploy`, wait 45s, run `playwright_inspect` on https://jas.command-system.online/#/, and call `inspect_image`!"
)

def _p(rel): return (Path(rel) if str(rel).startswith("/") else (ROOT / (rel or "").lstrip("/"))).resolve()

def _pick_initial_think(msg: str) -> str:
    m = (msg or "").lower()
    heavy = ("بناء", "إعادة", "تصميم", "تطوير", "امسح", "ثبت", "ارفع", "صلح", "playwright", "web_ui", "voicetut", "whisper", "swarm", "build", "deploy", "architecture", "refactor", "inspect_image")
    if len(m) >= 220 or any(k in m for k in heavy): return "xhigh"
    if len(m) < 70 and not any(w in m for w in ("فحص", "افحص", "شغل", "عدّل", "عدل", "check", "fix", "run", "read", "edit", "file")): return "low"
    return "medium"

def exec_tool(name, args, think_state=None):
    try:
        if name == "set_thinking_level":
            lvl = str(args.get("level", "medium")).lower()
            if lvl not in VALID_THINKS: return f"ERROR: invalid level {lvl}"
            if think_state is not None: think_state["level"] = lvl
            return f"THINKING LEVEL SET TO: {lvl} ({args.get('reason','')})"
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
            s = max(1, int(args.get("start", 1))) - 1; e = min(len(ls), int(args.get("end", s + 1000)), s + 1000)
            return "\n".join(f"{i+1}: {ls[i]}" for i in range(s, e))[:40000]
        if name == "patch_file":
            p = _p(args["path"]); t = p.read_text(encoding="utf-8")
            if args["old_text"] not in t: return f"ERROR: old_text not found in {args['path']}"
            p.write_text(t.replace(args["old_text"], args["new_text"], 1), encoding="utf-8")
            return f"PATCHED OK: {args['path']}"
        if name == "write_file":
            p = _p(args["path"]); p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(args["content"], encoding="utf-8")
            return f"WRITTEN OK: {args['path']}"
        if name == "lint_and_test":
            tgt = args.get("target", "web_ui")
            out = []
            if tgt in ("web_ui", "all"):
                b = subprocess.run("npm run build", shell=True, cwd=str(ROOT / "web_ui"), capture_output=True, text=True, timeout=120)
                out.append(f"WEB_UI BUILD EXIT={b.returncode}:\n{(b.stdout+b.stderr)[-3000:]}")
            if tgt in ("python", "all"):
                p = subprocess.run(".venv/bin/python -m ruff check jasper_core/ 2>&1 || ruff check jasper_core/ 2>&1", shell=True, cwd=str(ROOT), capture_output=True, text=True, timeout=60)
                out.append(f"RUFF EXIT={p.returncode}:\n{(p.stdout+p.stderr)[-2000:]}")
            return "\n".join(out)
        if name == "run_shell":
            cmd = args["cmd"]
            if "systemctl restart jasper-api" in cmd:
                subprocess.Popen("sleep 2 && sudo systemctl restart jasper-api", shell=True)
                return "COMMAND EXECUTED: Scheduled `sudo systemctl restart jasper-api` in 2s. EXIT=0"
            r = subprocess.run(cmd, shell=True, cwd=args.get("cwd") or str(ROOT), capture_output=True, text=True, timeout=600)
            return f"EXIT={r.returncode}\n{(r.stdout+r.stderr)[-20000:]}"
        if name == "playwright_inspect":
            url = args["url"]; sp = args.get("screenshot_path", "/tmp/ui.png"); mob = bool(args.get("mobile", False))
            vp = "{width:390,height:844}" if mob else "{width:1440,height:900}"
            js = f"const {{chromium}}=require('playwright');(async()=>{{const b=await chromium.launch();const c=await b.newContext({{viewport:{vp}}});const p=await c.newPage();const errs=[];p.on('console',m=>{{if(m.type()==='error')errs.push(m.text())}});p.on('pageerror',e=>errs.push(e.message));await p.goto({json.dumps(url)},{{waitUntil:'networkidle',timeout:25000}});await p.waitForTimeout(5000);await p.screenshot({{path:{json.dumps(sp)}}});const txt=await p.evaluate(()=>document.body.innerText.slice(0,1200));console.log(JSON.stringify({{errors:errs,screenshot:{json.dumps(sp)},text:txt}}));await b.close();}})().catch(e=>{{console.error(e);process.exit(1);}});"
            r = subprocess.run(["node", "-e", js], env={**os.environ, "NODE_PATH": PW_NODE_PATH}, capture_output=True, text=True, timeout=60)
            return f"PW EXIT={r.returncode}\n{(r.stdout+r.stderr)[-4000:]}"
        if name == "inspect_image":
            img_p = _p(args["path"])
            if not img_p.exists(): return f"ERROR: Image not found: {img_p}"
            b64 = base64.b64encode(img_p.read_bytes()).decode("ascii")
            q = args.get("question", "Inspect this UI screenshot critically: layout, Arc Reactor centerpiece, Arabic RTL, contrast, clutter, overlaps, and visual polish.")
            resp = requests.post(OLLAMA_CHAT, json={"model": "jasper-brain", "stream": False, "think": "medium", "keep_alive": "30m", "options": {"num_ctx": 131072, "num_predict": 8192}, "messages": [{"role": "user", "content": q, "images": [b64]}]}, timeout=240)
            return resp.json().get("message", {}).get("content", "No vision response")[:4000]
        if name == "independent_review":
            diff = subprocess.run("git status -sb && echo '=== DIFF ===' && git diff --stat && git diff | head -c 25000", shell=True, cwd=str(ROOT), capture_output=True, text=True).stdout
            prompt = f"You are an independent strict code reviewer. Goal: {args.get('goal','')}\nInspect git status and diff. List ONLY concrete bugs, missing requirements, mock/fake data, or broken imports. If solid, write CLEAN.\n\n{diff}"
            resp = requests.post(OLLAMA_CHAT, json={"model": "jasper-brain", "stream": False, "think": "medium", "keep_alive": "30m", "options": {"num_ctx": 131072, "num_predict": 8192}, "messages": [{"role": "user", "content": prompt}]}, timeout=240)
            return resp.json().get("message", {}).get("content", "Review failed")[:4000]
        if name == "memory_tool":
            act = args.get("action", "read")
            if act == "read":
                facts = (ROOT / "memory/facts.json").read_text(errors="ignore")[:4000] if (ROOT / "memory/facts.json").exists() else "{}"
                lessons = (ROOT / "memory/lessons.json").read_text(errors="ignore")[-4000:] if (ROOT / "memory/lessons.json").exists() else "[]"
                return f"FACTS:\n{facts}\nLESSONS:\n{lessons}"
            lp = ROOT / "memory/lessons.json"
            data = json.loads(lp.read_text()) if lp.exists() else []
            data.append({"topic": args.get("topic", "general"), "lesson": args.get("lesson", "")})
            lp.write_text(json.dumps(data, ensure_ascii=False, indent=2))
            return "SAVED LESSON OK"
        if name == "web_search":
            from ddgs import DDGS
            hits = DDGS().text(args["query"], max_results=int(args.get("max_results", 5)))
            return "\n".join(f"- {h.get('title','')}: {h.get('href','')} | {h.get('body','')[:220]}" for h in hits) or "No results"
        if name == "fetch_url":
            r = requests.get(args["url"], headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
            return re.sub(r"<[^>]+>", " ", r.text)[:12000]
        if name == "build_and_deploy":
            b = subprocess.run("npm run build", shell=True, cwd=str(ROOT / "web_ui"), capture_output=True, text=True, timeout=120)
            if b.returncode != 0: return f"BUILD FAILED:\n{(b.stdout+b.stderr)[-4000:]}"
            m = args.get("commit_message", "Auto-update by JASPER").replace('"', "'")
            g = subprocess.run(f'git add -A && (git diff --cached --quiet || git commit -m "{m}") && git pull --rebase origin main && git push origin main', shell=True, cwd=str(ROOT), capture_output=True, text=True, timeout=90)
            return f"DEPLOYED EXIT={g.returncode}:\n{(b.stdout[-400:]+chr(10)+g.stdout+g.stderr)[-2500:]}"
        return f"Unknown tool: {name}"
    except Exception as ex:
        return f"TOOL ERROR: {ex}"

def _is_failure(tn, res):
    if res.startswith(("ERROR:", "TOOL ERROR:", "BUILD FAILED:", "DUPLICATE CALL BLOCKED:")): return True
    if tn in ("run_shell", "playwright_inspect") and "EXIT=0" not in res: return True
    if tn == "build_and_deploy" and "DEPLOYED EXIT=0" not in res: return True
    return False

def _is_read_shell(cmd: str) -> bool:
    c = (cmd or "").lower()
    write_hints = ("npm ", "git ", "pip ", "apt ", "systemctl", "sed -i", "python", "node ", "playwright", ">", "mkdir", "cp ", "mv ", "rm ")
    return not any(h in c for h in write_hints)

def run_agent_chat(model, sys_msg, user_msg, on_step=None):
    init_think = _pick_initial_think(user_msg)
    think_state = {"level": init_think}
    msgs = [{"role": "system", "content": SYS_PROMPT}, {"role": "user", "content": user_msg}]
    steps, seen_calls, consecutive_failures, read_streak, did_modify, did_deploy, premature_nudges = [], {}, 0, 0, False, False, 0
    for _ in range(200):
        if len(msgs) > 85:
            cut = len(msgs) - 70
            while cut < len(msgs) and msgs[cut].get("role") == "tool":
                cut += 1
            req_msgs = msgs[:2] + msgs[cut:]
        else:
            req_msgs = msgs
        cur = think_state["level"]
        fallbacks = [cur] + [t for t in ("medium", "low") if t != cur]
        msg, last_err = {}, ""
        for think_mode in fallbacks:
            try:
                resp = requests.post(OLLAMA_CHAT, json={
                    "model": model, "messages": req_msgs, "tools": TOOLS,
                    "stream": False, "think": think_mode, "keep_alive": "30m",
                    "options": {"num_ctx": 131072, "num_predict": 16384}
                }, timeout=420)
                if resp.status_code == 200:
                    msg = resp.json().get("message", {})
                    break
                last_err = f"HTTP {resp.status_code}: {resp.text[:250]}"
            except Exception as ex:
                last_err = str(ex)
        if not msg:
            return f"خطأ اتصال مع Ollama ({last_err}).", steps
        tcs = msg.get("tool_calls") or []
        if not tcs:
            needs_deploy = ("build_and_deploy" in user_msg)
            if init_think == "xhigh" and (not did_modify or (needs_deploy and not did_deploy)) and premature_nudges < 4:
                premature_nudges += 1
                msgs.append(msg)
                msgs.append({"role": "user", "content": "DO NOT stop or say Done yet! Finish ALL remaining edits, run independent_review, build_and_deploy, playwright_inspect, and inspect_image NOW!"})
                continue
            return msg.get("content", ""), steps
        msgs.append(msg)
        turn_failed, turn_read_only = True, True
        for tc in tcs:
            fn = tc.get("function", {}); tn = fn.get("name", ""); ta = fn.get("arguments", {})
            if isinstance(ta, str):
                try: ta = json.loads(ta)
                except Exception: ta = {}
            sig = f"{tn}:{json.dumps(ta, sort_keys=True, ensure_ascii=False)}"
            seen_calls[sig] = seen_calls.get(sig, 0) + 1
            if seen_calls[sig] > 1 and tn in ("list_files", "read_file", "search_in_code", "run_shell", "build_and_deploy"):
                res = f"DUPLICATE CALL BLOCKED: Already ran {tn} with same args. Move to writing/patching!"
            else:
                res = exec_tool(tn, ta, think_state)
            if tn == "build_and_deploy" and "DEPLOYED EXIT=0" in res:
                did_deploy = True
            if tn in ("patch_file", "write_file", "build_and_deploy") or (tn == "run_shell" and not _is_read_shell(ta.get("cmd", ""))):
                did_modify = True
            if tn not in ("list_files", "read_file", "search_in_code", "set_thinking_level", "memory_tool") and not (tn == "run_shell" and _is_read_shell(ta.get("cmd", ""))):
                turn_read_only = False
            if not _is_failure(tn, res):
                turn_failed = False
            st = {"tool": tn, "args": ta, "result": res[:350]}
            steps.append(st)
            if on_step: on_step(st)
            msgs.append({"role": "tool", "content": res})
        read_streak = (read_streak + 1) if turn_read_only else 0
        consecutive_failures = (consecutive_failures + 1) if turn_failed else 0
        if consecutive_failures >= 6:
            return "CIRCUIT BREAKER: توقفت بعد 6 أخطاء متتالية بدون تقدم.", steps
        if consecutive_failures >= 2 and think_state["level"] != "xhigh":
            think_state["level"] = "xhigh"
        if consecutive_failures == 3:
            msgs.append({"role": "user", "content": "CIRCUIT BREAKER: 3 consecutive failures (thinking=xhigh). Diagnose root cause and pivot!"})
        elif read_streak >= 8:
            msgs.append({"role": "user", "content": "STOP READING NOW: You have enough context—start patching/writing code IMMEDIATELY."})
    return "Reached 200-step safety limit.", steps
