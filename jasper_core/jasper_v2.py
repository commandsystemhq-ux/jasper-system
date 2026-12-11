import os, json, time, signal, socket, shutil, base64, subprocess, urllib.request, requests
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from kaggle_secrets import UserSecretsClient
from openai import OpenAI
from ddgs import DDGS
from playwright.sync_api import sync_playwright

GITHUB_USER = "commandsystemhq-ux"
GITHUB_REPO = "jasper-system"
BASE_DIR = "/kaggle/working/jasper"
WORKSPACE = f"{BASE_DIR}/workspace"
MEMORY_DIR = f"{BASE_DIR}/memory"
LOGS_DIR = f"{BASE_DIR}/logs"

FACTS_FILE = f"{MEMORY_DIR}/facts.json"
LESSONS_FILE = f"{MEMORY_DIR}/lessons.json"
CONVERSATIONS_FILE = f"{MEMORY_DIR}/conversations.jsonl"
TRACES_FILE = f"{LOGS_DIR}/success_traces.jsonl"
SPEC_FILE = f"{WORKSPACE}/SPEC.md"
PLAN_FILE = f"{WORKSPACE}/PLAN.json"

for d in [WORKSPACE, MEMORY_DIR, LOGS_DIR, f"{BASE_DIR}/jasper_core"]:
    os.makedirs(d, exist_ok=True)

client = OpenAI(base_url="http://127.0.0.1:11434/v1", api_key="jasper")
SERVER_PROCS = {}

def ensure_jasper_server():
    os.makedirs("/tmp/ollama_models", exist_ok=True)
    os.environ["OLLAMA_MODELS"] = "/tmp/ollama_models"
    if shutil.which("ollama") is None:
        print("⬇️ جاري تثبيت Ollama...")
        subprocess.run("apt-get update -qq && apt-get install -y -qq zstd > /dev/null", shell=True, check=True)
        subprocess.run("curl -fsSL https://ollama.com/install.sh | sh", shell=True, check=True)

    def is_up():
        try:
            with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as r:
                return json.loads(r.read().decode())
        except Exception:
            return None

    tags = is_up()
    if tags is None:
        print("🔄 جاري تشغيل سيرفر Ollama...")
        log_f = open("/tmp/ollama.log", "w")
        subprocess.Popen(["ollama", "serve"], env=os.environ.copy(), stdout=log_f, stderr=log_f)
        for _ in range(30):
            tags = is_up()
            if tags is not None:
                break
            time.sleep(1)

    if tags is None:
        raise RuntimeError("❌ فشل تشغيل Ollama! راجع /tmp/ollama.log")

    models = [m["name"] for m in tags.get("models", [])]
    if not any("jasper-brain" in m for m in models):
        if not any("qwen3.8:27b" in m for m in models):
            print("🧠 جاري تحميل qwen3.8:27b...")
            subprocess.run(["ollama", "pull", "qwen3.8:27b"], env=os.environ.copy(), check=True)
        modelfile = (
            "FROM qwen3.8:27b\nPARAMETER num_ctx 32768\nPARAMETER temperature 0.2\n"
            'SYSTEM "You are JASPER (Just A Slightly Perfect Electronic Robot), built for Youssef. '
            'Be direct, practical, slightly witty, and ALWAYS verify code and facts using your tools instead of guessing."\n'
        )
        with open("/tmp/Modelfile", "w") as f:
            f.write(modelfile)
        subprocess.run(["ollama", "create", "jasper-brain", "-f", "/tmp/Modelfile"], env=os.environ.copy(), check=True)
    print("✅ Ollama وعقل jasper-brain شغالين وجاهزين!")

def safe_path(filename: str) -> str:
    real_ws = os.path.realpath(WORKSPACE)
    path = os.path.realpath(os.path.join(real_ws, filename))
    if path != real_ws and not path.startswith(real_ws + os.sep):
        raise ValueError("ممنوع الخروج بره مساحة عمل JASPER!")
    return path

def list_files() -> str:
    found = []
    for root, _, files in os.walk(WORKSPACE):
        for fn in files:
            found.append(os.path.relpath(os.path.join(root, fn), WORKSPACE))
    return json.dumps(found, ensure_ascii=False)

def search_in_code(keyword: str) -> str:
    print(f"🔎 [بحث في الأكواد]: {keyword}")
    hits = []
    for root, _, files in os.walk(WORKSPACE):
        for fn in files:
            fp = os.path.join(root, fn)
            try:
                with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                    for i, line in enumerate(f, 1):
                        if keyword.lower() in line.lower():
                            hits.append(f"{os.path.relpath(fp, WORKSPACE)}:{i}: {line.strip()}")
            except Exception:
                pass
    return "\n".join(hits[:40]) or "مفيش نتايج مطابقة."

def read_file(filename: str) -> str:
    print(f"📖 [قراءة ملف]: {filename}")
    with open(safe_path(filename), "r", encoding="utf-8") as f:
        return f.read()

def read_file_lines(filename: str, start_line: int = 1, end_line: int = 120) -> str:
    print(f"📄 [قراءة بأرقام الأسطر]: {filename} ({start_line}-{end_line})")
    with open(safe_path(filename), "r", encoding="utf-8") as f:
        lines = f.readlines()
    start, end = max(1, start_line), min(len(lines), end_line)
    return f"Total lines: {len(lines)}\n" + "\n".join(f"{i}: {lines[i-1].rstrip()}" for i in range(start, end + 1))

def write_file(filename: str, content: str) -> str:
    print(f"📝 [كتابة ملف]: {filename}")
    path = safe_path(filename)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return f"تم حفظ {filename} بنجاح."

def patch_file(filename: str, old_text: str, new_text: str) -> str:
    print(f"🩹 [تعديل جراحي في]: {filename}")
    path = safe_path(filename)
    with open(path, "r", encoding="utf-8") as f:
        text = f.read()
    if old_text not in text:
        return "ERROR: النص المطلوب استبداله مش موجود بالظبط. اقرأ الملف الأول."
    with open(path, "w", encoding="utf-8") as f:
        f.write(text.replace(old_text, new_text, 1))
    return f"تم تعديل {filename} بنجاح."

def run_shell(command: str) -> str:
    print(f"💻 [تيرمينال JASPER]: {command}")
    try:
        res = subprocess.run(command, shell=True, cwd=WORKSPACE, capture_output=True, text=True, timeout=60)
        return f"EXIT_CODE: {res.returncode}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
    except subprocess.TimeoutExpired:
        return "ERROR: الأمر عدى 60 ثانية واتوقف!"

def lint_and_test(target: str = ".") -> str:
    print(f"🔍 [فحص VS Code - Ruff & Pytest]: {target}")
    rel = os.path.relpath(safe_path(target), WORKSPACE)
    ruff_res = subprocess.run(["ruff", "check", rel], cwd=WORKSPACE, capture_output=True, text=True, timeout=30)
    test_res = subprocess.run(["python3", "-m", "pytest", "-q"], cwd=WORKSPACE, capture_output=True, text=True, timeout=45)
    return (
        f"=== RUFF LINT (exit {ruff_res.returncode}) ===\n{ruff_res.stdout or 'No lint issues!'}{ruff_res.stderr}\n"
        f"=== PYTEST (exit {test_res.returncode}) ===\n{test_res.stdout}{test_res.stderr}"
    )

def web_search(query: str) -> str:
    print(f"🌐 [بحث على الويب]: {query}")
    return json.dumps(DDGS().text(query, max_results=5), ensure_ascii=False, indent=2)

def _pw_browse(url: str, screenshot_name: str = ""):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page()
        page.goto(url, timeout=25000, wait_until="domcontentloaded")
        page.wait_for_timeout(1200)
        title, text = page.title(), page.inner_text("body")[:5000]
        shot_msg = ""
        if screenshot_name:
            page.screenshot(path=safe_path(screenshot_name), full_page=False)
            shot_msg = f"\n📸 Screenshot saved: {screenshot_name}"
        browser.close()
        return f"TITLE: {title}{shot_msg}\n\nCONTENT:\n{text}"

def browse_page(url: str, screenshot_name: str = "") -> str:
    print(f"🎭 [Playwright بيزور]: {url}")
    with ThreadPoolExecutor(max_workers=1) as ex:
        return ex.submit(_pw_browse, url, screenshot_name).result()

def _pw_interact(url: str, actions: list, screenshot_name: str = ""):
    console_errors, page_errors, http_errors = [], [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        page = browser.new_page()
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: page_errors.append(str(e)))
        page.on("response", lambda r: http_errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        page.goto(url, timeout=25000, wait_until="domcontentloaded")
        page.wait_for_timeout(1000)
        log = []
        for act in actions:
            t = act.get("type", "")
            try:
                if t == "click":
                    page.locator(act["selector"]).first.click(timeout=5000); log.append(f"Clicked {act['selector']}")
                elif t == "click_text":
                    page.get_by_text(act["text"]).first.click(timeout=5000); log.append(f"Clicked text '{act['text']}'")
                elif t == "fill":
                    page.locator(act["selector"]).first.fill(str(act["value"]), timeout=5000); log.append(f"Filled {act['selector']}")
                elif t == "press":
                    page.locator(act["selector"]).first.press(act["key"], timeout=5000); log.append(f"Pressed {act['key']}")
                elif t == "scroll":
                    page.mouse.wheel(0, int(act.get("y", 800))); log.append("Scrolled")
                elif t == "wait":
                    page.wait_for_timeout(int(act.get("ms", 1000)))
            except Exception as e:
                log.append(f"ACTION ERROR ({act}): {e}")
            page.wait_for_timeout(400)
        text = page.inner_text("body")[:5000]
        shot_msg = ""
        if screenshot_name:
            page.screenshot(path=safe_path(screenshot_name), full_page=False)
            shot_msg = f"Screenshot saved: {screenshot_name}"
        browser.close()
        return json.dumps({"actions_log": log, "console_errors": console_errors, "page_errors": page_errors, "http_errors": http_errors, "screenshot": shot_msg, "visible_text": text}, ensure_ascii=False, indent=2)

def interact_page(url: str, actions: list, screenshot_name: str = "") -> str:
    print(f"🖱️ [Playwright بيتفاعل مع الموقع]: {url} ({len(actions)} خطوات)")
    with ThreadPoolExecutor(max_workers=1) as ex:
        return ex.submit(_pw_interact, url, actions, screenshot_name).result()

def inspect_image(filename: str, question: str = "Describe everything you see in detail.") -> str:
    print(f"👁️ [JASPER بيبص بعينه على]: {filename}")
    with open(safe_path(filename), "rb") as f:
        b64 = base64.b64encode(f.read()).decode("utf-8")
    r = requests.post("http://127.0.0.1:11434/api/chat", json={"model": "jasper-brain", "messages": [{"role": "user", "content": question, "images": [b64]}], "stream": False, "think": False}, timeout=120)
    r.raise_for_status()
    return r.json()["message"]["content"]

def save_lesson(topic: str, lesson: str) -> str:
    print(f"🧠 [حفظ درس جديد]: {topic}")
    lessons = json.load(open(LESSONS_FILE, "r", encoding="utf-8")) if os.path.exists(LESSONS_FILE) else []
    lessons.append({"topic": topic, "lesson": lesson, "date": datetime.now().isoformat()})
    json.dump(lessons, open(LESSONS_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return "تم حفظ الدرس في الذاكرة الدائمة بنجاح!"

def save_fact(key: str, value: str) -> str:
    print(f"📌 [حفظ حقيقة]: {key}")
    facts = json.load(open(FACTS_FILE, "r", encoding="utf-8")) if os.path.exists(FACTS_FILE) else {}
    facts[key] = value
    json.dump(facts, open(FACTS_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return f"تم حفظ '{key}' في facts.json."

def load_relevant_memory(prompt: str) -> str:
    facts = json.load(open(FACTS_FILE, "r", encoding="utf-8")) if os.path.exists(FACTS_FILE) else {}
    lessons = json.load(open(LESSONS_FILE, "r", encoding="utf-8")) if os.path.exists(LESSONS_FILE) else []
    words = set(prompt.lower().split())
    scored = sorted(lessons, key=lambda x: sum(1 for w in words if w in (x["topic"] + " " + x["lesson"]).lower()), reverse=True)[:5]
    return f"FACTS:\n{json.dumps(facts, ensure_ascii=False)}\n\nRELEVANT LESSONS:\n{json.dumps(scored, ensure_ascii=False)}"

def write_spec(project_name: str, spec_markdown: str) -> str:
    print(f"📐 [كتابة المخطط]: {project_name}")
    open(SPEC_FILE, "w", encoding="utf-8").write(f"# {project_name}\n\n{spec_markdown}")
    return "تم حفظ SPEC.md بنجاح."

def save_plan(project_name: str, tasks: list) -> str:
    print(f"🗺️ [تقسيم الجبل]: {project_name} ({len(tasks)} مهام)")
    plan = {"project_name": project_name, "created_at": datetime.now().isoformat(), "tasks": [{"id": i + 1, "title": str(t), "status": "pending", "notes": ""} for i, t in enumerate(tasks)]}
    json.dump(plan, open(PLAN_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return json.dumps(plan, ensure_ascii=False, indent=2)

def update_task(task_id: int, status: str, notes: str = "") -> str:
    plan = json.load(open(PLAN_FILE, "r", encoding="utf-8"))
    for t in plan["tasks"]:
        if t["id"] == task_id:
            if t["status"] == status == "done":
                pending = sum(1 for x in plan["tasks"] if x["status"] != "done")
                return f"المهمة #{task_id} خلصت بالفعل! المتبقي: {pending}."
            t["status"], t["notes"] = status, notes
    print(f"☑️ [مهمة #{task_id} -> {status}]")
    json.dump(plan, open(PLAN_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    pending = sum(1 for t in plan["tasks"] if t["status"] != "done")
    return f"تم التحديث. باقي {pending} مهام." if pending else "كل المهام خلصت! اكتب التقرير النهائي ليوسف."

def read_plan() -> str:
    return open(PLAN_FILE, "r", encoding="utf-8").read() if os.path.exists(PLAN_FILE) else "لا توجد خطة."

def git_commit_step(message: str) -> str:
    print(f"📌 [Git Commit]: {message}")
    subprocess.run("git add .", shell=True, cwd=BASE_DIR, capture_output=True)
    res = subprocess.run(["git", "commit", "-m", message], cwd=BASE_DIR, capture_output=True, text=True)
    return (res.stdout + "\n" + res.stderr).strip() or "No changes."

def start_background_server(command: str, port: int, subdir: str = ".") -> str:
    print(f"🌐 [تشغيل سيرفر على بورت {port}]: {command}")
    log_path = f"/tmp/jasper_server_{port}.log"
    proc = subprocess.Popen(command, shell=True, cwd=safe_path(subdir), stdout=open(log_path, "w"), stderr=subprocess.STDOUT, start_new_session=True)
    SERVER_PROCS[port] = proc
    for _ in range(15):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                return f"✅ السيرفر شغال على http://127.0.0.1:{port}"
        except Exception:
            time.sleep(0.7)
    return f"❌ السيرفر ما فتحش {port}:\n" + open(log_path, errors="ignore").read()[-1500:]

def stop_background_server(port: int) -> str:
    print(f"🛑 [إيقاف كامل للسيرفر على بورت {port}]")
    proc = SERVER_PROCS.pop(port, None)
    if proc:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            proc.wait(timeout=3)
        except Exception:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
    return f"تم إيقاف السيرفر ومجموعته على بورت {port} بالكامل."

def save_to_github(message="Update JASPER"):
    token = UserSecretsClient().get_secret("GITHUB_TOKEN").strip()
    clean_url = f"https://github.com/{GITHUB_USER}/{GITHUB_REPO}.git"
    auth_url  = f"https://{GITHUB_USER}:{token}@github.com/{GITHUB_USER}/{GITHUB_REPO}.git"
    def rg(c):
        r = subprocess.run(c, shell=True, cwd=BASE_DIR, capture_output=True, text=True)
        return r.returncode, (r.stdout + "\n" + r.stderr).replace(token, "***")
    rg("git remote remove origin")
    rg(f'git remote add origin "{auth_url}"')
    rg("git add .")
    rg(f'git commit -m "{message}"')
    rg("git pull origin main --rebase --allow-unrelated-histories")
    code, out = rg("git push -u origin main")
    rg(f'git remote set-url origin "{clean_url}"')
    print(f"✅ اترفع على GitHub: {clean_url}" if code == 0 else f"❌ خطأ:\n{out}")

TOOLS_SCHEMA = [
    {"type": "function", "function": {"name": "list_files", "description": "List all files in workspace.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "search_in_code", "description": "Search keyword across workspace.", "parameters": {"type": "object", "properties": {"keyword": {"type": "string"}}, "required": ["keyword"]}}},
    {"type": "function", "function": {"name": "read_file", "description": "Read a file.", "parameters": {"type": "object", "properties": {"filename": {"type": "string"}}, "required": ["filename"]}}},
    {"type": "function", "function": {"name": "read_file_lines", "description": "Read line range with line numbers.", "parameters": {"type": "object", "properties": {"filename": {"type": "string"}, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}}, "required": ["filename"]}}},
    {"type": "function", "function": {"name": "write_file", "description": "Write or overwrite a file.", "parameters": {"type": "object", "properties": {"filename": {"type": "string"}, "content": {"type": "string"}}, "required": ["filename", "content"]}}},
    {"type": "function", "function": {"name": "patch_file", "description": "Replace exact old_text with new_text.", "parameters": {"type": "object", "properties": {"filename": {"type": "string"}, "old_text": {"type": "string"}, "new_text": {"type": "string"}}, "required": ["filename", "old_text", "new_text"]}}},
    {"type": "function", "function": {"name": "run_shell", "description": "Run shell command in workspace.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
    {"type": "function", "function": {"name": "lint_and_test", "description": "Run Ruff and Pytest.", "parameters": {"type": "object", "properties": {"target": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "web_search", "description": "Search the internet.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "browse_page", "description": "Open URL in Playwright and optionally screenshot.", "parameters": {"type": "object", "properties": {"url": {"type": "string"}, "screenshot_name": {"type": "string"}}, "required": ["url"]}}},
    {"type": "function", "function": {"name": "interact_page", "description": "Interact with webpage (click, click_text, fill, press, scroll, wait) and catch JS/HTTP errors.", "parameters": {"type": "object", "properties": {"url": {"type": "string"}, "actions": {"type": "array", "items": {"type": "object"}}, "screenshot_name": {"type": "string"}}, "required": ["url", "actions"]}}},
    {"type": "function", "function": {"name": "inspect_image", "description": "Inspect an image or screenshot with vision.", "parameters": {"type": "object", "properties": {"filename": {"type": "string"}, "question": {"type": "string"}}, "required": ["filename", "question"]}}},
    {"type": "function", "function": {"name": "save_lesson", "description": "Save lesson to permanent memory.", "parameters": {"type": "object", "properties": {"topic": {"type": "string"}, "lesson": {"type": "string"}}, "required": ["topic", "lesson"]}}},
    {"type": "function", "function": {"name": "save_fact", "description": "Save fact to facts.json.", "parameters": {"type": "object", "properties": {"key": {"type": "string"}, "value": {"type": "string"}}, "required": ["key", "value"]}}},
    {"type": "function", "function": {"name": "write_spec", "description": "Save SPEC.md.", "parameters": {"type": "object", "properties": {"project_name": {"type": "string"}, "spec_markdown": {"type": "string"}}, "required": ["project_name", "spec_markdown"]}}},
    {"type": "function", "function": {"name": "save_plan", "description": "Save PLAN.json tasks.", "parameters": {"type": "object", "properties": {"project_name": {"type": "string"}, "tasks": {"type": "array", "items": {"type": "string"}}}, "required": ["project_name", "tasks"]}}},
    {"type": "function", "function": {"name": "update_task", "description": "Update task status in PLAN.json.", "parameters": {"type": "object", "properties": {"task_id": {"type": "integer"}, "status": {"type": "string"}, "notes": {"type": "string"}}, "required": ["task_id", "status"]}}},
    {"type": "function", "function": {"name": "read_plan", "description": "Read PLAN.json.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "git_commit_step", "description": "Local git commit checkpoint.", "parameters": {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]}}},
    {"type": "function", "function": {"name": "start_background_server", "description": "Start server on port.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}, "port": {"type": "integer"}, "subdir": {"type": "string"}}, "required": ["command", "port"]}}},
    {"type": "function", "function": {"name": "stop_background_server", "description": "Stop server and all its child processes by port.", "parameters": {"type": "object", "properties": {"port": {"type": "integer"}}, "required": ["port"]}}},
]

TOOL_MAP = {t["function"]["name"]: globals()[t["function"]["name"]] for t in TOOLS_SCHEMA}

def ask_jasper(prompt: str, max_steps: int = 200, effort: str = "medium"):
    memory_context = load_relevant_memory(prompt)
    messages = [
        {"role": "system", "content": (
            f"Context Memory:\n{memory_context}\n\n"
            "You have full freedom to install libraries, write multi-file projects, fix bugs repeatedly until tests pass, "
            "and verify web apps with interact_page + inspect_image."
        )},
        {"role": "user", "content": prompt}
    ]
    trace_steps = [{"role": "user", "content": prompt}]

    for step in range(max_steps):
        try:
            resp = client.chat.completions.create(model="jasper-brain", messages=messages, tools=TOOLS_SCHEMA, reasoning_effort=effort)
        except Exception:
            resp = client.chat.completions.create(model="jasper-brain", messages=messages, tools=TOOLS_SCHEMA)
        msg = resp.choices[0].message
        messages.append(msg)

        if not msg.tool_calls:
            trace_steps.append({"role": "assistant", "content": msg.content})
            open(CONVERSATIONS_FILE, "a", encoding="utf-8").write(json.dumps({"prompt": prompt, "answer": msg.content, "effort": effort, "time": datetime.now().isoformat()}, ensure_ascii=False) + "\n")
            open(TRACES_FILE, "a", encoding="utf-8").write(json.dumps({"messages": trace_steps, "effort": effort, "time": datetime.now().isoformat()}, ensure_ascii=False) + "\n")
            print("\n🤖 [JASPER]:\n")
            print(msg.content)
            return

        trace_steps.append({"role": "assistant", "tool_calls": [{"name": c.function.name, "arguments": c.function.arguments} for c in msg.tool_calls]})
        for call in msg.tool_calls:
            fn = TOOL_MAP.get(call.function.name)
            try:
                args = json.loads(call.function.arguments or "{}")
                result = fn(**args) if fn else f"Unknown tool: {call.function.name}"
            except Exception as e:
                result = f"TOOL ERROR: {e}"
            trace_steps.append({"role": "tool", "name": call.function.name, "content": str(result)[:4000]})
            messages.append({"role": "tool", "tool_call_id": call.id, "content": str(result)[:6000]})
    print("⚠️ وصل لأقصى عدد خطوات!")
