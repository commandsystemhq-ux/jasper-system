"""Pytest gate for Section 17 — Synthetic Humanity Lab.

Validates:
  * 17.1 GenerativeAgent memory / reflection / plan / mood / goal contract
  * 17.2 persona library: 8 distinct personas, unique goals & edge behaviours
  * 17.3 Mesa collective model steps every agent; SimPy bottleneck sim runs
  * 17.4 StagingHarness boots an isolated server on a free port & serves 200
  * 17.5 ChaosRunner executes persona journeys & diagnoses findings
  * 17.6 Gate 17 report metrics + logs/humanity_lab_report.json persistence
  * wiring: run_humanity_lab exposed in agent_tools TOOLS + exec_tool,
    and server.py exposes POST /api/humanity-lab/run + GET .../report
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path("/home/ubuntu/jasper").resolve()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from jasper_core.humanity_lab import (  # noqa: E402
    PERSONAS, GenerativeAgent, HumanityModel, TrafficBottleneckSim,
    StagingHarness, ChaosRunner, VIEWPORT_MATRIX, free_port,
    run_humanity_lab, latest_report, REPORT_PATH, compute_metrics,
)


# ── 17.2 persona library ─────────────────────────────────────────────────
def test_persona_library_has_eight_distinct_personas():
    expected = {"impatient_tapper", "senior_zoomer", "playful_kid",
                "adversarial_injector", "crawler_bot", "screen_reader_user",
                "slow_network_user", "legacy_mobile_user"}
    assert set(PERSONAS) == expected
    goals = [PERSONAS[p]["goal"] for p in PERSONAS]
    assert len(set(goals)) == len(goals), "goals must be distinct"
    for p, cfg in PERSONAS.items():
        assert cfg["edge_behaviors"], f"{p} has no edge behaviours"
        assert cfg["patience"] > 0


# ── 17.1 generative agent contract ───────────────────────────────────────
def test_generative_agent_state_contract():
    a = GenerativeAgent("impatient_tapper", seed=1)
    assert a.goal == PERSONAS["impatient_tapper"]["goal"]
    assert a.mood == "neutral"
    assert a.memory == [] and a.reflection == "" and a.plan == []
    for i in range(6):
        a.observe(f"event {i}")
    assert len(a.memory) >= 6
    assert a.reflection != "", "reflection must be distilled every 5 events"
    plan = a.make_plan()
    assert plan and plan[-1] == "record_outcome"
    assert isinstance(a.next_action(), str)
    score = a.comprehension_probe()
    assert 0 <= score <= 100


def test_generative_agent_rejects_unknown_persona():
    with pytest.raises(KeyError):
        GenerativeAgent("not_a_persona")


def test_generative_agent_mood_tracks_errors_and_success():
    a = GenerativeAgent("senior_zoomer", seed=2)
    a.observe("error timeout failed")
    assert a.mood == "frustrated"
    a.observe("task completed successfully")
    assert a.mood == "delighted"


# ── 17.3 collective + traffic ────────────────────────────────────────────
def test_mesa_collective_model_steps_all_agents():
    m = HumanityModel(sorted(PERSONAS), seed=17)
    for _ in range(5):
        m.step()
    assert m.tick_count == 5
    assert sum(m.collective_mood.values()) == 5 * len(PERSONAS)
    assert m.collective_errors + m.collective_successes >= 0


def test_simpy_bottleneck_sim_produces_metrics():
    sim = TrafficBottleneckSim(capacity=4, seed=17)
    out = sim.run(requests_per_persona=5)
    assert out["requests"] > 0
    assert out["completed"] > 0
    assert 0.0 <= out["timeout_rate"] <= 1.0
    assert out["bottleneck"] in ("server_capacity", "service_latency")
    assert out["p95_queue_wait_s"] >= 0


# ── 17.4 staging harness ─────────────────────────────────────────────────
def test_staging_harness_serves_on_free_port():
    import requests
    h = StagingHarness(use_vite=False)  # static fallback = fast & deterministic
    try:
        url = h.start()
        assert url.startswith("http://127.0.0.1:")
        r = requests.get(url, timeout=10)
        assert r.status_code == 200
        assert len(r.text) > 50
    finally:
        h.stop()


def test_free_port_returns_usable_port():
    p = free_port()
    assert 1024 < p < 65535


def test_viewport_matrix_complete():
    assert set(VIEWPORT_MATRIX) == {"desktop", "laptop", "tablet",
                                     "mobile", "legacy_mobile"}
    for vp in VIEWPORT_MATRIX.values():
        assert vp["width"] > 0 and vp["height"] > 0


# ── 17.5 chaos runner (one persona, one round) ──────────────────────────
def test_chaos_runner_runs_persona_journey():
    h = StagingHarness(use_vite=False)
    try:
        url = h.start()
        runner = ChaosRunner(url, seed=17)
        res = runner.run_persona("adversarial_injector", viewport="mobile")
        assert res["persona"] == "adversarial_injector"
        assert res["time_on_task_s"] > 0
        assert isinstance(res["console_errors"], int)
        assert res["plan"]
        findings = runner.diagnose()
        assert isinstance(findings, list)
    finally:
        h.stop()


# ── 17.6 metrics + report persistence ───────────────────────────────────
def test_compute_metrics_shape():
    h = StagingHarness(use_vite=False)
    try:
        url = h.start()
        runner = ChaosRunner(url, seed=5)
        for p in ("impatient_tapper", "crawler_bot"):
            runner.run_persona(p, viewport="desktop")
    finally:
        h.stop()
    metrics = compute_metrics(runner, {"ticks": 3}, {"bottleneck": "x"})
    for key in ("task_success_rate", "rage_clicks", "error_rate",
                "funnel_dropoff", "comprehension_score"):
        assert key in metrics
    assert 0.0 <= metrics["task_success_rate"] <= 1.0


def test_full_lab_writes_gate17_report(tmp_path):
    # browser=False keeps this test fast & deterministic in CI
    rep = run_humanity_lab(personas=["impatient_tapper", "senior_zoomer"],
                            run_browser=False, seed=17)
    assert rep["title"] == "What Broke the Synthetic Humans"
    assert rep["section"] == 17
    assert REPORT_PATH.exists()
    on_disk = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    assert on_disk["gate17"]["collective"]["agents"] == 2
    assert latest_report() is not None


# ── wiring: agent_tools + server ─────────────────────────────────────────
def test_run_humanity_lab_exposed_in_agent_tools():
    from jasper_core import agent_tools
    names = [t["function"]["name"] for t in agent_tools.TOOLS]
    assert "run_humanity_lab" in names
    # exec_tool dispatch exists (fast path: browser disabled)
    out = agent_tools.exec_tool("run_humanity_lab",
                                 {"personas": ["crawler_bot"],
                                  "run_browser": False})
    assert isinstance(out, str)
    assert "HUMANITY LAB GATE 17" in out


def test_server_endpoints_registered():
    src = (ROOT / "jasper_core" / "server.py").read_text(encoding="utf-8")
    assert '@app.post("/api/humanity-lab/run")' in src
    assert '@app.get("/api/humanity-lab/report")' in src
    assert "class HumanityLabReq(BaseModel)" in src


def test_compact_msgs_measures_full_serialized_size():
    src = (ROOT / "jasper_core" / "agent_tools.py").read_text(encoding="utf-8")
    assert "len(json.dumps(x, ensure_ascii=False))" in src
    assert "max_chars=85000" in src
    assert "max_chars=50000" in src