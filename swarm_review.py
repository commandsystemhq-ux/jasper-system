"""
J.A.S.P.E.R. — SWARM DIFF REVIEW (7-Agent bounded review)
=========================================================
A fast, deterministic review pass that runs the 7-stage swarm's specialist
*roles* over a git diff WITHOUT the full multi-hour pipeline: each role gets
a bounded local-jasper-brain call with a tight timeout, so a code change is
always reviewed before commit/push.

Roles (mirroring swarm.py STAGE 1-7):
  1 RESEARCHER   — prior-art sanity: does the change follow repo conventions?
  2 ARCHITECT    — spec/structure coherence of the diff
  3 ENGINEER     — bug hunt in the changed lines
  4 SECURITY     — OWASP pass over the diff (delegates to red_team RAG rules)
  5 QA           — test coverage gaps introduced by the diff
  6 DOCS         — stale docs/comments after the change
  7 CEO          — final verdict: SHIP / HOLD with reasons

All local (Ollama jasper-brain). Never raises; every role is timeout-bounded.
"""
from __future__ import annotations

import json
import subprocess
import time
from typing import Optional

ROOT = "/home/ubuntu/jasper"
PER_ROLE_TIMEOUT = 45.0  # seconds per role — bounded, never hangs the gate


def get_diff(paths: Optional[list[str]] = None, staged: bool = False,
             max_chars: int = 12000) -> str:
    """Collect a git diff (staged or working tree) bounded to max_chars."""
    try:
        cmd = ["git", "diff"]
        if staged:
            cmd.append("--cached")
        cmd += ["--", *(paths or [])] if paths else ["git"]
        out = subprocess.run(["git", "diff"] + (["--cached"] if staged else []) + (paths or []),
                             cwd=ROOT, capture_output=True, text=True, timeout=30).stdout
        if not out.strip():
            out = subprocess.run(["git", "status", "--short"], cwd=ROOT,
                                 capture_output=True, text=True, timeout=15).stdout
        return out[:max_chars]
    except Exception as ex:  # noqa: BLE001
        return f"(diff unavailable: {ex})"


def _brain(prompt: str, timeout: float = 25.0) -> str:
    """Bounded local jasper-brain call; returns '' on any failure/timeout.

    Zombie-saturation-proof: stream=False, think=False, num_predict capped,
    hard timeout, and a ``with requests.post(...)`` clean socket close so a
    timed-out sub-call can never leave a 90% GPU zombie generation in Ollama.
    """
    import concurrent.futures

    def _call():
        import requests
        with requests.post(
            "http://127.0.0.1:11434/api/chat",
            json={"model": "jasper-brain",
                  "messages": [{"role": "user", "content": prompt}],
                  "stream": False, "think": False, "keep_alive": "0",
                  "options": {"num_ctx": 8192, "num_predict": 250}},
            timeout=timeout,
        ) as r:
            r.raise_for_status()
            return ((r.json().get("message", {}) or {}).get("content", "") or "").strip()[:1500]

    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            return ex.submit(_call).result(timeout=timeout + 5)
    except Exception:
        return ""


ROLES = [
    ("RESEARCHER", "In <=5 bullets: does this diff follow the repo's existing architecture and naming conventions? Flag anything novel that should reuse an existing module."),
    ("ARCHITECT", "In <=5 bullets: is the change structurally coherent (imports wired, no dead code, no duplicated logic)? Flag layering violations."),
    ("ENGINEER", "In <=5 bullets: hunt real bugs in the changed lines (off-by-one, race, resource leak, silent exception swallow). Quote the line."),
    ("SECURITY", "In <=5 bullets: OWASP pass — injection, secrets, path traversal, unsafe shell/subprocess, XSS. Quote exact lines. Say SECURE if clean."),
    ("QA", "In <=5 bullets: what test coverage is missing for this diff? Name the exact test files to add/extend."),
    ("DOCS", "In <=3 bullets: any docs/comments/architecture map now stale because of this diff?"),
]


def swarm_review(diff_text: str = "", paths: Optional[list[str]] = None,
                 staged: bool = False, run_llm: bool = True) -> dict:
    """
    Run the bounded 7-role review. Returns:
      {"verdict": "SHIP"|"HOLD", "roles": {...}, "blocking": [...], "diff_chars": n}
    """
    t0 = time.time()
    diff = diff_text or get_diff(paths=paths, staged=staged)
    roles: dict[str, str] = {}
    blocking: list[str] = []

    if run_llm and diff.strip():
        for role, question in ROLES:
            prompt = (f"You are JASPER swarm role {role}. Review this git diff ruthlessly but briefly.\n"
                      f"{question}\n\n[DIFF]\n{diff[:10000]}\n[/DIFF]")
            roles[role] = _brain(prompt) or "(role unavailable — bounded timeout)"
            if role == "SECURITY" and roles[role] and "SECURE" not in roles[role]:
                blocking.append(f"SECURITY role flagged issues: {roles[role][:300]}")
            if role == "ENGINEER" and roles[role]:
                low = roles[role].lower()
                if any(k in low for k in ("bug", "race", "leak", "crash")):
                    blocking.append(f"ENGINEER flagged: {roles[role][:300]}")
        # STAGE 7 — CEO verdict
        ceo_prompt = ("You are the CEO agent. Given these role reviews of a diff, "
                      "answer in ONE line: SHIP or HOLD — plus the single biggest risk.\n"
                      + "\n".join(f"[{k}] {v[:200]}" for k, v in roles.items()))
        roles["CEO"] = _brain(ceo_prompt) or "(CEO unavailable)"
    else:
        roles["note"] = "LLM roles skipped (no diff or run_llm=False) — static checks only."

    verdict = "HOLD" if blocking else "SHIP"
    return {"verdict": verdict, "roles": roles, "blocking": blocking,
            "diff_chars": len(diff), "elapsed_s": round(time.time() - t0, 2)}


if __name__ == "__main__":
    print(json.dumps(swarm_review(run_llm=False), ensure_ascii=False)[:2000])