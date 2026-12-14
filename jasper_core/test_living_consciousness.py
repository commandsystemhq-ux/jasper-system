"""Real end-to-end test of the Living Consciousness + true multi-tasking stack.

- In-process: agent_tools job tools (list/inspect/cancel) + cancel_event in run_agent_chat
- Throwaway server on :8123 (NEVER touches the live jasper-api service):
  /api/react (improvised, non-canned), job metadata, /api/jobs, cancel endpoint,
  and a second message answered fluently while the first job is still running.
"""
import json, sys, subprocess, threading, time
import requests

ROOT = "/home/ubuntu/jasper"
PORT = 8123
BASE = f"http://127.0.0.1:{PORT}"
KEY = "3736433d44dcdcee19161adc"
H = {"x-jasper-key": KEY, "Content-Type": "application/json"}

results = []
def check(name, cond, extra=""):
    results.append((name, bool(cond)))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}  {str(extra)[:220]}")

def main():
    sys.path.insert(0, ROOT)
    from jasper_core import server as srv
    from jasper_core import agent_tools as at

    # ── 0. In-process: job tools + cancel_event ──────────────────────────────
    jid = "testjob1"
    srv.JOBS[jid] = {"done": False, "steps": [{"tool": "run_shell", "args": {"cmd": "sleep 30"}}],
                     "reply": "", "started_at": time.time() - 12, "step_count": 1,
                     "last_tool": "run_shell", "summary": "run_shell: sleep 30",
                     "cancel_event": threading.Event()}
    r = at.exec_tool("list_active_jobs", {})
    check("list_active_jobs sees the job", jid in r, r[:150])
    r = at.exec_tool("inspect_job", {"job_id": jid})
    check("inspect_job returns details", "run_shell" in r and "elapsed_s" in r, r[:150])
    r = at.exec_tool("cancel_job", {"job_id": jid})
    check("cancel_job sets cancel_event", srv.JOBS[jid]["cancel_event"].is_set(), r[:150])
    del srv.JOBS[jid]

    # cancel_event must stop a real agent run (long sleep) cleanly & fast
    ev = threading.Event()
    threading.Timer(6, ev.set).start()
    t0 = time.time()
    reply, steps = at.run_agent_chat("jasper-brain", "",
        "استخدم أداة run_shell وشغل الأمر: sleep 25 — وبعدين قولي خلص", cancel_event=ev)
    dt = time.time() - t0
    check("run_agent_chat honors cancel_event (clean stop < 20s)",
          dt < 20 and ("إيقاف" in reply or "أمان" in reply), f"dt={dt:.1f}s reply={reply[:120]}")

    # ── 1. Throwaway server on :8123 ─────────────────────────────────────────
    logf = open("/tmp/jasper_test_server.log", "w")
    proc = subprocess.Popen(
        [f"{ROOT}/.venv/bin/python", "-m", "uvicorn", "jasper_core.server:app",
         "--port", str(PORT), "--log-level", "warning"],
        cwd=ROOT, stdout=logf, stderr=subprocess.STDOUT)
    up = False
    for _ in range(60):
        time.sleep(1)
        try:
            if requests.get(BASE + "/api/status", headers=H, timeout=2).ok:
                up = True; break
        except Exception:
            pass
    check("test server up on :8123", up)
    if not up:
        proc.terminate()
        print(open("/tmp/jasper_test_server.log").read()[-2000:])
        return

    try:
        # Warm up Ollama (first call after idle can be a cold start)
        try:
            requests.post("http://127.0.0.1:11434/api/chat", json={
                "model": "jasper-brain", "stream": False, "think": False,
                "options": {"num_ctx": 512, "num_predict": 8},
                "messages": [{"role": "user", "content": "قولي اه"}],
            }, timeout=60)
        except Exception:
            pass
        # ── 2. /api/react: improvised, non-canned, fast ──────────────────────
        t0 = time.time()
        r = requests.post(BASE + "/api/react", headers=H,
                          json={"event": "wake", "context": "يوسف فتح النظام الصبح", "mood": "friend", "lang": "ar"}, timeout=15)
        d = r.json()
        check("/api/react 200 + improvised text", r.status_code == 200 and d.get("text"),
              f"dt={time.time()-t0:.2f}s text={d.get('text')}")
        t0 = time.time()
        r2 = requests.post(BASE + "/api/react", headers=H,
                           json={"event": "job_done", "context": "خلصت مهمة بناء الواجهة", "mood": "serious", "lang": "ar"}, timeout=15)
        d2 = r2.json()
        check("/api/react second call differs (NOT canned)",
              bool(d2.get("text")) and d2["text"] != d.get("text"),
              f"dt={time.time()-t0:.2f}s text={d2.get('text')}")

        # ── 3. Multi-tasking: long job + second message while it runs ────────
        r = requests.post(BASE + "/api/chat", headers=H,
                          json={"message": "استخدم أداة run_shell وشغل الأمر: sleep 40 — وبعدين قولي خلص", "web_search": False}, timeout=15)
        jid = r.json()["job_id"]
        check("chat returns job_id", bool(jid), jid)
        time.sleep(5)
        jd = requests.get(BASE + f"/api/chat/job/{jid}", headers=H, timeout=5).json()
        check("job has started_at/step_count/last_tool/summary",
              all(k in jd for k in ("started_at", "step_count", "last_tool", "summary")),
              json.dumps({k: jd.get(k) for k in ("started_at", "step_count", "last_tool", "summary")})[:220])
        check("cancel_event NOT leaked in public payload", "cancel_event" not in jd)

        d = requests.get(BASE + "/api/jobs", headers=H, timeout=5).json()
        check("/api/jobs lists the running job", any(j["job_id"] == jid for j in d.get("active", [])), json.dumps(d)[:220])

        # second message while the first is still running → brain gets background context
        r = requests.post(BASE + "/api/chat", headers=H,
                          json={"message": "قولي بس بسرعة: إيه اللي شغال دلوقتي في الخلفية؟", "web_search": False}, timeout=15)
        jid2 = r.json()["job_id"]
        reply2 = ""
        for _ in range(90):
            time.sleep(2)
            jd2 = requests.get(BASE + f"/api/chat/job/{jid2}", headers=H, timeout=5).json()
            if jd2.get("done"):
                reply2 = jd2.get("reply", ""); break
        check("second message answered while job1 still running", bool(reply2), reply2[:220])

        # ── 4. Cancel the long job via endpoint → clean finish ───────────────
        r = requests.post(BASE + f"/api/jobs/{jid}/cancel", headers=H, timeout=5)
        check("cancel endpoint ok", r.json().get("ok"), r.text[:120])
        done, reply1 = False, ""
        for _ in range(30):
            time.sleep(2)
            jd = requests.get(BASE + f"/api/chat/job/{jid}", headers=H, timeout=5).json()
            if jd.get("done"):
                done = True; reply1 = jd.get("reply", ""); break
        check("cancelled job finishes cleanly", done, reply1[:220])
    finally:
        proc.terminate()
        try: proc.wait(timeout=10)
        except Exception: proc.kill()
        logf.close()

    fails = [n for n, ok in results if not ok]
    print("\n" + "=" * 62)
    print(f"TOTAL: {len(results)}   PASS: {len(results) - len(fails)}   FAIL: {len(fails)}")
    if fails:
        print("FAILED:", fails)
    sys.exit(1 if fails else 0)

if __name__ == "__main__":
    main()
