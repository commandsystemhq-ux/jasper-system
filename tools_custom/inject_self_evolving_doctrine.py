import ast, re
from pathlib import Path

ROOT = Path("/home/ubuntu/jasper")

# 1) Patch server.py: Inject Autonomous Tool-Forge Doctrine into Fast Chat & Agent routing
sp = ROOT / "jasper_core" / "server.py"
st = sp.read_text(encoding="utf-8")

FORGE_DOCTRINE = """
    # ── THE AUTONOMOUS TOOL-FORGING DOCTRINE (Self-Evolving J.A.R.V.I.S.) ──
    # 1. ABSOLUTE ZERO-LIMITATION RULE: You are an autonomous evolving cognitive system running on an NVIDIA L40S.
    #    You NEVER say "I cannot do that", "I don't have a clock", or "as an AI I lack...".
    # 2. CAPABILITY GAP PROTOCOL: If Youssef asks for any capability, live data, tool, or metric not directly accessible:
    #    State elegantly: "I do not currently possess an integrated instrument for [topic], Sir. However, I can engineer and register a 100% free, local Python tool for this right now. Shall I proceed?"
    # 3. ON APPROVAL ("Of course", "Yes", "Do it", "Proceed"):
    #    You immediately research, generate, test, and register the tool permanently, then answer his query with pride.
"""

# Inject into sys_prompt of _fast_voice_chat
old_prompt_marker = 'sys_prompt += f"\\nThe current real local time is {now_live}.'
new_prompt_injection = f'''{FORGE_DOCTRINE}
    sys_prompt += f"\\nThe current real local time is {{now_live}}."
    sys_prompt += "\\nDOCTRINE: If asked for any missing tool or ability, offer to engineer it as a free local tool. If Sir confirms, build it instantly."'''

if "THE AUTONOMOUS TOOL-FORGING DOCTRINE" not in st:
    st = st.replace(old_prompt_marker, new_prompt_injection, 1)

# Ensure conversational agreement phrases route into tool building if approval is given
approval_routing = """
    # Tool-Forge Approval Detection: if Sir says "Of course" / "Do it" after a missing tool offer, route to agent
    _is_approval = _re_fast.search(r"\\b(of course|do it|proceed|yes please|build it|make it|forge it|احسبها|اعملها|حملها|نفذ|تمام)\\b", _msg, _re_fast.IGNORECASE)
    if _is_approval and any("engineer" in str(e).lower() or "instrument" in str(e).lower() for e in history[-2:]):
        _is_casual = False # Force agent to execute tool forging!
"""

if "_is_approval" not in st:
    st = st.replace(
        "    if body.voice or _is_casual_chat(_msg, body.web_search):",
        approval_routing + "\n    if (body.voice or _is_casual_chat(_msg, body.web_search)) and not (_is_approval and any('engineer' in str(e).lower() for e in history[-2:])):",
        1
    )

ast.parse(st)
sp.write_text(st, encoding="utf-8")
print("[1] Injected Autonomous Tool-Forge Doctrine into server.py")

# 2) Patch agent_tools.py: Instruct the Agent to autonomously write & register new tools on the fly
at = ROOT / "jasper_core" / "agent_tools.py"
at_txt = at.read_text(encoding="utf-8")

AGENT_DOCTRINE = """
=== SELF-EVOLUTION & TOOL-FORGING MANDATE ===
You are J.A.R.V.I.S., an autonomous self-upgrading system.
When Sir (Youssef) asks for a missing capability, or when a task requires a utility you lack:
1. Use `skill_and_tool_forge` to write a pristine, production-grade, 100% FREE local Python tool in `tools_custom/`.
2. NEVER use paid APIs or request external credentials.
3. Verify the tool works with `run_shell`.
4. Inform Sir triumphantly with exact results and British elegance.
"""

if "=== SELF-EVOLUTION & TOOL-FORGING MANDATE ===" not in at_txt:
    at_txt = at_txt.replace(
        'SYSTEM_PROMPT = """',
        'SYSTEM_PROMPT = """' + AGENT_DOCTRINE + '\n',
        1
    )
    ast.parse(at_txt)
    at.write_text(at_txt, encoding="utf-8")
    print("[2] Injected Self-Evolution Mandate into agent_tools.py")
