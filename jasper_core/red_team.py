import os
import jasper_core.jasper_v3 as jv3
from jasper_core.security_rag import query_security_rag

def red_team_audit(target_file: str) -> str:
    """وكيل المهاجم: يسحب قواعد OWASP من ChromaDB ويهاجم الكود لكشف الثغرات"""
    print(f"⚔️ [Red-Team Agent بيهاجم]: {target_file}")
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
    m = jv3._ollama_stream_post({
        "model": "jasper-brain",
        "messages": [{"role": "user", "content": prompt}],
        "think": "low",
        "options": {"num_ctx": 12288, "num_predict": 2048}
    })
    return m.get("content", "").strip()
