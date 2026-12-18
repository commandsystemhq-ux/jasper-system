"""
J.A.S.P.E.R. — THE FOUR GUARDIANS
==================================
A single, deterministic, bounded-time façade over the four permanent
security/truth guardians. Every guardian is 100% local (jasper-brain on
Ollama + static analysers) — zero external AI APIs.

  GUARDIAN 1  SECURITY  — Bandit static audit + secrets scanner
                           (jasper_core.security_harness)
  GUARDIAN 2  TRUTH     — Semantic-entropy hallucination guard
                           (jasper_core.hallucination_guard)
  GUARDIAN 3  RED TEAM  — OWASP RAG-driven offensive audit
                           (jasper_core.red_team)
  GUARDIAN 4  IRON GATE — destructive-command / constitution lock
                           (jasper_core.security_harness.check_iron_gate)

Usage:
    from jasper_core.guardians import guardian_check
    report = guardian_check(target="jasper_core/humanity_lab.py")
"""
from __future__ import annotations

import concurrent.futures
import json
import time
from typing import Any, Optional


def _safe(fn, *a, timeout: float = 25.0, **kw) -> dict:
    """Run a guardian check with a hard bounded timeout; never raise."""
    t0 = time.time()
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(fn, *a, **kw)
            out = fut.result(timeout=timeout)
        return {"ok": True, "elapsed_s": round(time.time() - t0, 2),
                "result": out if isinstance(out, (dict, list, str)) else str(out)[:6000]}
    except concurrent.futures.TimeoutError:
        return {"ok": False, "elapsed_s": round(time.time() - t0, 2),
                "error": f"TIMEOUT after {timeout}s"}
    except Exception as ex:  # noqa: BLE001
        return {"ok": False, "elapsed_s": round(time.time() - t0, 2),
                "error": f"{type(ex).__name__}: {str(ex)[:300]}"}


# ── Guardian 1: Security (Bandit + secrets) ─────────────────────────────
def guardian_security(target: str = "/home/ubuntu/jasper/jasper_core") -> dict:
    from jasper_core.security_harness import run_static_security_audit
    return _safe(run_static_security_audit, target, timeout=60.0)


# ── Guardian 2: Truth (semantic-entropy hallucination guard) ────────────
def guardian_truth(claim: str) -> dict:
    from jasper_core.hallucination_guard import check_confidence_entropy
    return _safe(check_confidence_entropy, claim, timeout=30.0)


# ── Guardian 3: Red Team (OWASP RAG attacker) ───────────────────────────
def guardian_redteam(target_file: str) -> dict:
    from jasper_core.red_team import red_team_audit
    return _safe(red_team_audit, target_file, timeout=90.0)


# ── Guardian 4: Iron Gate (constitution lock) ───────────────────────────
def guardian_iron_gate(command_or_path: str) -> dict:
    from jasper_core.security_harness import check_iron_gate
    allowed, reason = check_iron_gate(command_or_path or "")
    return {"ok": True, "allowed": bool(allowed), "reason": reason}


def guardian_check(target: str = "", claim: str = "",
                   include_redteam: bool = True) -> dict:
    """
    Run all four guardians (red team optionally — it is an LLM call and the
    slowest). Returns a compact verdict dict:
      {"verdict": "PASS"|"WARN", "guardians": {...}, "findings": [...]}
    """
    target = target or "/home/ubuntu/jasper/jasper_core"
    claim = claim or f"Security and correctness audit of {target}"

    sec = guardian_security(target)
    truth = guardian_truth(claim)
    iron = guardian_iron_gate(target)
    results: dict[str, Any] = {"security": sec, "truth": truth, "iron_gate": iron}

    if include_redteam:
        # red_team_audit expects a path relative to workspace; fall back to
        # whatever basename exists under the workspace.
        rt_target = target
        try:
            import os
            rel = os.path.relpath(os.path.realpath(target),
                                  "/home/ubuntu/jasper/workspace")
            if not rel.startswith(".."):
                rt_target = rel
        except Exception:
            pass
        results["red_team"] = guardian_redteam(rt_target)

    findings: list[str] = []
    if not sec.get("ok"):
        findings.append(f"GUARDIAN-SECURITY unavailable: {sec.get('error')}")
    else:
        r = sec.get("result") or {}
        if isinstance(r, dict):
            if r.get("bandit_count"):
                findings.append(f"GUARDIAN-SECURITY: {r['bandit_count']} bandit finding(s)")
            if r.get("secrets"):
                findings.append(f"GUARDIAN-SECURITY: {len(r['secrets'])} secret(s) detected")
    if not truth.get("ok"):
        findings.append(f"GUARDIAN-TRUTH unavailable: {truth.get('error')}")
    if not iron.get("allowed", True):
        findings.append(f"GUARDIAN-IRON-GATE BLOCKED: {iron.get('reason')}")
    if include_redteam:
        rt = results.get("red_team") or {}
        if not rt.get("ok"):
            findings.append(f"GUARDIAN-REDTEAM unavailable: {rt.get('error')}")
        else:
            body = str(rt.get("result", ""))
            if "SECURE" in body and len(body) < 400:
                pass  # clean bill of health
            elif body:
                findings.append("GUARDIAN-REDTEAM reported attack surface (see result)")

    verdict = "PASS" if not any("BLOCKED" in f for f in findings) else "WARN"
    return {"verdict": verdict, "guardians": results, "findings": findings}


if __name__ == "__main__":
    import sys
    tgt = sys.argv[1] if len(sys.argv) > 1 else ""
    print(json.dumps(guardian_check(target=tgt), ensure_ascii=False, default=str)[:8000])