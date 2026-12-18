import os
import requests
# NOTE: do NOT import jasper_core.jasper_v3 at module scope — jasper_v3
# imports red_team at its module scope (circular). jv3 is only needed for
# jv3.WORKSPACE, resolved lazily inside the function.
from jasper_core.security_rag import query_security_rag

def red_team_audit(target_file: str) -> str:
    """وكيل المهاجم: يسحب قواعد OWASP من ChromaDB ويهاجم الكود لكشف الثغرات"""
    print(f"⚔️ [Red-Team Agent بيهاجم]: {target_file}")
    import jasper_core.jasper_v3 as jv3  # lazy import breaks circular dependency
    fp = os.path.realpath(os.path.join(jv3.WORKSPACE, target_file))
    if not os.path.exists(fp):
        return f"الملف مش موجود: {target_file}"
    code = open(fp, "r", encoding="utf-8").read()[:12000]
    rules = query_security_rag(f"web API database HTML subprocess security vulnerabilities for {target_file}", n_results=5)
    prompt = (
        "You are JASPER Red-Team Security Attacker. Break this code ruthlessly!\n"
        f"Use ONLY these retrieved OWASP/Security rules as your checklist:\n{rules}\n\n"
        f"Target file: {target_file}\n[CODE]\n{code}\n[/CODE]\n\n"
        "Report in Egyptian Arabic (concise bullets):\n"
        "1) Real exploitable vulnerabilities found (exact line, PoC attack payload, severity).\n"
        "2) Exact code fix for each vulnerability.\n"
        "If completely secure, say SECURE."
    )
    # Zombie-saturation-proof bounded sub-call: non-streamed, think off,
    # num_predict capped at 600, hard 25s timeout, clean socket close
    # (with-block) so a timeout never leaves a 90% GPU zombie generation.
    try:
        with requests.post(
            "http://127.0.0.1:11434/api/chat",
            json={
                "model": "jasper-brain",
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "think": False,
                "keep_alive": "0",
                "options": {"num_ctx": 4096, "num_predict": 600},
            },
            timeout=25,
        ) as r:
            r.raise_for_status()
            content = ((r.json().get("message") or {}).get("content") or "").strip()
            return content if content else "(red-team sub-call returned empty — bounded timeout)"
    except Exception as ex:  # noqa: BLE001 — bounded: degrade, never raise
        return f"(red-team unavailable: {type(ex).__name__})"
