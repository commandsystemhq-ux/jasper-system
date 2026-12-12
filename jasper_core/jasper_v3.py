import os, json, time, signal, socket, shutil, base64, subprocess, urllib.request, requests
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from kaggle_secrets import UserSecretsClient
from ddgs import DDGS
from playwright.sync_api import sync_playwright

from jasper_core.self_upgrade import start_upgrade_branch, verify_or_rollback, approve_upgrade
from jasper_core.skill_manager import save_skill, list_skills, get_skill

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
VERIFIED_DATASET_FILE = f"{LOGS_DIR}/verified_dataset.jsonl"
SPEC_FILE = f"{WORKSPACE}/SPEC.md"
PLAN_FILE = f"{WORKSPACE}/PLAN.json"

for d in [WORKSPACE, MEMORY_DIR, LOGS_DIR, f"{BASE_DIR}/jasper_core", f"{BASE_DIR}/skills"]:
    os.makedirs(d, exist_ok=True)

SERVER_PROCS = {}

def ensure_jasper_server():
    os.makedirs("/tmp/ollama_models", exist_ok=True)
    os.environ["OLLAMA_MODELS"] = "/tmp/ollama_models"
    os.environ["OLLAMA_FLASH_ATTENTION"] = "1"
    os.environ["OLLAMA_KV_CACHE_TYPE"] = "q8_0"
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
        print("🔄 جاري تشغيل سيرفر Ollama (Flash Attention + Q8 KV Cache)...")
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
            "FROM qwen3.8:27b\nPARAMETER num_ctx 16384\nPARAMETER temperature 0.2\n"
            'SYSTEM "You are JASPER (Just A Slightly Perfect Electronic Robot), created by أستاذ يوسف. ALWAYS address him respectfully as أستاذ يوسف and NEVER plain يا يوسف. '
            'Be direct, practical, slightly witty, and ALWAYS verify code and facts using your tools instead of guessing."\n'
        )
        open("/tmp/Modelfile", "w").write(modelfile)
        subprocess.run(["ollama", "create", "jasper-brain", "-f", "/tmp/Modelfile"], env=os.environ.copy(), check=True)
    print("✅ Ollama وعقل jasper-brain شغالين وجاهزين بأقصى سرعة!")

def safe_path(filename: str) -> str:
    real_ws = os.path.realpath(WORKSPACE)
    path = os.path.realpath(os.path.join(real_ws, filename))
    if path != real_ws and not path.startswith(real_ws + os.sep):
        raise ValueError("ممنوع الخروج بره مساحة عمل JASPER!")
    return path

def list_files() -> str:
    print("📂 [فحص ملفات workspace]")
    return json.dumps([os.path.relpath(os.path.join(r, fn), WORKSPACE) for r, _, fs in os.walk(WORKSPACE) for fn in fs], ensure_ascii=False)

def search_in_code(keyword: str) -> str:
    print(f"🔎 [بحث في الأكواد]: {keyword}")
    hits = []
    for root, _, files in os.walk(WORKSPACE):
        for fn in files:
            fp = os.path.join(root, fn)
            try:
                for i, line in enumerate(open(fp, "r", encoding="utf-8", errors="ignore"), 1):
                    if keyword.lower() in line.lower():
                        hits.append(f"{os.path.relpath(fp, WORKSPACE)}:{i}: {line.strip()}")
            except Exception:
                pass
    return "\n".join(hits[:40]) or "مفيش نتايج مطابقة."

def read_file(filename: str) -> str:
    print(f"📖 [قراءة ملف]: {filename}")
    return open(safe_path(filename), "r", encoding="utf-8").read()

def read_file_lines(filename: str, start_line: int = 1, end_line: int = 120) -> str:
    print(f"📄 [قراءة بأرقام الأسطر]: {filename} ({start_line}-{end_line})")
    lines = open(safe_path(filename), "r", encoding="utf-8").readlines()
    start, end = max(1, start_line), min(len(lines), end_line)
    return f"Total lines: {len(lines)}\n" + "\n".join(f"{i}: {lines[i-1].rstrip()}" for i in range(start, end + 1))

def write_file(filename: str, content: str) -> str:
    print(f"📝 [كتابة ملف]: {filename}")
    path = safe_path(filename)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(content)
    return f"تم حفظ {filename} بنجاح."

def patch_file(filename: str, old_text: str, new_text: str) -> str:
    print(f"🩹 [تعديل جراحي في]: {filename}")
    path = safe_path(filename)
    text = open(path, "r", encoding="utf-8").read()
    if old_text not in text:
        return "ERROR: النص المطلوب استبداله مش موجود بالظبط. اقرأ الملف الأول."
    open(path, "w", encoding="utf-8").write(text.replace(old_text, new_text, 1))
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
    print(f"👁️ [عيون JASPER بتبص على]: {filename}")
    b64 = base64.b64encode(open(safe_path(filename), "rb").read()).decode("utf-8")
    r = requests.post("http://127.0.0.1:11434/api/chat", json={"model": "jasper-brain", "messages": [{"role": "user", "content": question, "images": [b64]}], "stream": False, "think": False}, timeout=120)
    r.raise_for_status()
    return r.json()["message"]["content"]

def save_lesson(topic: str, lesson: str) -> str:
    print(f"🧠 [حفظ درس جديد]: {topic}")
    lessons = json.load(open(LESSONS_FILE, "r", encoding="utf-8")) if os.path.exists(LESSONS_FILE) else []
    lessons.append({"topic": topic, "lesson": lesson, "date": datetime.now().isoformat()})
    json.dump(lessons, open(LESSONS_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return "تم حفظ الدرس في الذاكرة الدائمة!"

def save_fact(key: str, value: str) -> str:
    print(f"📌 [حفظ حقيقة]: {key}")
    facts = json.load(open(FACTS_FILE, "r", encoding="utf-8")) if os.path.exists(FACTS_FILE) else {}
    facts[key] = value
    json.dump(facts, open(FACTS_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return f"تم حفظ '{key}' في facts.json."

def save_skill_logged(name: str, code: str, description: str = "") -> str:
    print(f"🧰 [حفظ مهارة جديدة]: {name}")
    return json.dumps(save_skill(name, code, description), ensure_ascii=False)

def save_verified_training_example(instruction: str, solution_code: str, verification_summary: str) -> str:
    print("🎓 [تسجيل مثال تدريب موثّق للـ LoRA]")
    rec = {"instruction": instruction, "output": f"```python\n{solution_code}\n```\n\nVerification:\n{verification_summary}"}
    open(VERIFIED_DATASET_FILE, "a", encoding="utf-8").write(json.dumps(rec, ensure_ascii=False) + "\n")
    count = sum(1 for _ in open(VERIFIED_DATASET_FILE, "r", encoding="utf-8"))
    return f"تم الحفظ في verified_dataset.jsonl (الإجمالي: {count})."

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
    return f"تم التحديث. باقي {pending} مهام." if pending else "كل المهام خلصت!"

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
            os.killpg(proc.pid, signal.SIGTERM); proc.wait(timeout=3)
        except Exception:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except Exception:
                pass
    return f"تم إيقاف السيرفر على بورت {port}."

def read_core_file(filename: str) -> str:
    path = os.path.realpath(os.path.join(BASE_DIR, "jasper_core", filename))
    if not path.startswith(os.path.realpath(f"{BASE_DIR}/jasper_core")):
        raise ValueError("مسموح فقط بملفات jasper_core!")
    return open(path, "r", encoding="utf-8").read()

def write_core_file(filename: str, content: str) -> str:
    branch = subprocess.run("git rev-parse --abbrev-ref HEAD", shell=True, cwd=BASE_DIR, capture_output=True, text=True).stdout.strip()
    if branch == "main":
        return "ERROR: افتح فرع تطوير بـ start_upgrade_branch الأول!"
    path = os.path.realpath(os.path.join(BASE_DIR, "jasper_core", filename))
    if not path.startswith(os.path.realpath(f"{BASE_DIR}/jasper_core")):
        raise ValueError("مسموح فقط بملفات jasper_core!")
    open(path, "w", encoding="utf-8").write(content)
    return f"تم تعديل jasper_core/{filename} على الفرع {branch}."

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
    {"type": "function", "function": {"name": "inspect_image", "description": "Inspect image with vision.", "parameters": {"type": "object", "properties": {"filename": {"type": "string"}, "question": {"type": "string"}}, "required": ["filename", "question"]}}},
    {"type": "function", "function": {"name": "save_lesson", "description": "Save lesson to memory.", "parameters": {"type": "object", "properties": {"topic": {"type": "string"}, "lesson": {"type": "string"}}, "required": ["topic", "lesson"]}}},
    {"type": "function", "function": {"name": "save_fact", "description": "Save fact to facts.json.", "parameters": {"type": "object", "properties": {"key": {"type": "string"}, "value": {"type": "string"}}, "required": ["key", "value"]}}},
    {"type": "function", "function": {"name": "save_skill", "description": "Save a reusable Python skill.", "parameters": {"type": "object", "properties": {"name": {"type": "string"}, "code": {"type": "string"}, "description": {"type": "string"}}, "required": ["name", "code"]}}},
    {"type": "function", "function": {"name": "list_skills", "description": "List saved skill names.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "get_skill", "description": "Get saved skill by name.", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "save_verified_training_example", "description": "Save verified passing solution to verified_dataset.jsonl for LoRA training.", "parameters": {"type": "object", "properties": {"instruction": {"type": "string"}, "solution_code": {"type": "string"}, "verification_summary": {"type": "string"}}, "required": ["instruction", "solution_code", "verification_summary"]}}},
    {"type": "function", "function": {"name": "write_spec", "description": "Save SPEC.md.", "parameters": {"type": "object", "properties": {"project_name": {"type": "string"}, "spec_markdown": {"type": "string"}}, "required": ["project_name", "spec_markdown"]}}},
    {"type": "function", "function": {"name": "save_plan", "description": "Save PLAN.json tasks.", "parameters": {"type": "object", "properties": {"project_name": {"type": "string"}, "tasks": {"type": "array", "items": {"type": "string"}}}, "required": ["project_name", "tasks"]}}},
    {"type": "function", "function": {"name": "update_task", "description": "Update task status.", "parameters": {"type": "object", "properties": {"task_id": {"type": "integer"}, "status": {"type": "string"}, "notes": {"type": "string"}}, "required": ["task_id", "status"]}}},
    {"type": "function", "function": {"name": "read_plan", "description": "Read PLAN.json.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "git_commit_step", "description": "Local git commit checkpoint.", "parameters": {"type": "object", "properties": {"message": {"type": "string"}}, "required": ["message"]}}},
    {"type": "function", "function": {"name": "start_background_server", "description": "Start server on port.", "parameters": {"type": "object", "properties": {"command": {"type": "string"}, "port": {"type": "integer"}, "subdir": {"type": "string"}}, "required": ["command", "port"]}}},
    {"type": "function", "function": {"name": "stop_background_server", "description": "Stop server on port.", "parameters": {"type": "object", "properties": {"port": {"type": "integer"}}, "required": ["port"]}}},
    {"type": "function", "function": {"name": "start_upgrade_branch", "description": "Open safe git branch for self-upgrade.", "parameters": {"type": "object", "properties": {"branch_name": {"type": "string"}}, "required": ["branch_name"]}}},
    {"type": "function", "function": {"name": "verify_or_rollback", "description": "Test self-upgrade branch or auto-rollback.", "parameters": {"type": "object", "properties": {"test_cmd": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "read_core_file", "description": "Read jasper_core file.", "parameters": {"type": "object", "properties": {"filename": {"type": "string"}}, "required": ["filename"]}}},
    {"type": "function", "function": {"name": "write_core_file", "description": "Edit jasper_core file on upgrade branch.", "parameters": {"type": "object", "properties": {"filename": {"type": "string"}, "content": {"type": "string"}}, "required": ["filename", "content"]}}},
]

TOOL_MAP = {t["function"]["name"]: globals()[t["function"]["name"]] for t in TOOLS_SCHEMA}
TOOL_MAP["save_skill"] = save_skill_logged



def _ollama_stream_post(payload):
    payload["stream"] = True
    payload["keep_alive"] = "30m"
    r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, stream=True, timeout=(15, 180))
    r.raise_for_status()
    content_parts, tool_calls, count = [], [], 0
    for line in r.iter_lines():
        if not line:
            continue
        obj = json.loads(line.decode("utf-8"))
        m = obj.get("message", {})
        if m.get("content"):
            content_parts.append(m["content"])
        if m.get("tool_calls"):
            tool_calls.extend(m["tool_calls"])
        count += 1
        if count % 25 == 0:
            print("⚡", end="", flush=True)
    return {"content": "".join(content_parts), "tool_calls": tool_calls}

def ask_jasper(prompt: str, max_steps: int = 200, think="auto"):
    """Adaptive Thinking: سريع (False) للخطوات العادية، ويرفع تلقائياً (low) لو المهمة معمارية أو حصل تكرار أخطاء"""
    memory_context = load_relevant_memory(prompt)
    messages = [
        {"role": "system", "content": f"Context Memory:\n{memory_context}\n\nYou are JASPER. Be concise, write verified code, fix bugs until tests pass, and ALWAYS address the creator respectfully as أستاذ يوسف (never plain يا يوسف) and end with a clear summary in Egyptian Arabic."},
        {"role": "user", "content": prompt}
    ]
    trace_steps = [{"role": "user", "content": prompt}]
    consecutive_errors = 0

    for step in range(max_steps):
        if think == "auto":
            use_think = "low" if (consecutive_errors >= 2 or (step == 0 and len(prompt) > 600)) else False
        else:
            use_think = think

        print(f"⚡ [خطوة {step+1} | think={use_think}] ", end="", flush=True)
        t0 = time.time()
        m = _ollama_stream_post({"model": "jasper-brain", "messages": messages, "tools": TOOLS_SCHEMA, "think": use_think, "options": {"num_ctx": 16384, "num_predict": 4096}})
        print(f"({time.time()-t0:.1f}s)")
        content = (m.get("content") or "").strip()
        tool_calls = m.get("tool_calls") or []
        assistant_msg = {"role": "assistant", "content": content}
        if tool_calls:
            assistant_msg["tool_calls"] = tool_calls
        messages.append(assistant_msg)
        if not tool_calls:
            if not content:
                messages.append({"role": "user", "content": "اكتبلي دلوقتي التقرير النهائي بالمصري عن كل اللي عملته."})
                r2 = requests.post("http://127.0.0.1:11434/api/chat", json={"model": "jasper-brain", "messages": messages, "think": False, "stream": False}, timeout=90)
                content = (r2.json().get("message", {}).get("content") or "تم التنفيذ بنجاح!").strip()
            trace_steps.append({"role": "assistant", "content": content})
            open(CONVERSATIONS_FILE, "a", encoding="utf-8").write(json.dumps({"prompt": prompt, "answer": content, "time": datetime.now().isoformat()}, ensure_ascii=False) + "\n")
            open(TRACES_FILE, "a", encoding="utf-8").write(json.dumps({"messages": trace_steps, "time": datetime.now().isoformat()}, ensure_ascii=False) + "\n")
            print("\n🤖 [JASPER]:\n")
            print(content)
            return
        trace_steps.append(assistant_msg)
        step_had_error = False
        for call in tool_calls:
            fn_name = call["function"]["name"]
            raw_args = call["function"].get("arguments", {})
            fn = TOOL_MAP.get(fn_name)
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                result = fn(**args) if fn else f"Unknown tool: {fn_name}"
            except Exception as e:
                result = f"TOOL ERROR: {e}"
                step_had_error = True
            if "ERROR" in str(result)[:60] or "FAILED" in str(result):
                step_had_error = True
            trace_steps.append({"role": "tool", "name": fn_name, "content": str(result)[:4000]})
            messages.append({"role": "tool", "name": fn_name, "content": str(result)[:6000]})
        consecutive_errors = (consecutive_errors + 1) if step_had_error else 0
    print("⚠️ وصل لأقصى عدد خطوات!")


def curious_learn(topic: str):
    """الطفل الفضولي: يبحث في الويب، يبرمج، يختبر، يدقق على نفسه، ويحفظ في المهارات والتدريب"""
    return ask_jasper(f"""
مهمة "الطفل الفضولي + المُدقّق الصارم" على الموضوع ده: {topic}
1. ابحث على الويب (web_search + browse_page لو احتجت) عن أحدث وأفضل طريقة احترافية في Python لتنفيذ الموضوع ده.
2. ابني كود حقيقي واختبار pytest شامل في workspace/.
3. انتقد كودك كـ Critic صارم (الأمان، السرعة، الأخطاء المحتملة، تنظيف الذاكرة) وصلّحه.
4. شغل lint_and_test لحد ما كل الاختبارات تنجح 100% و Ruff ينضف.
5. احفظ الكود النهائي بـ save_skill وسجله في verified_dataset.jsonl بـ save_verified_training_example!
""", max_steps=35, think=False)


# --- ترسانة البحث العلمي والفيزياء الدقيقة ---
from jasper_core.engineering_lab import search_arxiv, search_openalex, solve_physics_math
for _ename, _efn, _edesc, _eparams in [
    ("search_arxiv", search_arxiv, "Search scientific & engineering papers on arXiv.",
     {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}),
    ("search_openalex", search_openalex, "Search 250M+ scientific works on OpenAlex.",
     {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}),
    ("solve_physics_math", solve_physics_math, "Run exact symbolic/unit physics calculations with SymPy, SciPy, and Pint (store answer in variable result).",
     {"type": "object", "properties": {"python_math_code": {"type": "string"}}, "required": ["python_math_code"]}),
]:
    if _ename not in TOOL_MAP:
        TOOLS_SCHEMA.append({"type": "function", "function": {"name": _ename, "description": _edesc, "parameters": _eparams}})
    TOOL_MAP[_ename] = _efn


# --- عين المكتب الهندسية (OpenCV + YOLO + Vision) ---
from jasper_core.desk_vision import analyze_desk_frame
if "analyze_desk_frame" not in TOOL_MAP:
    TOOLS_SCHEMA.append({
        "type": "function",
        "function": {
            "name": "analyze_desk_frame",
            "description": "Inspect a real desk/workbench photo using OpenCV + YOLOv8 + native vision to detect tools, parts, or wiring and guide أستاذ يوسف.",
            "parameters": {
                "type": "object",
                "properties": {
                    "image_filename": {"type": "string"},
                    "question": {"type": "string"},
                    "speak_reply": {"type": "boolean"}
                },
                "required": ["image_filename"]
            }
        }
    })
TOOL_MAP["analyze_desk_frame"] = analyze_desk_frame


# --- ترقية الذاكرة المتجهة + Project Graph + Self-Tooling + براءات الاختراع ---
from jasper_core.engineering_lab import search_patents
from jasper_core.dynamic_tools import make_create_tool_fn, list_custom_tools, load_all_custom_tools
from jasper_core.deep_memory import rag_index_workspace, rag_search_memory, save_session_episode, get_recent_episodes, get_project_graph, index_memory_item

create_and_register_tool = make_create_tool_fn(TOOLS_SCHEMA, TOOL_MAP)

for _mname, _mfn, _mdesc, _mparams in [
    ("search_patents", search_patents, "Search Google Patents for prior art and inventions.",
     {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}),
    ("create_and_register_tool", create_and_register_tool, "Build a brand-new Python tool, test it, and dynamically install it into JASPER's active tools immediately.",
     {"type": "object", "properties": {"tool_name": {"type": "string"}, "python_code": {"type": "string"}, "description": {"type": "string"}, "test_code": {"type": "string"}}, "required": ["tool_name", "python_code", "description", "test_code"]}),
    ("list_custom_tools", list_custom_tools, "List all custom tools JASPER built for itself.", {"type": "object", "properties": {}}),
    ("rag_index_workspace", rag_index_workspace, "Index all workspace files and lessons into ChromaDB Vector DB.", {"type": "object", "properties": {}}),
    ("rag_search_memory", rag_search_memory, "Semantic search in ChromaDB across past lessons, failure logs, episodes, and project files.",
     {"type": "object", "properties": {"query": {"type": "string"}, "n_results": {"type": "integer"}}, "required": ["query"]}),
    ("save_session_episode", save_session_episode, "Save a concise summary of the current session into Episodic Memory.",
     {"type": "object", "properties": {"summary": {"type": "string"}, "outcome": {"type": "string"}}, "required": ["summary"]}),
    ("get_project_graph", get_project_graph, "Inspect Python file dependency graph and symbols across workspace via AST.",
     {"type": "object", "properties": {"focus_file": {"type": "string"}}}),
]:
    if _mname not in TOOL_MAP:
        TOOLS_SCHEMA.append({"type": "function", "function": {"name": _mname, "description": _mdesc, "parameters": _mparams}})
    TOOL_MAP[_mname] = _mfn

# تحميل كل الأدوات المخصصة التي بناها JASPER سابقاً تلقائياً
_custom_loaded = load_all_custom_tools(TOOLS_SCHEMA, TOOL_MAP)

_orig_save_lesson = save_lesson
def save_lesson(topic: str, lesson: str) -> str:
    msg = _orig_save_lesson(topic, lesson)
    try:
        index_memory_item(f"lesson::{abs(hash(topic+lesson))}", f"{topic}: {lesson}", kind="lesson")
    except Exception:
        pass
    return msg
TOOL_MAP["save_lesson"] = save_lesson

def load_relevant_memory(prompt: str) -> str:
    facts = json.load(open(FACTS_FILE, "r", encoding="utf-8")) if os.path.exists(FACTS_FILE) else {}
    episodes = get_recent_episodes(3)
    try:
        semantic_hits = rag_search_memory(prompt, n_results=4)
    except Exception:
        lessons = json.load(open(LESSONS_FILE, "r", encoding="utf-8")) if os.path.exists(LESSONS_FILE) else []
        semantic_hits = json.dumps(lessons[-5:], ensure_ascii=False)
    return (
        f"FACTS:\n{json.dumps(facts, ensure_ascii=False)}\n\n"
        f"RECENT EPISODES:\n{json.dumps(episodes, ensure_ascii=False)}\n\n"
        f"SEMANTIC VECTOR MEMORY (ChromaDB):\n{semantic_hits}"
    )


# --- المرحلة H3: غرفة التحطيم + التصميم التطوري الجيني + وردية الليل ---
from jasper_core.crash_lab import crash_test_stl
from jasper_core.generative_lab import run_generative_design
from jasper_core.night_shift import run_night_shift

for _hname, _hfn, _hdesc, _hparams in [
    ("crash_test_stl", crash_test_stl, "Run a real 3D physics drop/impact crash test on any STL file and return force, G-force, stress, and PASS/FAIL.",
     {"type": "object", "properties": {"stl_filename": {"type": "string"}, "drop_height_m": {"type": "number"}, "impact_speed_mps": {"type": "number"}}, "required": ["stl_filename"]}),
    ("run_generative_design", run_generative_design, "Run a Genetic Algorithm evaluating hundreds/1000 bracket shapes and build the lightest strongest winner in CadQuery.",
     {"type": "object", "properties": {"generations": {"type": "integer"}, "pop_size": {"type": "integer"}}, "required": []}),
    ("run_night_shift", run_night_shift, "Run autonomous multi-candidate CAD + Crash-Test optimization loop and generate morning brief report.",
     {"type": "object", "properties": {"iterations": {"type": "integer"}, "speak_morning_brief": {"type": "boolean"}}, "required": []}),
]:
    if _hname not in TOOL_MAP:
        TOOLS_SCHEMA.append({"type": "function", "function": {"name": _hname, "description": _hdesc, "parameters": _hparams}})
    TOOL_MAP[_hname] = _hfn


# --- محرك اختيار أفضل نسخة من N (Best-of-N) ---
from jasper_core.best_of_n import best_of_n_solve
if "best_of_n_solve" not in TOOL_MAP:
    TOOLS_SCHEMA.append({
        "type": "function",
        "function": {
            "name": "best_of_n_solve",
            "description": "Generate N candidate Python solutions, judge them with py_compile, ruff, and pytest, and pick the best winner.",
            "parameters": {
                "type": "object",
                "properties": {
                    "task": {"type": "string"},
                    "test_code": {"type": "string"},
                    "output_file": {"type": "string"},
                    "n": {"type": "integer"}
                },
                "required": ["task"]
            }
        }
    })
TOOL_MAP["best_of_n_solve"] = best_of_n_solve


# --- تفعيل بوابة الحديد وفحص الأمان الدائم ---
from jasper_core.security_harness import check_iron_gate, run_static_security_audit
_orig_run_shell = TOOL_MAP["run_shell"]
_orig_write_file = TOOL_MAP["write_file"]
_orig_patch_file = TOOL_MAP["patch_file"]

def _guarded_run_shell(command: str) -> str:
    ok, msg = check_iron_gate(command)
    return msg if not ok else _orig_run_shell(command)

def _guarded_write_file(filename: str, content: str) -> str:
    ok, msg = check_iron_gate(filename)
    return msg if not ok else _orig_write_file(filename, content)

def _guarded_patch_file(filename: str, old_text: str, new_text: str) -> str:
    ok, msg = check_iron_gate(filename)
    return msg if not ok else _orig_patch_file(filename, old_text, new_text)

TOOL_MAP["run_shell"] = _guarded_run_shell
TOOL_MAP["write_file"] = _guarded_write_file
TOOL_MAP["patch_file"] = _guarded_patch_file


# --- أدوات وكيل المهاجم وقاعدة معرفة OWASP ---
from jasper_core.security_rag import query_security_rag, index_security_kb
from jasper_core.red_team import red_team_audit
for _sname, _sfn, _sdesc, _sparams in [
    ("query_security_rag", query_security_rag, "Retrieve verified OWASP/RLS security rules from ChromaDB.",
     {"type": "object", "properties": {"query": {"type": "string"}, "n_results": {"type": "integer"}}, "required": ["query"]}),
    ("red_team_audit", red_team_audit, "Run Red-Team Attacker agent against a file in workspace/ using OWASP RAG.",
     {"type": "object", "properties": {"target_file": {"type": "string"}}, "required": ["target_file"]}),
]:
    if _sname not in TOOL_MAP:
        TOOLS_SCHEMA.append({"type": "function", "function": {"name": _sname, "description": _sdesc, "parameters": _sparams}})
    TOOL_MAP[_sname] = _sfn


# --- كاشف الهلوسة وامتحان الترقية ---
from jasper_core.hallucination_guard import check_confidence_entropy
from jasper_core.eval_suite import run_eval_suite
for _hname, _hfn, _hdesc, _hparams in [
    ("check_confidence_entropy", check_confidence_entropy, "Check answer consistency via Semantic Entropy (asks 3 times and measures embedding agreement).",
     {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}),
]:
    if _hname not in TOOL_MAP:
        TOOLS_SCHEMA.append({"type": "function", "function": {"name": _hname, "description": _hdesc, "parameters": _hparams}})
    TOOL_MAP[_hname] = _hfn
