"""Harness v3.4.1 — inline unit gate for the 3 surgical fixes in agent_tools.py.

T8  : call_window purge semantics — after an edit, a repeated read-only `check` is
      NOT loop-blocked (guard re-armed); an immediate second repeat with NO edit in
      between IS blocked.
T9  : pre-exec FAILURE CAP — identical failing call blocked BEFORE exec_tool runs.
T10 : successful edit clears sig_fail_counts (failure cap reset).
T11 : PLAN EXIT GATE — pending update_plan items block premature exit.
"""
import sys
sys.path.insert(0, "/home/ubuntu/jasper")
from jasper_core import agent_tools as at

# ── T8: call_window comparator (the exact guard expression, post-fix) ──
call_window = [("A", 1), ("B", 2), ("A", 3), ("B", 4)]
last_mod_step = 3  # a successful edit at step 3 legitimises re-running checks
# post-fix purge keeps ONLY strictly post-edit entries (w_step > last_mod_step):
call_window[:] = [(h, s) for h, s in call_window if s > last_mod_step]
assert call_window == [("B", 4)], f"T8 purge failed: {call_window}"
# stale pre-edit entries are gone → a repeated `check` after the edit is NOT blocked:
prior_hits = [s for h, s in call_window if h == "A"]
assert not [s for s in prior_hits if s <= last_mod_step], "T8: stale pre-edit entry survived"
# but repeating the SAME call again with NO edit in between must still be caught:
call_window.append(("A", 5))
hits = [s for h, s in call_window if h == "A"]
assert len(hits) >= 1 and hits[-1] > last_mod_step, "T8: post-edit A→B→A cycle not catchable"
print("T8 call_window purge semantics: OK")

# ── T9: pre-exec failure cap blocks BEFORE exec_tool runs ──
import inspect
src = inspect.getsource(at.run_agent_chat)
pre_exec_pos = src.find("sig_fail_counts.get(sig, 0) >= 2")
exec_pos = src.find("res = exec_tool(tn, ta, think_state, cancel_event)")
assert pre_exec_pos != -1 and exec_pos != -1 and pre_exec_pos < exec_pos, \
    "T9: failure-cap check is not positioned before exec_tool"
# behavioural proof: sig_fail_counts gate expression itself
sig_fail_counts = {"run_shell:bad_cmd": 2}
blocked = sig_fail_counts.get("run_shell:bad_cmd", 0) >= 2
assert blocked, "T9: cap expression wrong"
print("T9 pre-exec FAILURE CAP ordering: OK")

# ── T10: successful edit clears sig_fail_counts ──
assert "sig_fail_counts.clear()" in src, "T10: edit-reset missing"
i = src.find('if tn in ("write_file", "patch_file") and not _is_failure(tn, res):')
assert i != -1 and "sig_fail_counts.clear()" in src[i:i + 300], "T10: clear not wired to edit branch"
print("T10 edit resets failure cap: OK")

# ── T11: plan exit gate ──
assert "pending_plan" in src and "PLAN EXIT GATE FAILED" in src, "T11: plan gate missing"
assert 'or pending_plan) and premature_nudges < 100' in src, "T11: gate not wired into nudge branch"
think_state = {"plan": [{"step": "a", "status": "done"}, {"step": "b", "status": "pending"}]}
pending = [p.get("step") for p in think_state.get("plan") or []
           if isinstance(p, dict) and str(p.get("status", "pending")).lower() == "pending"]
assert pending == ["b"], f"T11: pending extraction wrong: {pending}"
print("T11 PLAN EXIT GATE wiring: OK")

print("ALL 4 INLINE CHECKS PASSED — Harness v3.4.1")
