import os, ast, json, hashlib
from datetime import datetime
import chromadb

BASE_DIR = "/kaggle/working/jasper"
WORKSPACE = f"{BASE_DIR}/workspace"
MEMORY_DIR = f"{BASE_DIR}/memory"
CHROMA_DIR = f"{MEMORY_DIR}/chroma_db"
EPISODES_FILE = f"{MEMORY_DIR}/episodes.jsonl"

os.makedirs(CHROMA_DIR, exist_ok=True)
_client = None
_collection = None

class _LocalHashEF:
    """بديل خفيف لو حصل تعذر في تنزيل نموذج التضمين"""
    def name(self): return "local-hash-ef"
    def __call__(self, input):
        vecs = []
        for text in input:
            v = [0.0] * 128
            t = (text or "").lower()
            for i in range(max(1, len(t) - 2)):
                h = int(hashlib.md5(t[i:i+3].encode("utf-8")).hexdigest(), 16)
                v[h % 128] += 1.0
            norm = sum(x * x for x in v) ** 0.5 or 1.0
            vecs.append([x / norm for x in v])
        return vecs

def _get_collection():
    global _client, _collection
    if _collection is not None:
        return _collection
    _client = chromadb.PersistentClient(path=CHROMA_DIR)
    try:
        _collection = _client.get_or_create_collection("jasper_memory")
        # فحص سريع لجاهزية دالة التضمين الافتراضية
        if _collection.count() == 0:
            _collection.upsert(ids=["init_ping"], documents=["JASPER memory initialized"], metadatas=[{"kind": "system"}])
    except Exception:
        _collection = _client.get_or_create_collection("jasper_memory_local", embedding_function=_LocalHashEF())
    return _collection

def index_memory_item(doc_id: str, text: str, kind: str = "lesson"):
    col = _get_collection()
    col.upsert(ids=[doc_id], documents=[text[:4000]], metadatas=[{"kind": kind, "time": datetime.now().isoformat()}])

def rag_index_workspace() -> str:
    """فهرسة كل ملفات الأكواد والوثائق والدروس في ChromaDB للبحث الدلالي (RAG)"""
    print("🧠 [ChromaDB RAG]: جاري فهرسة المشروع والدروس...")
    col = _get_collection()
    count = 0
    for root, dirs, files in os.walk(WORKSPACE):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache", ".git", "node_modules", "assembly", "voice_samples")]
        for fn in files:
            if fn.endswith((".py", ".md", ".json", ".txt")):
                fp = os.path.join(root, fn)
                rel = os.path.relpath(fp, WORKSPACE)
                try:
                    txt = open(fp, "r", encoding="utf-8", errors="ignore").read()
                    if txt.strip():
                        col.upsert(ids=[f"ws::{rel}"], documents=[f"FILE: {rel}\n{txt[:3500]}"], metadatas=[{"kind": "doc", "file": rel}])
                        count += 1
                except Exception:
                    pass
    lessons_p = f"{MEMORY_DIR}/lessons.json"
    if os.path.exists(lessons_p):
        for idx, ls in enumerate(json.load(open(lessons_p, "r", encoding="utf-8"))):
            col.upsert(ids=[f"lesson::{idx}"], documents=[f"{ls.get('topic','')}: {ls.get('lesson','')}"], metadatas=[{"kind": "lesson"}])
            count += 1
    return f"✅ تمت فهرسة {count} عنصر في ChromaDB بنجاح (الإجمالي في القاعدة: {col.count()})."

def rag_search_memory(query: str, n_results: int = 5) -> str:
    """بحث ذكي بالمعنى في ChromaDB عبر الدروس والأخطاء السابقة ووثائق المشاريع"""
    print(f"🔍 [ChromaDB RAG بحث]: {query}")
    col = _get_collection()
    total = col.count()
    if total == 0:
        rag_index_workspace()
        total = col.count()
    res = col.query(query_texts=[query], n_results=min(n_results, max(1, total)))
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    out = [{"kind": m.get("kind"), "content": d[:800]} for d, m in zip(docs, metas)]
    return json.dumps(out, ensure_ascii=False, indent=2)

def save_session_episode(summary: str, outcome: str = "success") -> str:
    """حفظ ملخص الجلسة في Episodic Memory + ChromaDB"""
    print("📓 [حفظ حلقة جديدة في Episodic Memory]")
    entry = {"time": datetime.now().isoformat(), "outcome": outcome, "summary": summary}
    open(EPISODES_FILE, "a", encoding="utf-8").write(json.dumps(entry, ensure_ascii=False) + "\n")
    ep_id = f"episode::{int(datetime.now().timestamp())}"
    index_memory_item(ep_id, f"[{outcome}] {summary}", kind="episode")
    return "تم حفظ ملخص الجلسة في الذاكرة الحية!"

def get_recent_episodes(limit: int = 3) -> list:
    if not os.path.exists(EPISODES_FILE):
        return []
    lines = [l.strip() for l in open(EPISODES_FILE, "r", encoding="utf-8") if l.strip()]
    return [json.loads(l) for l in lines[-limit:]]

def get_project_graph(focus_file: str = "") -> str:
    """خريطة العلاقات بين ملفات بايثون في المشروع (Project Graph via AST)"""
    print("🕸️ [تحليل خريطة علاقات المشروع Project Graph]")
    graph = {}
    py_files = {}
    for root, dirs, files in os.walk(WORKSPACE):
        dirs[:] = [d for d in dirs if d not in ("__pycache__", ".pytest_cache", ".git", "node_modules")]
        for fn in files:
            if fn.endswith(".py"):
                fp = os.path.join(root, fn)
                rel = os.path.relpath(fp, WORKSPACE)
                py_files[os.path.splitext(fn)[0]] = rel
                py_files[rel.replace("/", ".").replace(".py", "")] = rel
                try:
                    tree = ast.parse(open(fp, "r", encoding="utf-8", errors="ignore").read())
                    imps, defs = [], []
                    for node in ast.walk(tree):
                        if isinstance(node, ast.Import):
                            imps.extend(a.name for a in node.names)
                        elif isinstance(node, ast.ImportFrom) and node.module:
                            imps.append(node.module)
                        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                            if getattr(node, "col_offset", 0) == 0:
                                defs.append(f"{type(node).__name__}:{node.name}@{node.lineno}")
                    graph[rel] = {"imports": sorted(set(imps)), "symbols": defs[:20], "depends_on_local": []}
                except Exception as e:
                    graph[rel] = {"error": str(e)}

    for rel, info in graph.items():
        if "imports" in info:
            local_deps = []
            for imp in info["imports"]:
                base = imp.split(".")[0]
                if imp in py_files and py_files[imp] != rel:
                    local_deps.append(py_files[imp])
                elif base in py_files and py_files[base] != rel:
                    local_deps.append(py_files[base])
            info["depends_on_local"] = sorted(set(local_deps))

    if focus_file and focus_file in graph:
        return json.dumps({focus_file: graph[focus_file]}, ensure_ascii=False, indent=2)
    return json.dumps({"total_py_files": len(graph), "graph": graph}, ensure_ascii=False, indent=2)
