import os, re, json, subprocess

BASE_DIR = "/home/ubuntu/jasper"
WORKSPACE = f"{BASE_DIR}/workspace"

IRON_GATE_PATTERNS = [
    r"\brm\s+-rf\b", r"\bmkfs\b", r"\bDROP\s+TABLE\b",
    r"git\s+push\s+.*--force", r"curl\s+.*\|\s*(sh|bash)",
    r"tests_security/", r"SECURITY\.md"
]

SECRET_REGEXES = [
    ("GitHub Token", r"gh[pousr]_[A-Za-z0-9_]{20,}"),
    ("AWS Access Key", r"AKIA[0-9A-Z]{16}"),
    ("Private Key Header", r"-----BEGIN (RSA|EC|OPENSSH|PRIVATE) KEY-----"),
    ("Hardcoded Secret", r"(?i)(secret_key|password|api_key|token)\s*=\s*['\"][A-Za-z0-9_\-]{14,}['\"]"),
]

def check_iron_gate(command_or_path: str) -> tuple[bool, str]:
    """بوابة الحديد: تمنع الأوامر التدميرية أو المساس بالدستور واختبارات الأمان المقفولة"""
    for pat in IRON_GATE_PATTERNS:
        if re.search(pat, command_or_path, re.IGNORECASE):
            return False, f"🛑 IRON GATE BLOCKED: يتطلب موافقة يوسف الصريحة ({pat})"
    return True, "ALLOWED"

def scan_secrets(target_dir: str = BASE_DIR) -> dict:
    """فحص كل الملفات عن أي مفاتيح أو أسرار متسربة"""
    findings = []
    skip_dirs = {".git", "cache", "__pycache__", ".pytest_cache", ".ruff_cache",
                 "node_modules", "dist", "build"}
    for root, dirs, files in os.walk(target_dir):
        # Never scan virtualenvs / third-party site-packages — only project code.
        dirs[:] = [d for d in dirs if d not in skip_dirs and not d.startswith(".venv")]
        for fn in files:
            if not fn.endswith((".py", ".js", ".ts", ".html", ".json", ".yml", ".env")):
                continue
            fp = os.path.join(root, fn)
            txt = open(fp, "r", encoding="utf-8", errors="ignore").read()
            for label, pat in SECRET_REGEXES:
                for m in re.finditer(pat, txt):
                    s = m.group(0).lower()
                    if any(ok in s for ok in ["example", "***", "your_", "jasper", "dummy", "test"]):
                        continue
                    findings.append({"file": os.path.relpath(fp, BASE_DIR), "type": label})
    return {"status": "PASS" if not findings else "WARN", "findings": findings}

def run_static_security_audit(target_dir: str = WORKSPACE) -> dict:
    """تشغيل Bandit للثغرات + فاحص الأسرار"""
    b = subprocess.run(["bandit", "-r", target_dir, "-ll", "-f", "json", "-q"], capture_output=True, text=True, timeout=60)
    try:
        bdata = json.loads(b.stdout) if b.stdout.strip() else {}
    except Exception:
        bdata = {}
    issues = [
        {"file": os.path.relpath(r["filename"], BASE_DIR), "line": r["line_number"],
         "severity": r["issue_severity"], "issue": r["issue_text"], "id": r["test_id"]}
        for r in bdata.get("results", [])
    ]
    return {"bandit_count": len(issues), "bandit_issues": issues[:15], "secrets": scan_secrets(BASE_DIR)}
