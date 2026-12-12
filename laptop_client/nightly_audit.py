import os, json, subprocess
from datetime import datetime

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

def run_nightly_audit():
    sec = subprocess.run(["python3", "-m", "pytest", "tests_security/", "-q"], cwd=BASE_DIR, capture_output=True, text=True)
    ws_tests = subprocess.run(["python3", "-m", "pytest", "workspace/", "-q"], cwd=BASE_DIR, capture_output=True, text=True)
    report = {
        "date": datetime.now().isoformat(),
        "security_tests_ok": sec.returncode == 0,
        "workspace_tests_ok": ws_tests.returncode == 0,
        "security_summary": sec.stdout.strip().splitlines()[-1] if sec.stdout else "",
        "workspace_summary": ws_tests.stdout.strip().splitlines()[-1] if ws_tests.stdout else "",
    }
    out = os.path.join(BASE_DIR, "logs", "nightly_audit_latest.json")
    open(out, "w", encoding="utf-8").write(json.dumps(report, ensure_ascii=False, indent=2))
    print("🌙 تقرير المراجعة الليلية:", json.dumps(report, ensure_ascii=False, indent=2))
    return report

if __name__ == "__main__":
    run_nightly_audit()
