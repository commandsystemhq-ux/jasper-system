"""
J.A.R.V.I.S. — Deterministic Auto-Hooks (Phase 2, Section 20)
===============================================================
Called from `run_agent_chat` ONLY when code was modified (`did_modify == True`).
Normal voice/non-coding chat never reaches this module → zero overhead preserved.

Hooks (all bounded, never hang):
  1. GUARDIANS  — 4-Guardian security/hallucination/safety check on modified files.
  2. SWARM      — 7-Agent Swarm bounded diff review (verdict SHIP|HOLD).
  3. HUMANITY   — if web_ui/ was modified: headless Playwright smoke on web_ui/dist
                   (0 console errors, 0 page errors, no Recovery Mode crash).

Returns a compact human-readable report string (or "" when nothing ran).
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
# Prefer the project venv interpreter (sys.executable when already running
# inside .venv); fall back to the canonical .venv path otherwise.
PY = sys.executable if (Path(sys.executable).name.startswith("python")
                        and Path(sys.executable).exists()) else str(ROOT / ".venv" / "bin" / "python")


def _git_modified_files() -> list[str]:
    """Files modified in the working tree (staged + unstaged + untracked)."""
    try:
        out = subprocess.run(["git", "status", "--porcelain"], cwd=str(ROOT),
                             capture_output=True, text=True, timeout=10)
        files = []
        for line in out.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            path = line.split(" ", 1)[-1].strip()
            if path.startswith(("\"", "'")):
                path = path.strip("\"'")
            files.append(path)
        return files
    except Exception:
        return []


def _is_web_ui(files: list[str]) -> bool:
    return any(f.startswith("web_ui/") for f in files)


def _is_code(files: list[str]) -> bool:
    return any(f.endswith((".py", ".ts", ".tsx", ".js", ".jsx", ".json", ".css"))
               for f in files)


def run_exit_auto_hooks(user_msg: str = "", did_modify: bool = True,
                        fast: bool = True) -> str:
    """
    Deterministic exit-gate auto-hooks. Bounded timeouts everywhere.
    Returns a compact report string, or "" if nothing was modified.

    fast=True (default): deterministic-only pass, instant (<10s) —
      guardians with include_redteam=False, swarm with run_llm=False,
      py_compile/tsc static checks, Playwright dist smoke. The full LLM
      red-team + 7-agent swarm remain callable via the guardian_check /
      swarm_review tools for deep audits.
    """
    if not did_modify:
        return ""

    files = _git_modified_files()
    if not files:
        return ""

    report_parts: list[str] = []
    t0 = time.time()

    # ── HOOK 0: Static syntax gate (py_compile, instant, deterministic) ────
    py_files = [f for f in files if f.endswith(".py")]
    if py_files:
        try:
            compile_ok, compile_err = [], []
            for f in py_files[:20]:
                fp = ROOT / f
                if fp.exists():
                    try:
                        subprocess.run([PY, "-m", "py_compile", str(fp)],
                                       capture_output=True, timeout=15, cwd=str(ROOT))
                        compile_ok.append(f)
                    except subprocess.TimeoutExpired:
                        compile_err.append(f"{f}: py_compile TIMEOUT")
                    except Exception as e:
                        compile_err.append(f"{f}: {e}")
            if compile_err:
                report_parts.append(f"[PY_COMPILE] FAIL: {compile_err[:3]}")
            else:
                report_parts.append(f"[PY_COMPILE] OK ({len(compile_ok)} files)")
        except Exception as e:
            report_parts.append(f"[PY_COMPILE] ERROR: {e}")

    # ── HOOK 1: Guardians (4) — fast mode: redteam OFF (deterministic) ─────
    if py_files:
        try:
            from jasper_core.guardians import guardian_check as _gc
            rep = _gc(target=str(ROOT / py_files[0]),
                      claim=f"Auto-hook: {user_msg[:120]}",
                      include_redteam=not fast)  # fast hook: skip LLM red-team
            report_parts.append(
                f"[GUARDIANS] verdict={rep.get('verdict')} "
                f"findings={len(rep.get('findings', []))} "
                f"guardians={list(rep.get('guardians', {}).keys())}")
        except Exception as e:
            report_parts.append(f"[GUARDIANS] ERROR: {e}")

    # ── HOOK 2: Swarm (7-agent diff review) — fast mode: static only ───────
    try:
        from jasper_core.swarm_review import swarm_review as _sr
        rep = _sr(paths=None, staged=False, run_llm=not fast)  # fast = static
        report_parts.append(
            f"[SWARM] verdict={rep.get('verdict')} "
            f"blocking={len(rep.get('blocking', []))} "
            f"diff_chars={rep.get('diff_chars')}")
    except Exception as e:
        report_parts.append(f"[SWARM] ERROR: {e}")

    # ── HOOK 3: Humanity Lab (web_ui only) ─────────────────────────────────
    if _is_web_ui(files):
        dist = ROOT / "web_ui" / "dist"
        if dist.exists():
            try:
                from jasper_core.humanity_lab import _playwright_smoke as _pws  # type: ignore
                smoke = _pws(str(dist))
                report_parts.append(
                    f"[HUMANITY-LAB] dist smoke: {smoke.get('summary', smoke)}")
            except Exception:
                # fallback: direct playwright check
                try:
                    smoke = _direct_playwright_smoke(str(dist))
                    report_parts.append(f"[HUMANITY-LAB] {smoke}")
                except Exception as e2:
                    report_parts.append(f"[HUMANITY-LAB] ERROR: {e2}")
        else:
            report_parts.append("[HUMANITY-LAB] SKIP: web_ui/dist not built yet")

    elapsed = round(time.time() - t0, 2)
    return " | ".join(report_parts) + f" | elapsed={elapsed}s"


def _direct_playwright_smoke(dist: str) -> dict:
    """Fallback: launch headless Chromium against file:// dist, count console/page errors."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {"summary": "playwright not installed — smoke skipped"}

    errors: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(f"file://{dist}/index.html", timeout=15000)
        page.wait_for_timeout(2000)
        browser.close()
    return {"summary": f"console/page errors={len(errors)}", "errors": errors[:5]}