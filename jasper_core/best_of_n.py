import os, re, json, shutil, tempfile, subprocess
import jasper_core.jasper_v3 as jv3

def _extract_code(text: str) -> str:
    m = re.search(r"```(?:python)?\s*(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip()

def best_of_n_solve(task: str, test_code: str = "", output_file: str = "", n: int = 3) -> str:
    """يولّد N حلول مختلفة، يختبرهم كلهم بالـ Pytest و Ruff، ويختار الفائز بالأرقام"""
    print(f"🏆 [Best-of-{n}] جاري توليد وتحكيم {n} حلول مختلفة...")
    temps = [0.2, 0.5, 0.8][:n]
    results = []

    for idx, temp in enumerate(temps, 1):
        print(f"   ⚡ مرشح #{idx} (temp={temp})...", end=" ", flush=True)
        prompt = (
            f"Write ONLY clean, production-grade Python code inside a single ```python``` block for:\n{task}\n"
            "No explanations outside the code block. Keep every line <= 88 chars (PEP8/Ruff clean) and match exact requested key names."
        )
        m = jv3._ollama_stream_post({
            "model": "jasper-brain",
            "messages": [{"role": "user", "content": prompt}],
            "think": False,
            "options": {"temperature": temp, "num_ctx": 8192, "num_predict": 2048}
        })
        code = _extract_code(m.get("content", ""))

        # تحكيم مستقل في مجلد مؤقت معزول
        tmp_dir = tempfile.mkdtemp(prefix=f"jas_bon_{idx}_")
        score, passed_tests, ruff_ok, syntax_ok = 0, False, False, False
        err_msg = ""
        try:
            sol_path = os.path.join(tmp_dir, "solution.py")
            open(sol_path, "w", encoding="utf-8").write(code)

            if subprocess.run(["python3", "-m", "py_compile", sol_path], capture_output=True).returncode == 0:
                syntax_ok = True
                score += 30

            if subprocess.run(["ruff", "check", sol_path], capture_output=True).returncode == 0:
                ruff_ok = True
                score += 25

            if not any(bad in code for bad in ["eval(", "exec(", "shell=True"]):
                score += 10

            if test_code.strip():
                test_path = os.path.join(tmp_dir, "test_solution.py")
                open(test_path, "w", encoding="utf-8").write("from solution import *\n" + test_code)
                pt = subprocess.run(["python3", "-m", "pytest", test_path, "-q"], capture_output=True, text=True, timeout=20)
                if pt.returncode == 0:
                    passed_tests = True
                    score += 35
                else:
                    err_msg = (pt.stdout + pt.stderr)[-300:]
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

        print(f"Score={score}/100 (syntax={syntax_ok}, ruff={ruff_ok}, tests={passed_tests})")
        results.append({"id": idx, "temp": temp, "score": score, "syntax": syntax_ok, "ruff": ruff_ok, "tests": passed_tests, "code": code, "err": err_msg})

    winner = max(results, key=lambda x: x["score"])
    if output_file and winner["syntax"]:
        jv3.write_file(output_file, winner["code"])

    summary = {
        "winner_id": winner["id"],
        "winner_score": winner["score"],
        "saved_to": output_file or "not saved",
        "candidates": [{k: v for k, v in r.items() if k != "code"} for r in results],
        "winning_code_preview": winner["code"][:1500]
    }
    return json.dumps(summary, ensure_ascii=False, indent=2)
