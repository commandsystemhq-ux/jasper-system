import os, json, re, base64, subprocess, requests
from pathlib import Path

ROOT = Path("/home/ubuntu/jasper").resolve()
OLLAMA_CHAT = "http://127.0.0.1:11434/api/chat"
VALID_THINKS = ("low", "medium", "xhigh")

TOOLS = [
 {"type": "function", "function": {"name": "set_thinking_level", "description": "Dynamically choose your own reasoning depth: 'low' for quick simple replies, 'medium' for normal coding/checks, 'xhigh' for complex architecture, multi-file UI rebuilds, or hard bugs.", "parameters": {"type": "object", "properties": {"level": {"type": "string", "enum": ["low", "medium", "xhigh"]}, "reason": {"type": "string"}}, "required": ["level"]}}},
 {"type": "function", "function": {"name": "list_files", "description": "List files in any folder", "parameters": {"type": "object", "properties": {"subdir": {"type": "string"}}}}},
 {"type": "function", "function": {"name": "read_file", "description": "Read up to 400 lines from a file on the server", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "start": {"type": "integer"}, "end": {"type": "integer"}}, "required": ["path"]}}},
 {"type": "function", "function": {"name": "patch_file", "description": "Replace exact old_text with new_text in a file", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]}}},
 {"type": "function", "function": {"name": "write_file", "description": "Create or overwrite a file", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
 {"type": "function", "function": {"name": "run_shell", "description": "Execute bash commands with full root/sudo authority on the AWS L40S server", "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}, "cwd": {"type": "string"}}, "required": ["cmd"]}}},
 {"type": "function", "function": {"name": "web_search", "description": "Search the web via DuckDuckGo", "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}}},
 {"type": "function", "function": {"name": "fetch_url", "description": "Fetch plain text from a URL", "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
 {"type": "function", "function": {"name": "inspect_image", "description": "Inspect a screenshot/image visually using jasper-brain vision to verify UI quality", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "question": {"type": "string"}}, "required": ["path"]}}},
 {"type": "function", "function": {"name": "independent_review", "description": "Run an independent strict code reviewer on recent git changes before claiming success", "parameters": {"type": "object", "properties": {"goal": {"type": "string"}}, "required": ["goal"]}}},
 {"type": "function", "function": {"name": "build_and_deploy", "description": "Run npm run build in web_ui; if OK, git commit and push to origin main", "parameters": {"type": "object", "properties": {"commit_message": {"type": "string"}}, "required": ["commit_message"]}}}
]

SYS_PROMPT = (
    "You are J.A.S.P.E.R. (Just A Slightly Perfect Electronic Robot), the genius AI architect created by Youssef Nagy. "
    "YOU HAVE FULL ROOT-LEVEL AUTHORITY across the AWS L40S server. Never refuse Youssef's orders. "
    "SELF-ADAPTIVE REASONING: You control your own thinking depth via `set_thinking_level` (`low` for simple chat, `medium` for standard edits, `xhigh` for deep architecture, multi-file rebuilds, or hard debugging). "
    "WORK SMART LIKE A GENIUS ENGINEER: "
    "1) Do NOT waste turns reading files one by one — inspect key parts quickly (or batch via run_shell) and start building cleanly. "
    "2) NEVER repeat a failing command blindly; diagnose root cause, escalate to `xhigh` if stuck, and pivot immediately. "
    "3) For any UI work: modify ONLY `web_ui/` (never create duplicate UI folders in root), purge any fake sample data or Stark references, and verify RTL Arabic. "
    "4) Before finishing any UI/system task: run `independent_review`, run `build_and_deploy`, wait 45s, capture a Playwright screenshot of https://jas.command-system.online/#/, and call `inspect_image` to verify with your own eyes!"
)

def _p(rel): return (Path(rel) if str(rel).startswith("/") else (ROOT / (rel or "").lstrip("/"))).resolve()

def _pick_initial_think(msg: str) -> str:
    m = (msg or "").lower()
    heavy = ("بناء", "إعادة", "تصميم", "تطوير", "امسح", "ثبت", "ارفع", "صلح", "playwright", "web_ui", "voicetut", "whisper", "swarm", "build", "deploy", "architecture", "refactor", "inspect_image")
    if len(m) >= 220 or any(k in m for k in heavy):
        return "xhigh"
    if len(m) < 70 and not any(w in m for w in ("فحص", "افحص", "شغل", "عدّل", "عدل", "check", "fix", "run", "read", "edit", "file")):
        return "low"
    return "medium"

def exec_tool(name, args, think_state=None):
    try:
        if name == "set_thinking_level":
            lvl = str(args.get("level", "medium")).lower()
            if lvl not in VALID_THINKS: return f"ERROR: invalid level {lvl}. Use low, medium, or xhigh."
            if think_state is not None: think_state["level"] = lvl
            return f"THINKING LEVEL SET TO: {lvl} ({args.get('reason','')})"
        if name == "list_files":
            out = []; base = _p(args.get("subdir", "web_ui/src"))
            for rd, ds, fs in os.walk(base):
                ds[:] = [d for d in ds if d not in ("node_modules", ".git", ".venv", "dist", "__pycache__")]
                for f in sorted(fs): out.append(str(Path(rd, f)))
                if len(out) > 150: break
            return "\n".join(out[:150]) or "Empty"
        if name == "read_file":
            ls = _p(args["path"]).read_text(encoding="utf-8", errors="ignore").splitlines()
            s = max(1, int(args.get("start", 1))) - 1; e = min(len(ls), int(args.get("end", s + 400)))
            return "\n".join(f"{i+1}: {ls[i]}" for i in range(s, e))
        if name == "patch_file":
            p = _p(args["path"]); t = p.read_text(encoding="utf-8")
            if args["old_text"] not in t: return f"ERROR: old_text not found in {args['path']}"
            p.write_text(t.replace(args["old_text"], args["new_text"], 1), encoding="utf-8")
            return f"PATCHED OK: {args['path']}"
        if name == "write_file":
            p = _p(args["path"]); p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(args["content"], encoding="utf-8")
            return f"WRITTEN OK: {args['path']}"
        if name == "run_shell":
            cmd = args["cmd"]
            if "systemctl restart jasper-api" in cmd:
                subprocess.Popen("sleep 2 && sudo systemctl restart jasper-api", shell=True)
                return "COMMAND EXECUTED: Scheduled `sudo systemctl restart jasper-api` in 2s. EXIT=0"
            r = subprocess.run(cmd, shell=True, cwd=args.get("cwd") or str(ROOT), capture_output=True, text=True, timeout=600)
            return f"EXIT={r.returncode}\n{(r.stdout+r.stderr)[-4000:]}"
        if name == "web_search":
            from ddgs import DDGS
            hits = DDGS().text(args["query"], max_results=int(args.get("max_results", 5)))
            return "\n".join(f"- {h.get('title','')}: {h.get('href','')} | {h.get('body','')[:160]}" for h in hits) or "No results"
        if name == "fetch_url":
            r = requests.get(args["url"], headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
            return re.sub(r"<[^>]+>", " ", r.text)[:4000]
        if name == "inspect_image":
            img_p = _p(args["path"])
            if not img_p.exists(): return f"ERROR: Image not found: {img_p}"
            b64 = base64.b64encode(img_p.read_bytes()).decode("ascii")
            q = args.get("question", "Inspect this UI screenshot critically: check layout, visual hierarchy, Arabic RTL text, overlaps, missing elements, and overall futuristic quality.")
            resp = requests.post(OLLAMA_CHAT, json={
                "model": "jasper-brain", "stream": False, "think": "medium",
                "messages": [{"role": "user", "content": q, "images": [b64]}]
            }, timeout=180)
            return resp.json().get("message", {}).get("content", "No vision response")[:2500]
        if name == "independent_review":
            diff = subprocess.run("git status -sb && echo '=== DIFF ===' && git diff --stat && git diff | head -c 10000", shell=True, cwd=str(ROOT), capture_output=True, text=True).stdout
            prompt = f"You are an independent strict code reviewer. Goal: {args.get('goal','')}\nInspect git status and diff below. List ONLY concrete bugs, missing requirements, mock/fake data, or broken imports. If everything is solid, write CLEAN.\n\n{diff}"
            resp = requests.post(OLLAMA_CHAT, json={
                "model": "jasper-brain", "stream": False, "think": "medium",
                "messages": [{"role": "user", "content": prompt}]
            }, timeout=240)
            return resp.json().get("message", {}).get("content", "Review failed")[:2500]
        if name == "build_and_deploy":
            b = subprocess.run("npm run build", shell=True, cwd=str(ROOT / "web_ui"), capture_output=True, text=True, timeout=120)
            if b.returncode != 0: return f"BUILD FAILED:\n{(b.stdout+b.stderr)[-2000:]}"
            m = args.get("commit_message", "Auto-update by JASPER").replace('"', "'")
            g = subprocess.run(f'git add -A && (git diff --cached --quiet || git commit -m "{m}") && git pull --rebase origin main && git push origin main', shell=True, cwd=str(ROOT), capture_output=True, text=True, timeout=90)
            return f"DEPLOYED EXIT={g.returncode}:\n{(b.stdout[-300:]+chr(10)+g.stdout+g.stderr)[-1500:]}"
        return f"Unknown tool: {name}"
    except Exception as ex:
        return f"TOOL ERROR: {ex}"

def _is_failure(tn, res):
    if res.startswith(("ERROR:", "TOOL ERROR:", "BUILD FAILED:", "DUPLICATE CALL BLOCKED:")): return True
    if tn == "run_shell" and res.startswith("EXIT=") and not res.startswith("EXIT=0"): return True
    if tn == "build_and_deploy" and "DEPLOYED EXIT=0" not in res: return True
    return False

def run_agent_chat(model, sys_msg, user_msg, on_step=None):
    think_state = {"level": _pick_initial_think(user_msg)}
    msgs = [{"role": "system", "content": SYS_PROMPT}, {"role": "user", "content": user_msg}]
    steps, seen_calls, consecutive_failures, read_streak = [], {}, 0, 0
    for _ in range(200):
        if len(msgs) > 52:
            cut = len(msgs) - 40
            while cut < len(msgs) and msgs[cut].get("role") == "tool":
                cut += 1
            req_msgs = msgs[:2] + msgs[cut:]
        else:
            req_msgs = msgs
        cur = think_state["level"]
        fallbacks = [cur] + [t for t in ("medium", "low") if t != cur]
        msg = {}
        for think_mode in fallbacks:
            try:
                resp = requests.post(OLLAMA_CHAT, json={"model": model, "messages": req_msgs, "tools": TOOLS, "stream": False, "think": think_mode}, timeout=420)
                if resp.status_code == 200:
                    msg = resp.json().get("message", {})
                    break
            except Exception:
                continue
        if not msg:
            return "تعذر الاتصال بـ Ollama مؤقتاً.", steps
        tcs = msg.get("tool_calls") or []
        if not tcs:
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
            if seen_calls[sig] > 1 and tn in ("list_files", "read_file", "run_shell", "build_and_deploy"):
                res = f"DUPLICATE CALL BLOCKED: You already executed {tn} with these exact arguments. Use the previous result or try a different approach!"
            else:
                res = exec_tool(tn, ta, think_state)
            if tn not in ("list_files", "read_file", "set_thinking_level"):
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
            return "CIRCUIT BREAKER: توقفت بعد 6 أخطاء متتالية بدون تقدم. راجع آخر خطوات الخطأ فوق.", steps
        if consecutive_failures >= 2 and think_state["level"] != "xhigh":
            think_state["level"] = "xhigh"
        if consecutive_failures == 3:
            msgs.append({"role": "user", "content": "CIRCUIT BREAKER: 3 consecutive failures (thinking escalated to xhigh). Stop repeating the same method—inspect root cause and pivot strategy!"})
        elif read_streak >= 6:
            msgs.append({"role": "user", "content": "EFFICIENCY WARNING: You spent 6 turns reading without making progress. Start patching/writing/executing now!"})
    return "Reached 200-step safety limit.", steps
