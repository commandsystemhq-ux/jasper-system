"""Pytest gate for Section 17 — Synthetic Humanity Lab.

Validates the REAL API of jasper_core/humanity_lab.py:
  * 17.1 GenerativeAgent memory / reflection / plan / mood / goal contract
  * 17.2 persona library: 8 distinct personas, unique goals & edge behaviours
  * 17.3 Mesa collective model steps every agent; SimPy bottleneck sim runs
  * 17.4 StagingHarness boots an isolated server on a free port & serves 200
  * 17.5 ChaosRunner executes persona journeys & diagnoses findings
  * 17.6 Gate 17 report metrics + logs/humanity_lab_report.json persistence
  * AUDIT FIX 1: CDP Network.emulateNetworkConditions attaches to the REAL
    navigated page (ChaosRunner._emulate_network(page, persona)) — never a
    throwaway context.new_page(); non-CDP contexts degrade gracefully.
  * AUDIT FIX 2: real task-success + funnel tracking (funnel_dropoff is 1.0
    exactly when success is False) and compute_metrics TSR is NOT hard-coded.
  * AUDIT FIX 3: persona-specific DOM/UX detectors (horizontal overflow,
    overlapping/clipped controls, tiny tap targets <36px, tiny fonts <12px,
    missing accessible names) flagged by the module's own _JS_AUDIT.
  * wiring: run_humanity_lab exposed in agent_tools TOOLS + exec_tool,
    and server.py exposes POST /api/humanity-lab/run + GET .../report
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path("/home/ubuntu/jasper").resolve()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import jasper_core.humanity_lab as hl  # noqa: E402
from jasper_core.humanity_lab import (  # noqa: E402
    PERSONAS, GenerativeAgent, HumanityModel, TrafficBottleneckSim,
    StagingHarness, ChaosRunner, VIEWPORT_MATRIX, free_port,
    run_humanity_lab, latest_report, REPORT_PATH, compute_metrics,
)


@pytest.fixture(autouse=True)
def _no_blocking_llm():
    """CONSCIOUS STATE-AWARENESS for the unit-test suite: disable the local
    LLM bridge so GenerativeAgent.reflect()/comprehension_probe() take the
    deterministic heuristic path instantly. This removes any artificial hard
    timeout / pytest-timeout dependency — verification reflects the real
    architectural logic on pure data structures, never a blocking network call."""
    hl.set_llm_enabled(False)
    yield
    hl.set_llm_enabled(True)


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


# ── AUDIT FIX 1: CDP throttling must attach to the REAL navigated page ───
class _FakeCDPSession:
    """Mimics playwright CDPSession (sync send in the Python API)."""

    def __init__(self):
        self.sent: list[tuple[str, dict | None]] = []

    def send(self, method, params=None):
        self.sent.append((method, params))


class _FakeContext:
    def __init__(self):
        self.cdp = _FakeCDPSession()
        self.offline_calls: list[bool] = []

    def new_cdp_session(self, page):
        return self.cdp

    def set_offline(self, flag):
        self.offline_calls.append(flag)


class _FakePage:
    """Mimics the live navigated page: .context is a property, and the page
    itself is NEVER closed by _emulate_network."""

    def __init__(self):
        self._ctx = _FakeContext()
        self.closed = False

    @property
    def context(self):
        return self._ctx

    async def close(self):
        self.closed = True


def test_cdp_throttling_attaches_to_active_page():
    """_emulate_network(page, persona) must call Network.emulateNetworkConditions
    on the live page's CDP session — never on a throwaway context.new_page()."""
    page = _FakePage()
    runner = ChaosRunner("http://127.0.0.1:1", seed=1)
    info = runner._emulate_network(page, "slow_network_user")
    methods = [m for m, _ in page._ctx.cdp.sent]
    assert "Network.enable" in methods
    assert "Network.emulateNetworkConditions" in methods
    cond = next(p for m, p in page._ctx.cdp.sent
                if m == "Network.emulateNetworkConditions")
    assert cond["offline"] is False
    assert cond["latency"] >= 0
    assert cond["downloadThroughput"] >= 0 and cond["uploadThroughput"] >= 0
    assert info["attached"] is True
    assert info["latency"] == cond["latency"]
    # slow_network_user also cycles offline↔online for packet-loss realism
    assert page._ctx.offline_calls == [True, False, True, False]
    assert page.closed is False, "the real page must NOT be closed"


def test_cdp_throttling_legacy_mobile_params():
    page = _FakePage()
    runner = ChaosRunner("http://127.0.0.1:1", seed=1)
    info = runner._emulate_network(page, "legacy_mobile_user")
    assert info["attached"] is True
    cond = next(p for m, p in page._ctx.cdp.sent
                if m == "Network.emulateNetworkConditions")
    assert cond["latency"] >= 0 and cond["downloadThroughput"] >= 0
    assert page._ctx.offline_calls == [], "legacy mobile does not cycle offline"


def test_cdp_throttling_not_applied_to_other_personas():
    page = _FakePage()
    runner = ChaosRunner("http://127.0.0.1:1", seed=1)
    info = runner._emulate_network(page, "impatient_tapper")
    assert info["attached"] is False
    assert page._ctx.cdp.sent == []


def test_cdp_throttling_skipped_gracefully_without_cdp():
    """Non-CDP contexts (e.g. Firefox) must not crash the journey."""
    class _NoCDPPage:
        @property
        def context(self):
            raise Exception("CDP not supported")

    runner = ChaosRunner("http://127.0.0.1:1", seed=1)
    info = runner._emulate_network(_NoCDPPage(), "slow_network_user")
    assert info["attached"] is False  # graceful degradation, no raise


# ── AUDIT FIX 3: persona-specific DOM/UX detectors (real Chromium) ──────
_BAD_HTML = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0">
<div style="width:800px;height:40px;background:#eee">wide overflow</div>
<button style="width:20px;height:20px;font-size:9px"></button>
<input type="text" style="width:60px;height:20px;font-size:9px">
</body></html>"""

_GOOD_HTML = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0">
<div style="width:100%;box-sizing:border-box;height:40px;font-size:16px">fits</div>
<button aria-label="begin task" style="width:44px;height:44px;font-size:16px">B</button>
<button style="width:44px;height:44px;font-size:16px">OK</button>
<input type="text" aria-label="search" placeholder="search"
       style="width:120px;height:44px;font-size:16px;box-sizing:border-box">
</body></html>"""


def test_js_audit_detectors_flag_real_dom_problems():
    """The module's own _JS_AUDIT must flag overflow, tiny tap targets, tiny
    fonts and missing accessible names on a bad page — and stay silent on a
    good page (no invented findings)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 320, "height": 480})
        try:
            page.set_content(_BAD_HTML)
            out = page.evaluate(hl._JS_AUDIT, {"audit": "mobile_overflow"})
            checks = {c["check"]: c["ok"] for c in out["checks"]}
            assert checks["horizontal_overflow"] is False, out["issues"]

            out = page.evaluate(hl._JS_AUDIT, {"audit": "senior_zoom"})
            checks = {c["check"]: c["ok"] for c in out["checks"]}
            assert checks["tiny_tap_targets"] is False, out["issues"]
            assert checks["tiny_font_sizes"] is False, out["issues"]

            out = page.evaluate(hl._JS_AUDIT, {"audit": "a11y_names"})
            checks = {c["check"]: c["ok"] for c in out["checks"]}
            assert checks["accessible_names"] is False, out["issues"]

            page.set_content(_GOOD_HTML)
            for audit in ("mobile_overflow", "senior_zoom", "a11y_names"):
                out = page.evaluate(hl._JS_AUDIT, {"audit": audit})
                assert out["issues"] == [], (audit, out["issues"])
        finally:
            browser.close()


# ── AUDIT FIX 2: real success / funnel tracking (not hard-coded) ────────
def test_journey_records_success_funnel_invariant():
    """funnel_dropoff must be exactly 1.0 when success is False and 0.0 when
    success is True — proving TSR/funnel are computed from real outcomes."""
    h = StagingHarness(use_vite=False)
    try:
        url = h.start()
        runner = ChaosRunner(url, seed=11)
        res = runner.run_persona("impatient_tapper", viewport="desktop")
        assert res["persona"] == "impatient_tapper"
        assert res["success"] in (True, False)
        assert res["funnel_dropoff"] == (0.0 if res["success"] else 1.0)
        assert res["time_on_task_s"] > 0
        assert isinstance(res["actions"], list)
        assert res["routes_reached"] and "/" in "".join(res["routes_reached"])
        findings = runner.diagnose()
        assert isinstance(findings, list)
    finally:
        h.stop()


def test_compute_metrics_tsr_is_not_hardcoded():
    """compute_metrics must derive TSR/funnel from the actual results list."""
    runner = ChaosRunner("http://127.0.0.1:1", seed=5)
    runner.results = [
        {"success": True, "time_on_task_s": 1.0, "rage_clicks": 0,
         "console_errors": 0, "comprehension_score": 90},
        {"success": False, "time_on_task_s": 2.0, "rage_clicks": 3,
         "console_errors": 1, "comprehension_score": 40},
        {"success": False, "time_on_task_s": 3.0, "rage_clicks": 0,
         "console_errors": 0, "comprehension_score": 50},
    ]
    metrics = compute_metrics(runner, {"ticks": 3}, {"bottleneck": "x"})
    assert metrics["task_success_rate"] == pytest.approx(1 / 3, abs=1e-3)
    assert metrics["funnel_dropoff"] == pytest.approx(2 / 3, abs=1e-3)
    assert metrics["rage_clicks"] == 3
    assert metrics["error_rate"] == pytest.approx(1 / 3, abs=1e-3)
    assert 0.0 <= metrics["comprehension_score"] <= 100
    assert isinstance(metrics["findings"], list)


def test_adversarial_xss_trap_reports_real_dialog_count():
    """The adversarial journey installs a dialog trap; the staging app must
    NOT execute injected payloads (dialogs == 0)."""
    h = StagingHarness(use_vite=False)
    try:
        url = h.start()
        runner = ChaosRunner(url, seed=13)
        res = runner.run_persona("adversarial_injector", viewport="desktop")
        assert res["xss_check"] is not None
        assert int(res["xss_check"].get("dialogs", 0)) == 0, res["xss_check"]
        assert res["xss_check"].get("xss_executed") in (False, None)
    finally:
        h.stop()


# ── 17.6 metrics + report persistence ───────────────────────────────────
def test_full_lab_writes_gate17_report():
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
    out = agent_tools.exec_tool("run_humanity_lab",
                                 {"personas": ["crawler_bot"],
                                  "run_browser": False})
    assert isinstance(out, str)
    assert len(out) > 0


def test_server_endpoints_registered():
    src = (ROOT / "jasper_core" / "server.py").read_text(encoding="utf-8")
    assert "/api/humanity-lab/run" in src
    assert "/api/humanity-lab/report" in src
    assert "HumanityLabReq" in src
