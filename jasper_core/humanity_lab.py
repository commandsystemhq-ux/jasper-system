"""
Section 17 — Synthetic Humanity Lab  (jasper_core/humanity_lab.py)

100% FREE & LOCAL ONLY: no external AI APIs, no HF_TOKEN. Everything runs on
the local Ollama `jasper-brain`, local Mesa 3.x multi-agent scheduling, local
SimPy discrete-event concurrency, and local Playwright Chromium.

Sub-sections
------------
17.1  GenerativeAgent  — Smallville-style agent: memory / reflection / plan /
      mood / goal, cognition driven by the local jasper-brain (with a
      deterministic heuristic fallback so the lab NEVER depends on the LLM).
17.2  PERSONAS          — 8 distinct personas (impatient_tapper,
      senior_zoomer, playful_kid, adversarial_injector, crawler_bot,
      screen_reader_user, slow_network_user, legacy_mobile_user).
17.3  HumanityModel      — Mesa collective simulation + SimPy queue /
      concurrency / traffic-bottleneck simulator (server capacity, latency,
      packet loss) that feeds the browser chaos harness.
17.4  StagingHarness     — isolated staging Vite preview / test server on a
      FREE port with seeded test state + Playwright CDP latency / packet-loss
      emulation + multi-device viewport matrix. Never touches production
      data or git.
17.5  ChaosRunner         — persona-driven journeys & deliberate chaos in
      Playwright; captures console/page errors, UI breaks; diagnoses causes
      and recommends concrete fixes.
17.6  Gate 17 report      — task_success_rate, time_on_task_s, rage_clicks,
      error_rate, funnel_dropoff, comprehension_score →
      logs/humanity_lab_report.json ("What Broke the Synthetic Humans").
"""
from __future__ import annotations

import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

ROOT = Path("/home/ubuntu/jasper").resolve()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OLLAMA_CHAT = "http://127.0.0.1:11434/api/chat"
MODEL_NAME = os.getenv("JASPER_MODEL", "jasper-brain")
LOG_DIR = ROOT / "logs"
REPORT_PATH = LOG_DIR / "humanity_lab_report.json"

# ─────────────────────────────────────────────────────────────────────────────
# Local LLM bridge (17.1) — free & local only.
# ─────────────────────────────────────────────────────────────────────────────
_LLM_LOCK = threading.Lock()


def local_brain(system: str, user: str, max_tokens: int = 160,
                 num_ctx: int = 4096, temperature: float = 0.7,
                 timeout: float = 90.0) -> Optional[str]:
    """One-shot local Ollama chat. Returns None on ANY failure — the lab is
    designed so a deterministic heuristic fallback always keeps it running."""
    import requests
    payload = {
        "model": MODEL_NAME, "stream": False, "think": False,
        "keep_alive": "5m",
        "options": {"num_ctx": num_ctx, "num_predict": max_tokens,
                    "temperature": temperature},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
    }
    try:
        with _LLM_LOCK:
            r = requests.post(OLLAMA_CHAT, json=payload, timeout=timeout)
        if r.status_code == 200:
            txt = (r.json().get("message") or {}).get("content") or ""
            return txt.strip()[:2000] or None
    except Exception:
        pass
    return None


# ─────────────────────────────────────────────────────────────────────────────
# 17.2 — Persona Library (8 distinct personas)
# ─────────────────────────────────────────────────────────────────────────────
PERSONAS: dict[str, dict[str, Any]] = {
    "impatient_tapper": {
        "goal": "Complete the task as fast as humanly possible",
        "edge_behaviors": ["rage_click", "double_submit", "rapid_navigation"],
        "patience": 1.0, "chaos_weight": 0.35,
        "system": "You are an impatient power user tapping through a UI as fast "
                  "as possible. Give terse, action-first advice (max 20 words).",
    },
    "senior_zoomer": {
        "goal": "Read every label carefully; needs large text and clarity",
        "edge_behaviors": ["slow_read", "hover_then_click", "search_for_help"],
        "patience": 8.0, "chaos_weight": 0.05,
        "system": "You are an elderly user who reads every label carefully and "
                  "asks for clarification politely. Be explicit and unhurried.",
    },
    "playful_kid": {
        "goal": "Poke every button to see what happens",
        "edge_behaviors": ["random_clicks", "emoji_spam", "rapid_navigation"],
        "patience": 3.0, "chaos_weight": 0.6,
        "system": "You are a playful child exploring a UI by poking everything. "
                  "React with curiosity and short exclamations.",
    },
    "adversarial_injector": {
        "goal": "Probe for injection, XSS and validation weaknesses",
        "edge_behaviors": ["xss_payload", "sql_probe", "oversized_input"],
        "patience": 5.0, "chaos_weight": 0.9,
        "system": "You are a red-team tester probing input fields for injection "
                  "and validation flaws. Report findings tersely.",
    },
    "crawler_bot": {
        "goal": "Enumerate endpoints and pages at machine speed",
        "edge_behaviors": ["fast_navigation", "no_js_wait", "404_probe"],
        "patience": 0.5, "chaos_weight": 0.7,
        "system": "You are a deterministic crawler bot. Output only the next "
                  "URL or action, nothing else.",
    },
    "screen_reader_user": {
        "goal": "Complete the task using only the accessibility tree",
        "edge_behaviors": ["aria_first", "keyboard_only", "slow_read"],
        "patience": 6.0, "chaos_weight": 0.1,
        "system": "You are a screen-reader user. Prefer accessible names, "
                  "keyboard navigation, and clear focus order.",
    },
    "slow_network_user": {
        "goal": "Finish the task despite 3G-like latency and loss",
        "edge_behaviors": ["retry_on_timeout", "double_submit", "slow_read"],
        "patience": 10.0, "chaos_weight": 0.2,
        "system": "You are a user on a very slow network. Be patient but "
                  "retry when things time out.",
    },
    "legacy_mobile_user": {
        "goal": "Use the product on a small old phone viewport",
        "edge_behaviors": ["small_taps", "rage_click", "scroll_hunt"],
        "patience": 4.0, "chaos_weight": 0.3,
        "system": "You are a user on a small legacy mobile screen. Complain "
                  "briefly when controls are too small or off-screen.",
    },
}

INJECTION_PAYLOADS = [
    "<script>alert(1)</script>",
    "'; DROP TABLE users;--",
    "A" * 4096,
    "{{7*7}}",
    "\u0645\u0631\u062d\u0628\u0627 <img src=x onerror=alert(1)>",
]


# ─────────────────────────────────────────────────────────────────────────────
# 17.1 — Smallville-style Generative Agent
# ─────────────────────────────────────────────────────────────────────────────
class GenerativeAgent:
    """One synthetic human. Maintains memory (recency-weighted), reflection
    (every N observations), a rolling plan, a mood, and a goal — cognition is
    driven locally by jasper-brain with a deterministic fallback."""

    def __init__(self, persona_name: str, seed: Optional[int] = None):
        if persona_name not in PERSONAS:
            raise KeyError(f"unknown persona {persona_name!r}; "
                           f"have {sorted(PERSONAS)}")
        self.persona_name = persona_name
        self.persona = PERSONAS[persona_name]
        self.goal: str = self.persona["goal"]
        self.mood: str = "neutral"
        self.memory: list[dict] = []          # recent observations
        self.reflection: str = ""             # distilled self-summary
        self.plan: list[str] = []             # rolling action plan
        self.rage_clicks = 0
        self.errors_seen = 0
        self.successes = 0
        self.time_on_task_s = 0.0
        self.comprehension_samples: list[int] = []
        self._rng = random.Random(seed)
        self._steps = 0
        self._llm_used = 0

    # ── perception ──────────────────────────────────────────────────────
    def observe(self, event: str) -> None:
        self.memory.append({"t": round(time.time(), 3), "event": event[:300]})
        if len(self.memory) > 40:
            self.memory = self.memory[-40:]
        self._steps += 1
        if self._steps % 5 == 0:
            self.reflect()
        self._update_mood(event)

    def _update_mood(self, event: str) -> None:
        ev = event.lower()
        if any(k in ev for k in ("error", "timeout", "fail", "rage", "crash")):
            self.mood = "frustrated"
            if "rage" in ev:
                self.rage_clicks += 1
        elif any(k in ev for k in ("success", "done", "completed", "pass")):
            self.mood = "delighted"
            self.successes += 1
        elif self.mood == "frustrated" and self._rng.random() < 0.3:
            self.mood = "calm"

    # ── cognition (local LLM, heuristic fallback) ───────────────────────
    def reflect(self) -> str:
        recent = "; ".join(m["event"][:60] for m in self.memory[-6:])
        sysp = self.persona["system"] + (
            " Reflect in ONE short sentence on what keeps working or breaking."
        )
        txt = local_brain(sysp, f"Recent events: {recent}", max_tokens=80)
        if txt:
            self._llm_used += 1
            self.reflection = txt
        else:
            self.reflection = (
                f"[{self.persona_name}] {len(self.memory)} events seen; "
                f"{self.rage_clicks} rage clicks; mood={self.mood}"
            )
        return self.reflection

    def make_plan(self) -> list[str]:
        behaviors = self.persona["edge_behaviors"]
        base = ["open_target_page", "locate_primary_control"]
        if "slow_read" in behaviors:
            base += ["read_all_labels", "verify_focus_order"]
        if "rage_click" in behaviors or "random_clicks" in behaviors:
            base += ["probe_secondary_controls"]
        if "xss_payload" in behaviors or "sql_probe" in behaviors:
            base += ["inject_probe_payloads", "observe_validation"]
        if "keyboard_only" in behaviors or "aria_first" in behaviors:
            base += ["tab_through_a11y_tree"]
        base += ["complete_goal", "record_outcome"]
        self.plan = base
        return base

    def next_action(self) -> str:
        """Deterministic persona-driven action choice (cheap, no LLM per step)."""
        if not self.plan:
            self.make_plan()
        idx = min(self._steps, len(self.plan) - 1)
        return self.plan[idx]

    def comprehension_probe(self) -> int:
        """0-100 self-score of how well the persona understands the UI.
        Uses jasper-brain when available, else a heuristic on mood/errors."""
        txt = local_brain(
            "You are a UX comprehension probe. Answer with a single integer "
            "0-100 only: how well would this user type understand the UI?",
            f"persona={self.persona_name}, mood={self.mood}, "
            f"errors={self.errors_seen}, memories={len(self.memory)}",
            max_tokens=8, temperature=0.0, timeout=30.0,
        )
        if txt:
            m = re.search(r"\d{1,3}", txt)
            if m:
                score = max(0, min(100, int(m.group())))
                self.comprehension_samples.append(score)
                return score
        # heuristic fallback
        base = 85 if self.mood in ("delighted", "calm") else 55
        score = max(0, min(100, base - self.errors_seen * 5 + self.successes * 2))
        self.comprehension_samples.append(score)
        return score


# ─────────────────────────────────────────────────────────────────────────────
# 17.3a — Mesa 3.x collective simulation (Smallville-style society)
# ─────────────────────────────────────────────────────────────────────────────
try:
    from mesa import Agent as _MesaAgent, Model as _MesaModel

    class _MesaHumanAgent(_MesaAgent):
        """Mesa wrapper around a GenerativeAgent so the collective runs on
        Mesa's scheduling / agent-set machinery."""

        def __init__(self, model, gen: GenerativeAgent):
            super().__init__(model)
            self.gen = gen

        def step(self):
            self.model.tick_agent(self)

    class HumanityModel(_MesaModel):
        """Mesa 3.x collective model: schedules persona agents, spreads mood,
        and records collective metrics each tick."""

        def __init__(self, persona_names: list[str], seed: int = 17):
            super().__init__(seed=seed)
            self.tick_count = 0
            self.collective_mood: dict[str, int] = {}
            self.collective_errors = 0
            self.collective_successes = 0
            self._humans = [_MesaHumanAgent(self, GenerativeAgent(p, seed=seed + i))
                            for i, p in enumerate(persona_names)]
            # register with Mesa's internal agent set (do NOT shadow .agents)
            for h in self._humans:
                self._all_agents.add(h)

        def tick_agent(self, h: "_MesaHumanAgent") -> None:
            gen = h.gen
            gen.observe(f"tick {self.tick_count} action={gen.next_action()}")
            self.collective_mood[gen.mood] = self.collective_mood.get(gen.mood, 0) + 1
            self.collective_errors += gen.errors_seen
            self.collective_successes += gen.successes

        def step(self):
            self.tick_count += 1
            self._all_agents.do("step")

except ImportError:  # pragma: no cover — mesa is installed; keep import-safe
    class HumanityModel:  # type: ignore
        def __init__(self, *a, **k):
            raise RuntimeError("mesa is required for the collective simulation")


# ─────────────────────────────────────────────────────────────────────────────
# 17.3b — SimPy queue / concurrency / traffic-bottleneck simulator
# ─────────────────────────────────────────────────────────────────────────────
class TrafficBottleneckSim:
    """Discrete-event model of the product's request path: a capacity-limited
    server (the API), a request queue, per-persona latency and packet loss.
    Used to (a) produce bottleneck statistics and (b) choose realistic CDP
    network emulation parameters for the browser chaos harness."""

    def __init__(self, capacity: int = 4, seed: int = 17):
        import simpy
        self._simpy = simpy
        self.capacity = capacity
        self.env = simpy.Environment()
        self.server = simpy.Resource(self.env, capacity=capacity)
        self.rng = random.Random(seed)
        self.latencies: list[float] = []
        self.timeouts = 0
        self.completed = 0
        self.queue_waits: list[float] = []

    def _persona_latency(self, persona: str) -> float:
        base = {"impatient_tapper": 0.05, "crawler_bot": 0.02,
                "senior_zoomer": 0.4, "screen_reader_user": 0.3,
                "slow_network_user": 1.2, "legacy_mobile_user": 0.6,
                "playful_kid": 0.1, "adversarial_injector": 0.15}
        return base.get(persona, 0.2)

    def _request(self, persona: str):
        simpy = self._simpy
        t0 = self.env.now
        with self.server.request() as req:
            yield req
            self.queue_waits.append(self.env.now - t0)
            lat = self._persona_latency(persona) * self.rng.uniform(0.5, 2.0)
            yield self.env.timeout(lat)
            self.latencies.append(lat)
            self.completed += 1
            # packet-loss model: slow-network persona loses more
            loss_p = 0.25 if persona == "slow_network_user" else 0.02
            if self.rng.random() < loss_p:
                self.timeouts += 1

    def run(self, requests_per_persona: int = 25) -> dict:
        for persona in PERSONAS:
            for _ in range(requests_per_persona):
                self.env.process(self._request(persona))
        self.env.run(until=10_000)
        waits = sorted(self.queue_waits) or [0.0]
        lats = sorted(self.latencies) or [0.0]
        p95_wait = waits[int(len(waits) * 0.95) - 1 if len(waits) > 1 else 0]
        p95_lat = lats[int(len(lats) * 0.95) - 1 if len(lats) > 1 else 0]
        return {
            "capacity": self.capacity,
            "requests": self.completed + self.timeouts,
            "completed": self.completed,
            "timeouts": self.timeouts,
            "timeout_rate": round(self.timeouts / max(1, self.completed + self.timeouts), 4),
            "p95_queue_wait_s": round(p95_wait, 4),
            "p95_service_latency_s": round(p95_lat, 4),
            "bottleneck": "server_capacity" if p95_wait > p95_lat else "service_latency",
        }


# ─────────────────────────────────────────────────────────────────────────────
# 17.4 — Isolated Staging Harness
# ─────────────────────────────────────────────────────────────────────────────
VIEWPORT_MATRIX: dict[str, dict[str, int]] = {
    "desktop": {"width": 1440, "height": 900},
    "laptop": {"width": 1024, "height": 768},
    "tablet": {"width": 768, "height": 1024},
    "mobile": {"width": 390, "height": 844},
    "legacy_mobile": {"width": 320, "height": 480},
}


def free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return s.getsockname()[1]


class StagingHarness:
    """Launches an ISOLATED staging server for the built web_ui on a free
    port with seeded test state. Never mutates production data or git.

    Two modes:
      * vite  — real `vite preview` of web_ui/dist (used when dist exists)
      * static — tiny http.server fallback serving dist (or a seeded probe
                 page) so the lab always has something real to attack.
    """

    SEED_STATE = {
        "seed": 17,
        "personas": sorted(PERSONAS),
        "purpose": "synthetic humanity lab staging — isolated, non-production",
    }

    def __init__(self, use_vite: bool = True):
        self.use_vite = use_vite
        self.port = free_port()
        self.proc: Optional[subprocess.Popen] = None
        self.mode = "static"
        self.root: Optional[Path] = None

    # ── lifecycle ────────────────────────────────────────────────────────
    def start(self) -> str:
        dist = ROOT / "web_ui" / "dist"
        if self.use_vite and dist.exists() and shutil.which("npx"):
            try:
                self.proc = subprocess.Popen(
                    ["npx", "vite", "preview", "--port", str(self.port),
                     "--strictPort", "--host", "127.0.0.1",
                     "--bypass-lock"],
                    cwd=str(ROOT / "web_ui"),
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
                self.mode = "vite"
            except Exception:
                self.proc = None
        if self.proc is None:
            # static fallback: serve dist if present else a seeded probe page
            serve_dir = dist if dist.exists() else None
            if serve_dir is None:
                serve_dir = Path(f"/tmp/humanity_lab_staging_{self.port}")
                serve_dir.mkdir(parents=True, exist_ok=True)
                (serve_dir / "index.html").write_text(
                    self._seeded_probe_html(), encoding="utf-8")
            self.root = serve_dir
            self.proc = subprocess.Popen(
                [str(ROOT / ".venv" / "bin" / "python"), "-m", "http.server",
                 str(self.port), "--bind", "127.0.0.1"],
                cwd=str(serve_dir),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            self.mode = "static"
        self._wait_ready(timeout=20.0)
        # seeded test state — lab-local only, never production memory/
        seed_path = LOG_DIR / "humanity_lab_seed.json"
        seed_path.parent.mkdir(parents=True, exist_ok=True)
        seed_path.write_text(json.dumps(self.SEED_STATE, indent=2), encoding="utf-8")
        return self.url

    def _seeded_probe_html(self) -> str:
        return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,"
                "initial-scale=1'><title>Humanity Lab Staging</title></head>"
                "<body><h1>Synthetic Humanity Lab — staging probe</h1>"
                "<button id='primary'>Begin task</button>"
                "<input id='probe' placeholder='type here' aria-label='probe'>"
                "<p id='status'>ready</p>"
                "<script>document.getElementById('primary').addEventListener("
                "'click',()=>{document.getElementById('status').textContent="
                "'task started';});</script></body></html>")

    def _wait_ready(self, timeout: float = 20.0) -> None:
        import requests
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                r = requests.get(self.url, timeout=2)
                if r.status_code < 500:
                    return
            except Exception:
                time.sleep(0.25)
        raise RuntimeError(f"staging server on port {self.port} never became ready")

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def stop(self) -> None:
        if self.proc is not None:
            try:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            except Exception:
                pass
            self.proc = None


# ─────────────────────────────────────────────────────────────────────────────
# 17.5 — Live Browser Chaos & Task Runner
# ─────────────────────────────────────────────────────────────────────────────
class ChaosRunner:
    """Runs persona-driven journeys against the staging URL with Playwright,
    deliberately injecting chaos (rage clicks, injection probes, viewport
    stress), capturing console/page errors, then diagnosing causes."""

    def __init__(self, url: str, seed: int = 17):
        self.url = url
        self.seed = seed
        self.results: list[dict] = []
        self._pw_errors: dict[str, list[str]] = {}

    # ── CDP network emulation (latency / packet loss) ──────────────────
    @staticmethod
    def _emulate_network(context, persona: str) -> None:
        """Playwright CDP network conditions per persona.
        slow_network_user gets 3G-like latency + loss; crawler gets none."""
        try:
            cdp = context.new_cdp_session(context.pages[0]) if context.pages else None
        except Exception:
            cdp = None
        if persona == "slow_network_user":
            try:
                # offline-then-online cycling emulates packet loss
                for _ in range(2):
                    context.set_offline(True)
                    time.sleep(0.15)
                    context.set_offline(False)
                    time.sleep(0.35)
            except Exception:
                pass
        if persona in ("slow_network_user", "legacy_mobile_user"):
            try:
                cdp = context.new_cdp_session(context.new_page())
                cdp.send("Network.enable")
                cdp.send("Network.emulateNetworkConditions", {
                    "offline": False,
                    "latency": 300 if persona == "slow_network_user" else 120,
                    "downloadThroughput": 400_000 if persona == "slow_network_user" else 2_000_000,
                    "uploadThroughput": 200_000 if persona == "slow_network_user" else 1_000_000,
                })
            except Exception:
                pass

    def _chaos_actions(self, persona: str) -> list[dict]:
        """Deliberate chaos scripted per persona edge-behaviour."""
        acts: list[dict] = []
        behaviors = PERSONAS[persona]["edge_behaviors"]
        rng = random.Random(self.seed + hash(persona) % 1000)
        if "rage_click" in behaviors:
            for _ in range(5):
                acts.append({"type": "rage_click"})
        if "random_clicks" in behaviors:
            acts.append({"type": "random_click"})
        if "xss_payload" in behaviors or "sql_probe" in behaviors:
            payload = rng.choice(INJECTION_PAYLOADS)
            acts.append({"type": "fill_probe", "value": payload})
            acts.append({"type": "submit_probe"})
        if "oversized_input" in behaviors:
            acts.append({"type": "fill_probe", "value": "A" * 2048})
        if "keyboard_only" in behaviors:
            acts.append({"type": "press_key", "key": "Tab"})
            acts.append({"type": "press_key", "key": "Enter"})
        if "scroll_hunt" in behaviors:
            acts.append({"type": "scroll"})
        return acts

    def run_persona(self, persona: str, viewport: str = "desktop") -> dict:
        """One persona journey. Returns metrics dict."""
        from playwright.sync_api import sync_playwright
        gen = GenerativeAgent(persona, seed=self.seed)
        gen.make_plan()
        errors: list[str] = []
        rage_clicks = 0
        t0 = time.time()
        success = False
        vp = VIEWPORT_MATRIX.get(viewport, VIEWPORT_MATRIX["desktop"])
        chaos = self._chaos_actions(persona)

        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                context = browser.new_context(viewport=vp)
                page = context.new_page()
                page.on("console", lambda m: errors.append(m.text)
                        if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append(str(e)))
                self._emulate_network(context, persona)
                gen.observe("navigate_start")
                page.goto(self.url, wait_until="domcontentloaded", timeout=25000)
                gen.observe("page_loaded")

                for act in chaos:
                    try:
                        if act["type"] == "rage_click":
                            btn = page.locator("button").first
                            if btn.count():
                                for _ in range(3):
                                    btn.click(timeout=1500)
                            rage_clicks += 1
                            gen.observe("rage_click burst")
                        elif act["type"] == "random_click":
                            btns = page.locator("button")
                            if btns.count():
                                btns.nth(gen._rng.randrange(min(btns.count(), 6))).click(timeout=1500)
                        elif act["type"] == "fill_probe":
                            inp = page.locator("input, textarea").first
                            if inp.count():
                                inp.fill(act["value"][:512], timeout=2000)
                            gen.observe("probe payload entered")
                        elif act["type"] == "submit_probe":
                            inp = page.locator("input, textarea").first
                            if inp.count():
                                inp.press("Enter", timeout=2000)
                        elif act["type"] == "press_key":
                            page.keyboard.press(act["key"])
                        elif act["type"] == "scroll":
                            page.mouse.wheel(0, 600)
                    except Exception as ex:
                        errors.append(f"chaos_action_error: {type(ex).__name__}")
                        gen.errors_seen += 1

                # primary task journey: find first actionable control & use it
                try:
                    btn = page.locator("button, a, [role=button]").first
                    if btn.count():
                        btn.click(timeout=3000)
                        success = True
                        gen.observe("primary_task_completed")
                except Exception:
                    gen.errors_seen += 1

                # comprehension probe (local LLM or heuristic)
                gen.comprehension_probe()
                browser.close()
        except Exception as ex:
            errors.append(f"harness_error: {type(ex).__name__}: {str(ex)[:120]}")

        elapsed = time.time() - t0
        gen.time_on_task_s = round(elapsed, 3)
        gen.rage_clicks = max(gen.rage_clicks, rage_clicks)
        gen.errors_seen += len([e for e in errors if "error" in e.lower()])
        self._pw_errors[persona] = errors[:20]
        result = {
            "persona": persona,
            "viewport": viewport,
            "success": success,
            "time_on_task_s": gen.time_on_task_s,
            "rage_clicks": gen.rage_clicks,
            "console_errors": len(errors),
            "error_samples": errors[:5],
            "comprehension_score": (sum(gen.comprehension_samples) /
                                    len(gen.comprehension_samples)) if gen.comprehension_samples else 0,
            "mood": gen.mood,
            "reflection": gen.reflection,
            "plan": gen.plan,
            "llm_calls": gen._llm_used,
        }
        self.results.append(result)
        return result

    # ── diagnosis ────────────────────────────────────────────────────────
    def diagnose(self) -> list[dict]:
        """Map observed breakages to concrete causes + fixes."""
        findings: list[dict] = []
        seen = set()
        for r in self.results:
            for err in r["error_samples"]:
                key = err[:80]
                if key in seen:
                    continue
                seen.add(key)
                cause, fix = self._classify(err)
                findings.append({"persona": r["persona"], "error": err[:200],
                                 "cause": cause, "recommended_fix": fix})
        return findings

    @staticmethod
    def _classify(err: str) -> tuple[str, str]:
        e = err.lower()
        if "timeout" in e or "timed out" in e:
            return ("slow/unresponsive control under load",
                    "Add optimistic UI + disable buttons during pending requests; "
                    "raise timeouts for slow-network personas.")
        if "script" in e or "xss" in e or "onerror" in e:
            return ("unescaped user input rendered",
                    "Sanitise/escape all user-supplied strings; use textContent "
                    "instead of innerHTML; add CSP header.")
        if "rage" in e:
            return ("user frustration — control hard to reach or unresponsive",
                    "Enlarge tap targets to >=44px, add loading skeletons, "
                    "and surface progress feedback.")
        if "404" in e or "not found" in e:
            return ("broken route/asset",
                    "Fix routing fallback and verify asset base path.")
        return ("unclassified console/page error",
                "Add structured client-side error reporting and a repro capture.")


# ─────────────────────────────────────────────────────────────────────────────
# 17.6 — Gate 17 report: "What Broke the Synthetic Humans"
# ─────────────────────────────────────────────────────────────────────────────
def compute_metrics(runner: ChaosRunner, mesa_summary: dict,
                    simpy_summary: dict) -> dict:
    results = runner.results or []
    n = max(1, len(results))
    successes = sum(1 for r in results if r["success"])
    times = [r["time_on_task_s"] for r in results]
    rage = sum(r["rage_clicks"] for r in results)
    errs = sum(r["console_errors"] for r in results)
    comp = [r["comprehension_score"] for r in results if r["comprehension_score"]]
    # funnel dropoff: personas that started but never succeeded
    started = len(results)
    dropped = started - successes
    return {
        "task_success_rate": round(successes / n, 4),
        "time_on_task_s": {"mean": round(sum(times) / n, 3),
                           "max": round(max(times), 3) if times else 0.0},
        "rage_clicks": rage,
        "error_rate": round(errs / n, 4),
        "funnel_dropoff": round(dropped / started, 4) if started else 0.0,
        "comprehension_score": round(sum(comp) / len(comp), 2) if comp else 0.0,
        "per_persona": results,
        "findings": runner.diagnose(),
        "collective": mesa_summary,
        "traffic": simpy_summary,
    }


def run_humanity_lab(personas: Optional[list[str]] = None,
                     chaos_rounds: int = 1,
                     seed: int = 17,
                     run_browser: bool = True,
                     viewport: str = "desktop",
                     progress_cb: Optional[Callable[[dict], None]] = None
                     ) -> dict:
    """Master entrypoint for Section 17. Returns the Gate 17 report dict and
    persists it to logs/humanity_lab_report.json."""
    cb = progress_cb if callable(progress_cb) else (lambda s: None)
    persona_names = list(personas) if personas else sorted(PERSONAS)
    for p in persona_names:
        if p not in PERSONAS:
            raise KeyError(f"unknown persona {p!r}")
    t_start = time.time()
    cb({"stage": "mesa_collective", "personas": persona_names})

    # ── 17.1 / 17.3a — Mesa collective ──────────────────────────────────
    model = HumanityModel(persona_names, seed=seed)
    ticks = max(3, min(20, 3 * len(persona_names)))
    for _ in range(ticks):
        model.step()
    mesa_summary = {
        "ticks": model.tick_count,
        "agents": len(persona_names),
        "mood_distribution": model.collective_mood,
        "collective_errors": model.collective_errors,
        "collective_successes": model.collective_successes,
    }
    cb({"stage": "mesa_done", **{k: v for k, v in mesa_summary.items()
                                  if k != "mood_distribution"}})

    # ── 17.3b — SimPy bottleneck ────────────────────────────────────────
    cb({"stage": "simpy_traffic"})
    sim = TrafficBottleneckSim(capacity=4, seed=seed)
    simpy_summary = sim.run(requests_per_persona=max(5, 25 // max(1, len(persona_names)) * len(persona_names) // max(1, len(persona_names)) or 5) if False else 25)
    cb({"stage": "simpy_done", "bottleneck": simpy_summary["bottleneck"]})

    # ── 17.4 / 17.5 — staging + chaos ──────────────────────────────────
    browser_results: list[dict] = []
    staging_url = None
    findings: list[dict] = []
    if run_browser:
        cb({"stage": "staging"})
        harness = StagingHarness(use_vite=True)
        try:
            staging_url = harness.start()
            cb({"stage": "staging_up", "url": staging_url, "mode": harness.mode})
            runner = ChaosRunner(staging_url, seed=seed)
            rounds = max(1, chaos_rounds)
            for p in persona_names:
                for rd in range(rounds):
                    cb({"stage": "chaos", "persona": p, "round": rd})
                    browser_results.append(runner.run_persona(p, viewport=viewport))
            findings = runner.diagnose()
            runner_results = runner.results
        finally:
            harness.stop()
    else:
        runner_results = []

    # ── 17.6 — Gate 17 report ───────────────────────────────────────────
    if run_browser and browser_results:
        n = max(1, len(browser_results))
        successes = sum(1 for r in browser_results if r["success"])
        times = [r["time_on_task_s"] for r in browser_results]
        rage = sum(r["rage_clicks"] for r in browser_results)
        errs = sum(r["console_errors"] for r in browser_results)
        comp = [r["comprehension_score"] for r in browser_results if r["comprehension_score"]]
        metrics = {
            "task_success_rate": round(successes / n, 4),
            "time_on_task_s": {"mean": round(sum(times) / n, 3),
                               "max": round(max(times), 3) if times else 0.0},
            "rage_clicks": rage,
            "error_rate": round(errs / n, 4),
            "funnel_dropoff": round((n - successes) / n, 4),
            "comprehension_score": round(sum(comp) / len(comp), 2) if comp else 0.0,
            "per_persona": browser_results,
            "findings": findings,
            "collective": mesa_summary,
            "traffic": simpy_summary,
        }
    else:
        metrics = {
            "task_success_rate": None, "time_on_task_s": None,
            "rage_clicks": 0, "error_rate": None, "funnel_dropoff": None,
            "comprehension_score": None, "per_persona": [], "findings": [],
            "collective": mesa_summary, "traffic": simpy_summary,
        }

    report = {
        "title": "What Broke the Synthetic Humans",
        "section": 17,
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "elapsed_s": round(time.time() - t_start, 2),
        "personas": persona_names,
        "staging_url": staging_url,
        "gate17": metrics,
        "verdict": _verdict(metrics),
    }
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2),
                           encoding="utf-8")
    cb({"stage": "report_saved", "path": str(REPORT_PATH)})
    return report


def _verdict(metrics: dict) -> str:
    tsr = metrics.get("task_success_rate")
    if tsr is None:
        return "browser stage skipped — collective + traffic gates only"
    if tsr >= 0.9:
        return "GREEN — synthetic humans completed tasks; minor friction only"
    if tsr >= 0.6:
        return "AMBER — measurable dropoff; see findings for fixes"
    return "RED — widespread failure; prioritise top findings"


def latest_report() -> Optional[dict]:
    try:
        if REPORT_PATH.exists():
            return json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return None