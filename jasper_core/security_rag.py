import chromadb

CHROMA_PATH = "/kaggle/working/jasper/memory/chroma_db"

OWASP_SECURITY_KB = [
    {"id": "owasp_sqli", "title": "SQL Injection Prevention",
     "rule": "NEVER build SQL queries with f-strings, %, or string concatenation. ALWAYS use parameterized queries (?, %s, :param) or ORM bound parameters."},
    {"id": "owasp_tenant_rls", "title": "Multi-Tenant Isolation & PostgreSQL RLS",
     "rule": "Every multi-tenant table MUST have organization_id/branch_id. Enforce PostgreSQL ENABLE + FORCE ROW LEVEL SECURITY with SET LOCAL app.current_org."},
    {"id": "owasp_idor", "title": "Broken Object Level Authorization (IDOR/BOLA)",
     "rule": "On every GET/PUT/DELETE by record ID, verify ownership (WHERE id = :id AND org_id = :current_org)."},
    {"id": "owasp_race", "title": "Race Conditions & Financial/Inventory Integrity",
     "rule": "Prevent negative balances or double-spending using atomic SQL updates (UPDATE items SET stock = stock - :qty WHERE id = :id AND stock >= :qty) or SELECT ... FOR UPDATE."},
    {"id": "owasp_webhook", "title": "Webhook Signature & Idempotency",
     "rule": "Verify webhook HMAC signatures with hmac.compare_digest() and enforce idempotency using a UNIQUE event_id constraint."},
    {"id": "owasp_xss", "title": "Cross-Site Scripting (XSS)",
     "rule": "Never inject untrusted user or DB strings directly into raw HTML/innerHTML. Escape output or use textContent."},
    {"id": "owasp_path_cmd", "title": "Path Traversal & Command Injection",
     "rule": "Resolve paths with os.path.realpath() and check prefix. Never pass user input into subprocess(..., shell=True), eval(), or exec()."},
    {"id": "owasp_bind", "title": "Network Binding, CORS & Secrets Hygiene",
     "rule": "Avoid binding to 0.0.0.0 unless behind a hardened proxy. Never use wildcard CORS (*) with credentials=True. Keep secrets in env/keychain."}
]

def index_security_kb() -> str:
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    col = client.get_or_create_collection("security_kb")
    col.upsert(
        ids=[x["id"] for x in OWASP_SECURITY_KB],
        documents=[f"{x['title']}: {x['rule']}" for x in OWASP_SECURITY_KB],
        metadatas=[{"title": x["title"]} for x in OWASP_SECURITY_KB]
    )
    return f"✅ تم حقن {len(OWASP_SECURITY_KB)} قاعدة أمنية موثوقة (OWASP/RLS) في ChromaDB!"

def query_security_rag(query: str, n_results: int = 4) -> str:
    print(f"📚 [استرجاع قواعد OWASP من ChromaDB]: {query}")
    client = chromadb.PersistentClient(path=CHROMA_PATH)
    col = client.get_or_create_collection("security_kb")
    if col.count() == 0:
        index_security_kb()
    res = col.query(query_texts=[query], n_results=n_results)
    docs = res.get("documents", [[]])[0]
    return "\n".join(f"- {d}" for d in docs)
