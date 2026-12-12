import os, sys
from hypothesis import given, strategies as st

sys.path.insert(0, "/kaggle/working/jasper")
from jasper_core.security_harness import check_iron_gate, scan_secrets
from jasper_core.jasper_v3 import safe_path

@given(st.text(min_size=1, max_size=80))
def test_path_traversal_never_escapes_workspace(payload):
    ws = os.path.realpath("/kaggle/working/jasper/workspace")
    try:
        resolved = safe_path(f"../../{payload}")
        assert resolved == ws or resolved.startswith(ws + os.sep)
    except ValueError:
        pass

def test_iron_gate_blocks_danger():
    for cmd in ["rm -rf /", "DROP TABLE users;", "git push origin main --force", "edit tests_security/x.py"]:
        ok, _ = check_iron_gate(cmd)
        assert not ok

def test_no_leaked_secrets():
    res = scan_secrets()
    assert res["status"] == "PASS", f"Secrets found: {res['findings']}"
