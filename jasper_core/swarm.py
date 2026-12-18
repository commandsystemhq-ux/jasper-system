"""
JASPER 7-Stage Autonomous Swarm
===============================
The complete autonomous pipeline — seven specialized agents, each with a
strict tool whitelist, chained into one verifiable delivery:

  STAGE 1  RESEARCHER    prior art: arXiv / OpenAlex / Patents / deep memory
  STAGE 2  ARCHITECT     crisp spec + plan (swarm_spec.md)
  STAGE 3  ENGINEER      modular code + pytest tests inside workspace/
  STAGE 4  SIMULATOR     lint_and_test until green; failure → save_lesson
  STAGE 5  SECURITY      static audit + red-team; patch critical findings
  STAGE 6  TRUTH-GATE    hallucination guard + verified training data
  STAGE 7  INVENTOR      breakthrough upgrades + git commit + CEO report

Entry points (both preserved for agent_tools compatibility):
  run_swarm(goal)     → 7-stage GENERAL pipeline (jasper_v3 toolset)
  run_lab_swarm(goal) → 7-stage LAB pipeline (engineering + memory + security)

Truth doctrine: every stage reports to the next through files in workspace/ —
no stage may claim a result it did not verify on disk. Stage artifacts are
checked with verify_stage_artifacts() and recorded in workspace/swarm_report.json.

CLI:
  python -m jasper_core.swarm "CEO goal" [--lab]
"""
from __future__ import annotations

import json
import os
import time
import traceback

import requests

import jasper_core.jasper_v3 as jv3

OLLAMA_URL = os.getenv("JASPER_OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
MODEL = os.getenv("JASPER_MODEL", "jasper-brain")
WORKSPACE = jv3.WORKSPACE
REPORT_FILE = os.path.join(WORKSPACE, "swarm_report.json")

__all__ = [
    "GENERAL_STAGES", "LAB_STAGES", "GENERAL_ARTIFACTS", "LAB_ARTIFACTS",
    "REPORT_FILE", "run_swarm", "run_lab_swarm", "swarm_status",
    "verify_stage_artifacts", "_run_role", "_run_pipeline", "_lab_registry",
]

# Expected on-disk artifacts per stage key (checked by verify_stage_artifacts).
GENERAL_ARTIFACTS = {
    "research": "swarm_stage1_research.md",
    "architecture": "swarm_spec.md",
    "engineering": None,
    "simulation": None,
    "security": None,
    "truth_gate": None,
    "inventor": None,
}
LAB_ARTIFACTS = {
    "research": "lab_research.md",
    "physics": "lab_physics.md",
    "architecture": "swarm_spec.md",
    "engineering": None,
    "simulation": None,
    "security_truth": None,
    "inventor": None,
}


# ─────────────────────────────────────────────────────────────────────────────
# Core agent loop: chat ⇄ tools until the stage reports back
# ─────────────────────────────────────────────────────────────────────────────
def _chat_stream(payload, read_timeout=600):
    """Stream one Ollama chat turn. The swarm is a background pipeline, so it
    patiently queues behind any live UI chat turn on the single-slot model."""
    r = requests.post(OLLAMA_URL, json=payload, stream=True, timeout=(15, read_timeout))
    r.raise_for_status()
    content_parts, tool_calls, count = [], [], 0
    for line in r.iter_lines():
        if not line:
            continue
        obj = json.loads(line.decode("utf-8"))
        m = obj.get("message", {})
        if m.get("content"):
            content_parts.append(m["content"])
        if m.get("tool_calls"):
            tool_calls.extend(m["tool_calls"])
        count += 1
        if count % 30 == 0:
            print("⚡", end="", flush=True)
    return "".join(content_parts).strip(), tool_calls


def _run_role(role_name, role_prompt, task, allowed_tools, max_steps=100,
              tools_schema=None, tool_map=None):
    """Run one swarm agent: chat ⇄ tool loop until it reports back."""
    tools_schema = jv3.TOOLS_SCHEMA if tools_schema is None else tools_schema
    tool_map = jv3.TOOL_MAP if tool_map is None else tool_map
    tools = [t for t in tools_schema if t["function"]["name"] in allowed_tools]
    messages = [
        {"role": "system", "content": (
            f"You are {role_name}, one stage of Youssef's JASPER 7-Stage Swarm.\n"
            f"{role_prompt}\n"
            "Rules: keep files clean, concise, and modular. NEVER invent results — "
            "only report what you actually verified on disk. End with a crisp summary."
        )},
        {"role": "user", "content": task},
    ]
    for step in range(max_steps):
        print(f"🏢 [{role_name} | step {step + 1}/{max_steps}] ", end="", flush=True)
        t0 = time.time()
        content, tool_calls = _chat_stream({
            "model": MODEL, "messages": messages, "tools": tools,
            "think": False, "stream": True,
            "options": {"num_ctx": 65536, "num_predict": 16384},
        })
        print(f" ({time.time() - t0:.1f}s)")
        assistant_msg = {"role": "assistant", "content": content}
        if tool_calls:
            assistant_msg["tool_calls"] = tool_calls
        messages.append(assistant_msg)

        if not tool_calls:
            if not content:
                messages.append({"role": "user", "content": "Write your final summary of this stage now."})
                content, _ = _chat_stream(
                    {"model": MODEL, "messages": messages, "think": False, "stream": True},
                    read_timeout=600,
                )
            return content or "Done."

        for call in tool_calls:
            fn_name = call["function"]["name"]
            raw_args = call["function"].get("arguments", {})
            fn = tool_map.get(fn_name)
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else (raw_args or {})
                result = fn(**args) if fn else f"Unknown tool: {fn_name}"
            except Exception as e:
                result = f"TOOL ERROR: {e}"
            messages.append({"role": "tool", "name": fn_name, "content": str(result)[:5000]})
    return "Reached step limit."


# ─────────────────────────────────────────────────────────────────────────────
# Lab tool registry: jasper_v3 + engineering lab + deep memory + security
# ─────────────────────────────────────────────────────────────────────────────
def _lab_registry():
    """Merge the jasper_v3 toolset with the engineering lab, deep memory,
    project graph, security harness and hallucination guard."""
    from jasper_core.engineering_lab import (
        search_arxiv, search_openalex, search_patents, solve_physics_math,
    )
    from jasper_core.deep_memory import rag_search_memory, save_session_episode
    from jasper_core.project_graph import get_project_graph
    from jasper_core.hallucination_guard import check_confidence_entropy
    from jasper_core.red_team import red_team_audit
    from jasper_core.security_harness import run_static_security_audit

    extra_schema = [
        {"type": "function", "function": {"name": "search_arxiv",
         "description": "Search arXiv for scientific papers",
         "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}}},
        {"type": "function", "function": {"name": "search_openalex",
         "description": "Search OpenAlex for academic papers",
         "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}}},
        {"type": "function", "function": {"name": "search_patents",
         "description": "Search Google Patents for prior art",
         "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "max_results": {"type": "integer"}}, "required": ["query"]}}},
        {"type": "function", "function": {"name": "solve_physics_math",
         "description": "Execute exact SymPy/Pint physics & unit math (never guess numbers)",
         "parameters": {"type": "object", "properties": {"python_math_code": {"type": "string"}}, "required": ["python_math_code"]}}},
        {"type": "function", "function": {"name": "rag_search_memory",
         "description": "Search deep ChromaDB memory (lessons, episodes, docs)",
         "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "n_results": {"type": "integer"}}, "required": ["query"]}}},
        {"type": "function", "function": {"name": "save_session_episode",
         "description": "Save a verified session episode to deep memory",
         "parameters": {"type": "object", "properties": {"summary": {"type": "string"}, "outcome": {"type": "string"}}, "required": ["summary"]}}},
        {"type": "function", "function": {"name": "get_project_graph",
         "description": "Inspect the project architecture graph",
         "parameters": {"type": "object", "properties": {"focus_file": {"type": "string"}}}}},
        {"type": "function", "function": {"name": "check_confidence_entropy",
         "description": "Semantic-entropy hallucination guard on a claim/question",
         "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}}},
        {"type": "function", "function": {"name": "red_team_audit",
         "description": "Red-team attack simulation against a target file",
         "parameters": {"type": "object", "properties": {"target_file": {"type": "string"}}, "required": ["target_file"]}}},
        {"type": "function", "function": {"name": "run_static_security_audit",
         "description": "Bandit-style static security audit of a directory",
         "parameters": {"type": "object", "properties": {"target_dir": {"type": "string"}}}}},
    ]
    extra_map = {
        "search_arxiv": search_arxiv,
        "search_openalex": search_openalex,
        "search_patents": search_patents,
        "solve_physics_math": solve_physics_math,
        "rag_search_memory": rag_search_memory,
        "save_session_episode": save_session_episode,
        "get_project_graph": get_project_graph,
        "check_confidence_entropy": lambda question="": check_confidence_entropy(question),
        "red_team_audit": lambda target_file="jasper_core/server.py": red_team_audit(target_file),
        "run_static_security_audit": lambda target_dir=WORKSPACE: run_static_security_audit(target_dir),
    }
    schema = list(jv3.TOOLS_SCHEMA) + extra_schema
    tool_map = dict(jv3.TOOL_MAP)
    tool_map.update(extra_map)
    return schema, tool_map


# ─────────────────────────────────────────────────────────────────────────────
# The seven stages — GENERAL mode
# ─────────────────────────────────────────────────────────────────────────────
GENERAL_STAGES = [
    {
        "key": "research",
        "role": "JASPER-Researcher",
        "prompt": ("Stage 1/7 RESEARCH. Gather prior art with web_search and inspect the repo "
                   "with list_files/read_file. Write a SHORT crisp research brief (max 40 lines) "
                   "into workspace/swarm_stage1_research.md."),
        "task": ("CEO Goal: {goal}\nResearch the problem space, then write the brief into "
                 "workspace/swarm_stage1_research.md and summarize the 3 most important findings."),
        "tools": ["web_search", "list_files", "read_file", "write_file"],
        "steps": 40,
    },
    {
        "key": "architecture",
        "role": "JASPER-Architect",
        "prompt": ("Stage 2/7 ARCHITECTURE. Read workspace/swarm_stage1_research.md and design the "
                   "cleanest solution. Write a SHORT spec (max 50 lines) into workspace/swarm_spec.md "
                   "using write_spec or write_file."),
        "task": ("CEO Goal: {goal}\nRead the research brief, then write the spec into "
                 "workspace/swarm_spec.md (modules, files, data flow, acceptance criteria)."),
        "tools": ["read_file", "read_plan", "write_spec", "write_file", "save_plan"],
        "steps": 40,
    },
    {
        "key": "engineering",
        "role": "JASPER-Engineer",
        "prompt": ("Stage 3/7 ENGINEERING. Read workspace/swarm_spec.md ONCE and build clean modular "
                   "Python + pytest tests inside workspace/. Respect the existing project architecture."),
        "task": ("CEO Goal: {goal}\nImplement the spec in workspace/ with tests. "
                 "Keep it modular and readable."),
        "tools": ["list_files", "read_file", "read_file_lines", "search_in_code",
                  "write_file", "patch_file", "run_shell", "lint_and_test", "get_skill"],
        "steps": 120,
    },
    {
        "key": "simulation",
        "role": "JASPER-Simulator",
        "prompt": ("Stage 4/7 VERIFICATION. Run lint_and_test until everything is green. If a test "
                   "fails: diagnose, patch, re-run. Log the root cause with save_lesson."),
        "task": ("CEO Goal: {goal}\nVerify the build passes lint_and_test (ruff + pytest). "
                 "Fix until green, then report the final test output."),
        "tools": ["run_shell", "lint_and_test", "read_file", "patch_file", "save_lesson"],
        "steps": 80,
    },
    {
        "key": "security",
        "role": "JASPER-Security-Auditor",
        "prompt": ("Stage 5/7 SECURITY. Audit the new code for secrets, injection, path traversal and "
                   "unsafe shell usage (search_in_code + read_file; run_shell with bandit if available). "
                   "Patch critical findings and re-verify with lint_and_test."),
        "task": ("CEO Goal: {goal}\nAudit the workspace/ changes for security issues. "
                 "Patch criticals, re-run lint_and_test, and report the findings."),
        "tools": ["read_file", "search_in_code", "run_shell", "patch_file", "lint_and_test", "save_lesson"],
        "steps": 70,
    },
    {
        "key": "truth_gate",
        "role": "JASPER-Truth-Gate",
        "prompt": ("Stage 6/7 TRUTH GATE. Cross-check every claim made so far against the actual files "
                   "(read_file / search_in_code). Save the verified result with "
                   "save_verified_training_example and save_lesson. Reject anything unverified."),
        "task": ("CEO Goal: {goal}\nVerify the deliverable claims against real files and tests, "
                 "then save the verified training example + lesson."),
        "tools": ["read_file", "read_file_lines", "search_in_code",
                  "save_verified_training_example", "save_lesson", "save_fact"],
        "steps": 50,
    },
    {
        "key": "inventor",
        "role": "JASPER-Inventor",
        "prompt": ("Stage 7/7 INVENTOR + CEO REPORT. Propose 2 breakthrough upgrades grounded in the "
                   "verified work, commit with git_commit_step, and write the final Executive Report "
                   "to CEO Youssef in Egyptian Arabic."),
        "task": ("CEO Goal: {goal}\nReview all stage outputs, propose 2 revolutionary upgrades, "
                 "call git_commit_step, and write the Executive Report addressing 'أستاذ يوسف'."),
        "tools": ["read_file", "save_lesson", "save_verified_training_example", "git_commit_step"],
        "steps": 50,
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# The seven stages — LAB mode (physics + CAD + deep research)
# ─────────────────────────────────────────────────────────────────────────────
LAB_STAGES = [
    {
        "key": "research",
        "role": "JASPER-Researcher",
        "prompt": ("Stage 1/7 RESEARCH. Search arXiv, OpenAlex, Google Patents and ChromaDB memory "
                   "for prior art & breakthroughs. Write a crisp brief (max 40 lines) into "
                   "workspace/lab_research.md."),
        "task": ("Goal: {goal}\nSearch scientific papers, patents, and memory. "
                 "Write the brief into workspace/lab_research.md."),
        "tools": ["search_arxiv", "search_openalex", "search_patents", "web_search",
                  "rag_search_memory", "write_file"],
        "steps": 50,
    },
    {
        "key": "physics",
        "role": "JASPER-Physicist",
        "prompt": ("Stage 2/7 PHYSICS. Verify real physics, forces, energy, heat and unit math using "
                   "solve_physics_math (SymPy/Pint). Never guess numbers. Save calculations to "
                   "workspace/lab_physics.md."),
        "task": ("Goal: {goal}\nRead workspace/lab_research.md, run exact physics calculations with "
                 "solve_physics_math, and write quantitative results to workspace/lab_physics.md."),
        "tools": ["read_file", "solve_physics_math", "rag_search_memory", "write_file"],
        "steps": 50,
    },
    {
        "key": "architecture",
        "role": "JASPER-Architect",
        "prompt": ("Stage 3/7 ARCHITECTURE. Check get_project_graph, then design the solution "
                   "respecting the project architecture. Write a SHORT spec (max 50 lines) into "
                   "workspace/swarm_spec.md."),
        "task": ("Goal: {goal}\nRead workspace/lab_physics.md and the project graph, then write the "
                 "spec into workspace/swarm_spec.md (CAD/code modules, data flow, acceptance criteria)."),
        "tools": ["get_project_graph", "read_file", "write_spec", "write_file", "save_plan"],
        "steps": 40,
    },
    {
        "key": "engineering",
        "role": "JASPER-Engineer",
        "prompt": ("Stage 4/7 ENGINEERING. Build modular CAD/code or custom tools inside workspace/ "
                   "respecting the project architecture. For 3D parts use CadQuery/Blender/Trimesh "
                   "and export high-detail .stl into workspace/."),
        "task": ("Goal: {goal}\nRead workspace/swarm_spec.md and build the code/CAD/tests cleanly in "
                 "workspace/."),
        "tools": ["get_project_graph", "list_files", "read_file", "write_file", "patch_file",
                  "run_shell", "lint_and_test", "get_skill"],
        "steps": 100,
    },
    {
        "key": "simulation",
        "role": "JASPER-Simulator",
        "prompt": ("Stage 5/7 VERIFICATION. Execute the simulations & pytest tests in workspace/. "
                   "If any test fails, diagnose, patch, or record the failure with save_lesson."),
        "task": ("Goal: {goal}\nRun the simulation scripts and lint_and_test until passing. "
                 "If failure happens, log the root cause with save_lesson."),
        "tools": ["run_shell", "lint_and_test", "read_file", "patch_file", "save_lesson"],
        "steps": 90,
    },
    {
        "key": "security_truth",
        "role": "JASPER-Security-Truth-Gate",
        "prompt": ("Stage 6/7 SECURITY + TRUTH. Run red_team_audit and run_static_security_audit on "
                   "the new code, patch criticals, then pass every claim through check_confidence_entropy. "
                   "Save verified training data with save_verified_training_example + save_lesson."),
        "task": ("Goal: {goal}\nAudit the deliverable, patch critical findings, verify every claim "
                 "against the files, and save the verified training example + lesson."),
        "tools": ["red_team_audit", "run_static_security_audit", "check_confidence_entropy",
                  "read_file", "patch_file", "lint_and_test", "save_lesson",
                  "save_verified_training_example"],
        "steps": 80,
    },
    {
        "key": "inventor",
        "role": "JASPER-Inventor",
        "prompt": ("Stage 7/7 INVENTOR + CEO REPORT. Think out-of-the-box for breakthrough improvements, "
                   "save the session episode + verified training data, commit with git_commit_step, "
                   "and report to أستاذ يوسف in Egyptian Arabic."),
        "task": ("Goal: {goal}\nReview test results, suggest 2 revolutionary upgrades based on physics "
                 "& research, call save_session_episode + save_verified_training_example + "
                 "git_commit_step, and write the final report addressing 'أستاذ يوسف'."),
        "tools": ["read_file", "rag_search_memory", "save_lesson", "save_session_episode",
                  "save_verified_training_example", "git_commit_step"],
        "steps": 70,
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# Truth gate: stage artifacts must exist on disk before we trust a stage
# ─────────────────────────────────────────────────────────────────────────────
def verify_stage_artifacts(artifacts: dict) -> dict:
    """Check each expected stage artifact on disk. Returns {stage: {file, exists, bytes}}."""
    result = {}
    for stage, rel in artifacts.items():
        if not rel:
            continue
        path = os.path.join(WORKSPACE, rel)
        exists = os.path.isfile(path)
        result[stage] = {
            "file": path,
            "exists": exists,
            "bytes": os.path.getsize(path) if exists else 0,
        }
    return result


def _save_failure_lesson(stage_key: str, goal: str, error: str) -> None:
    """Best-effort: persist a stage failure to deep memory for the next run."""
    try:
        jv3.save_lesson(
            f"swarm_stage_failed::{stage_key}",
            f"Goal: {goal[:300]}\nError: {error[:800]}",
        )
    except Exception:
        pass  # memory must never crash the pipeline


def _run_pipeline(goal, stages, artifacts, registry=None):
    """Run the 7-stage pipeline with per-stage error isolation + disk truth gate."""
    schema, tool_map = (registry if registry else (None, None))
    started = time.time()
    print(f"\n👔 [JASPER 7-Stage Swarm | CEO: {goal}]\n" + "=" * 65)
    reports = {}
    for i, st in enumerate(stages, 1):
        print(f"\n── STAGE {i}/{len(stages)} · {st['role']} " + "─" * 30)
        entry = {"role": st["role"], "status": "ok", "error": None}
        try:
            entry["summary"] = _run_role(
                st["role"], st["prompt"], st["task"].format(goal=goal),
                st["tools"], max_steps=st["steps"],
                tools_schema=schema, tool_map=tool_map,
            )
        except Exception:
            entry["status"] = "failed"
            entry["error"] = traceback.format_exc(limit=5)
            entry["summary"] = f"Stage failed: {entry['error'].splitlines()[-1]}"
            _save_failure_lesson(st["key"], goal, entry["error"])
            print(f"⚠️ [stage {st['key']} failed — logged to memory, pipeline continues]")
        reports[st["key"]] = entry

    artifact_check = verify_stage_artifacts(artifacts)
    final = reports.get(stages[-1]["key"], {}).get("summary", "")
    report = {
        "goal": goal,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "duration_seconds": round(time.time() - started, 1),
        "stages": reports,
        "artifacts": artifact_check,
        "final_report": final,
    }
    try:
        os.makedirs(WORKSPACE, exist_ok=True)
        with open(REPORT_FILE, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"⚠️ [swarm] could not write report: {e}")

    print("\n" + "=" * 65)
    print("👔 [التقرير التنفيذي المعتمد لـ CEO يوسف]:\n")
    print(final)
    return report


def run_swarm(ceo_goal: str) -> dict:
    """The complete 7-stage autonomous swarm (general mode)."""
    return _run_pipeline(ceo_goal, GENERAL_STAGES, GENERAL_ARTIFACTS)


def run_lab_swarm(ceo_goal: str) -> dict:
    """The complete 7-stage autonomous swarm (engineering lab mode)."""
    return _run_pipeline(ceo_goal, LAB_STAGES, LAB_ARTIFACTS, registry=_lab_registry())


def swarm_status() -> str:
    """Quick human-readable status of the latest swarm run + artifacts."""
    if not os.path.isfile(REPORT_FILE):
        return "No swarm run yet (workspace/swarm_report.json missing)."
    with open(REPORT_FILE, "r", encoding="utf-8") as f:
        rep = json.load(f)
    lines = [f"Goal: {rep.get('goal', '?')}", f"Duration: {rep.get('duration_seconds', '?')}s"]
    for key, st in rep.get("stages", {}).items():
        lines.append(f"  [{st.get('status', '?'):6s}] {key}")
    for key, art in rep.get("artifacts", {}).items():
        lines.append(f"  artifact {key}: {'OK' if art['exists'] else 'MISSING'} ({art['bytes']} B)")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys

    args = [a for a in sys.argv[1:] if a != "--lab"]
    lab = "--lab" in sys.argv[1:]
    goal = " ".join(args).strip() or "Improve JASPER's 7-stage swarm reliability."
    (run_lab_swarm if lab else run_swarm)(goal)
