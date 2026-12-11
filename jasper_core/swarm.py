import json, time, requests
import jasper_core.jasper_v3 as jv3

def _chat_stream(payload):
    r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, stream=True, timeout=(15, 120))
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

def _run_role(role_name: str, role_prompt: str, task: str, allowed_tools: list, max_steps: int = 15) -> str:
    tools = [t for t in jv3.TOOLS_SCHEMA if t["function"]["name"] in allowed_tools]
    messages = [
        {"role": "system", "content": f"You are {role_name}, part of Youssef's JASPER Swarm.\n{role_prompt}\nKeep files clean, concise, and modular."},
        {"role": "user", "content": task}
    ]
    for step in range(max_steps):
        print(f"🏢 [{role_name} | خطوة {step+1}] ", end="", flush=True)
        t0 = time.time()
        content, tool_calls = _chat_stream({
            "model": "jasper-brain", "messages": messages, "tools": tools,
            "think": False, "stream": True, "options": {"num_ctx": 16384, "num_predict": 4096}
        })
        print(f" ({time.time()-t0:.1f}s)")
        assistant_msg = {"role": "assistant", "content": content}
        if tool_calls:
            assistant_msg["tool_calls"] = tool_calls
        messages.append(assistant_msg)

        if not tool_calls:
            if not content:
                messages.append({"role": "user", "content": "اكتب ملخص شغلك في المهمة دي دلوقتي."})
                content, _ = _chat_stream({"model": "jasper-brain", "messages": messages, "think": False, "stream": True})
            return content or "Done."

        for call in tool_calls:
            fn_name = call["function"]["name"]
            raw_args = call["function"].get("arguments", {})
            fn = jv3.TOOL_MAP.get(fn_name)
            try:
                args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                result = fn(**args) if fn else f"Unknown tool: {fn_name}"
            except Exception as e:
                result = f"TOOL ERROR: {e}"
            messages.append({"role": "tool", "name": fn_name, "content": str(result)[:5000]})
    return "Reached step limit."

def run_swarm(ceo_goal: str):
    print(f"\n👔 [CEO يوسف طلب من الشركة]: {ceo_goal}\n" + "="*60)

    research_report = _run_role(
        "JASPER-Research",
        "Write a SHORT, crisp technical spec (max 50 lines) into swarm_spec.md.",
        f"CEO Goal: {ceo_goal}\nWrite a concise spec into swarm_spec.md (max 50 lines) and summarize.",
        ["list_files", "read_file", "write_file"],
        max_steps=5
    )

    eng_report = _run_role(
        "JASPER-Engineer",
        "Build clean modular Python code + pytest tests inside workspace/ based on swarm_spec.md.",
        f"Read swarm_spec.md once and build the solution + pytest tests for: {ceo_goal}\nRun lint_and_test until all tests pass and ruff is clean.",
        ["list_files", "read_file", "read_file_lines", "write_file", "patch_file", "run_shell", "lint_and_test", "get_skill"],
        max_steps=18
    )

    ops_report = _run_role(
        "JASPER-Ops-Critic",
        "Strict QA: verify lint_and_test passes, save verified training example, git_commit_step, and write the final CEO Executive Report in Egyptian Arabic.",
        f"Verify the code built for '{ceo_goal}' passes lint_and_test, save_verified_training_example, git_commit_step, and write the Executive Report to CEO Youssef in Egyptian Arabic.",
        ["list_files", "read_file", "patch_file", "run_shell", "lint_and_test", "save_lesson", "save_verified_training_example", "git_commit_step"],
        max_steps=12
    )

    print("\n" + "="*60)
    print("👔 [التقرير التنفيذي المعتمد لـ CEO يوسف]:\n")
    print(ops_report)
    return {"research": research_report, "engineering": eng_report, "ops": ops_report}


def run_lab_swarm(ceo_goal: str):
    """مختبر الـ 5 وكلاء الكامل: الباحث -> الفيزيائي -> المهندس -> المحاكي -> المخترع المدقق"""
    print(f"\n🚀 [مختبر الـ 5 وكلاء لـ أستاذ يوسف]: {ceo_goal}\n" + "="*65)

    research_out = _run_role(
        "JASPER-Researcher",
        "Search arXiv, OpenAlex, Google Patents, and ChromaDB memory for prior art & breakthroughs. Write findings to lab_research.md.",
        f"Goal: {ceo_goal}\nSearch scientific papers, patents, and memory. Write a crisp brief into lab_research.md.",
        ["search_arxiv", "search_openalex", "search_patents", "web_search", "rag_search_memory", "write_file"],
        max_steps=8
    )

    physicist_out = _run_role(
        "JASPER-Physicist",
        "Verify real physics, forces, energy, heat, and unit math using SymPy/Pint (solve_physics_math). Never guess numbers. Save calculations to lab_physics.md.",
        f"Goal: {ceo_goal}\nRead lab_research.md, run exact physics calculations with solve_physics_math, and write quantitative results to lab_physics.md.",
        ["read_file", "solve_physics_math", "rag_search_memory", "write_file"],
        max_steps=8
    )

    eng_out = _run_role(
        "JASPER-Engineer",
        "Build modular CAD/code or custom tools (create_and_register_tool) respecting project architecture (get_project_graph).",
        f"Goal: {ceo_goal}\nRead lab_physics.md and check get_project_graph. Build the code/CAD/tests cleanly in workspace/.",
        ["get_project_graph", "read_file", "write_file", "patch_file", "create_and_register_tool", "run_shell", "get_skill"],
        max_steps=16
    )

    sim_out = _run_role(
        "JASPER-Simulator",
        "Execute the simulations & pytest tests in workspace/. If any test fails, diagnose, patch, or record failure lessons in save_lesson.",
        f"Goal: {ceo_goal}\nRun the simulation scripts and lint_and_test until passing. If failure happens, log root cause with save_lesson.",
        ["run_shell", "lint_and_test", "read_file", "patch_file", "save_lesson"],
        max_steps=14
    )

    inventor_out = _run_role(
        "JASPER-Inventor-Critic",
        "Think out-of-the-box for breakthrough improvements, save verified training data + episode memory, commit to git, and report to أستاذ يوسف in Egyptian Arabic.",
        f"Goal: {ceo_goal}\nReview test results, suggest 2 revolutionary upgrades based on physics & research, call save_session_episode + save_verified_training_example + git_commit_step, and write final report addressing 'أستاذ يوسف'.",
        ["read_file", "rag_search_memory", "save_lesson", "save_session_episode", "save_verified_training_example", "git_commit_step"],
        max_steps=10
    )

    print("\n" + "="*65)
    print("👔 [التقرير العلمي والهندسي المعتمد لـ أستاذ يوسف]:\n")
    print(inventor_out)
    return {
        "research": research_out, "physics": physicist_out,
        "engineering": eng_out, "simulation": sim_out, "inventor": inventor_out
    }
