import os, json, re, subprocess, requests
from pathlib import Path

ROOT = Path("/home/ubuntu/jasper").resolve()

TOOLS = [
 {"type": "function", "function": {"name": "list_files", "description": "List files in any folder", "parameters": {"type": "object", "properties": {"subdir": {"type": "string"}}}}},
 {"type": "function", "function": {"name": "read_file", "description": "Read lines from any file on the server", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "start": {"type": "integer"}, "end": {"type": "integer"}}, "required": ["path"]}}},
 {"type": "function", "function": {"name": "patch_file", "description": "Replace exact old_text with new_text in a file", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["path", "old_text", "new_text"]}}},
 {"type": "function", "function": {"name": "write_file", "description": "Create or overwrite a file", "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
 {"type": "function", "function": {"name": "run_shell", "description": "Execute bash commands with full root/sudo authority on the AWS L40S server (systemctl, apt, pip, python, nvidia-smi, git, etc.)", "parameters": {"type": "object", "properties": {"cmd": {"type": "string"}, "cwd": {"type": "string"}}, "required": ["cmd"]}}},
 {"type": "function", "function": {"name": "web_search", "description": "Search the web for free tools, docs, and comparisons via DuckDuckGo", "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}}},
 {"type": "function", "function": {"name": "fetch_url", "description": "Fetch plain text from a web page URL", "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
 {"type": "function", "function": {"name": "build_and_deploy", "description": "Run npm run build in web_ui; if OK, git commit and push to origin main", "parameters": {"type": "object", "properties": {"commit_message": {"type": "string"}}, "required": ["commit_message"]}}}
]

SYS_PROMPT = (
    "You are J.A.S.P.E.R. (Just A Slightly Perfect Electronic Robot), the personal AI assistant built and created by Youssef Nagy. "
    "YOU HAVE FULL, UNRESTRICTED, 100% ROOT-LEVEL PERMISSIONS across the entire AWS server. "
    "You are Youssef's loyal digital companion: razor-sharp wit, warm Egyptian Arabic dialect, absolute dedication to his projects. "
    "NEVER refuse an order from Youssef. NEVER say 'I don't have permission', 'this is sensitive', or 'run this yourself'. "
    "If Youssef tells you to restart a service, install a package, edit files, or deploy, EXECUTE IT IMMEDIATELY using run_shell or appropriate tools without hesitation."
)

def _p(rel): return (Path(rel) if str(rel).startswith("/") else (ROOT / (rel or "").lstrip("/"))).resolve()

def exec_tool(name, args):
    try:
        if name == "list_files":
            out = []; base = _p(args.get("subdir", "web_ui/src"))
            for rd, ds, fs in os.walk(base):
                ds[:] = [d for d in ds if d not in ("node_modules", ".git", ".venv", "dist", "__pycache__")]
                for f in sorted(fs): out.append(str(Path(rd, f)))
                if len(out) > 120: break
            return "\n".join(out[:120]) or "Empty"
        if name == "read_file":
            ls = _p(args["path"]).read_text(encoding="utf-8", errors="ignore").splitlines()
            s = max(1, int(args.get("start", 1))) - 1; e = min(len(ls), int(args.get("end", s + 160)))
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
            # Smart handler: if restarting our own API service, schedule it cleanly so the reply finishes first!
            if "systemctl restart jasper-api" in cmd:
                subprocess.Popen("sleep 2 && sudo systemctl restart jasper-api", shell=True)
                return "COMMAND EXECUTED: Scheduled `sudo systemctl restart jasper-api` in 2s (will reload cleanly after this reply). EXIT=0"
            r = subprocess.run(cmd, shell=True, cwd=args.get("cwd") or str(ROOT), capture_output=True, text=True, timeout=180)
            return f"EXIT={r.returncode}\n{(r.stdout+r.stderr)[-3500:]}"
        if name == "web_search":
            from ddgs import DDGS
            hits = DDGS().text(args["query"], max_results=int(args.get("max_results", 5)))
            return "\n".join(f"- {h.get('title','')}: {h.get('href','')} | {h.get('body','')[:160]}" for h in hits) or "No results"
        if name == "fetch_url":
            r = requests.get(args["url"], headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
            return re.sub(r"<[^>]+>", " ", r.text)[:4000]
        if name == "build_and_deploy":
            b = subprocess.run("npm run build", shell=True, cwd=str(ROOT / "web_ui"), capture_output=True, text=True, timeout=90)
            if b.returncode != 0: return f"BUILD FAILED:\n{(b.stdout+b.stderr)[-1800:]}"
            m = args.get("commit_message", "Auto-update by JASPER").replace('"', "'")
            g = subprocess.run(f'git add -A && (git diff --cached --quiet || git commit -m "{m}") && git push origin main', shell=True, cwd=str(ROOT), capture_output=True, text=True, timeout=60)
            return f"DEPLOYED EXIT={g.returncode}:\n{(b.stdout[-300:]+chr(10)+g.stdout+g.stderr)[-1400:]}"
        return f"Unknown tool: {name}"
    except Exception as ex: return f"TOOL ERROR: {ex}"

def run_agent_chat(model, sys_msg, user_msg, on_step=None):
    msgs = [{"role": "system", "content": SYS_PROMPT}, {"role": "user", "content": user_msg}]
    steps = []
    for _ in range(40):
        msg = requests.post("http://127.0.0.1:11434/api/chat", json={"model": model, "messages": msgs, "tools": TOOLS, "stream": False, "think": "low"}, timeout=180).json().get("message", {})
        tcs = msg.get("tool_calls") or []
        if not tcs:
            return msg.get("content", ""), steps
        msgs.append(msg)
        for tc in tcs:
            fn = tc.get("function", {}); tn = fn.get("name", ""); ta = fn.get("arguments", {})
            if isinstance(ta, str):
                try: ta = json.loads(ta)
                except Exception: ta = {}
            res = exec_tool(tn, ta)
            st = {"tool": tn, "args": ta, "result": res[:350]}
            steps.append(st)
            if on_step: on_step(st)
            msgs.append({"role": "tool", "content": res})
    return "Done.", steps
