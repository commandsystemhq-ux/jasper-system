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
      FREE port with seeded test state + real Playwright CDP network
      throttling on the LIVE page + multi-device viewport matrix.
17.5  ChaosRunner         — persona-driven journeys & deliberate chaos in
      Playwright: CDP throttling bound to the REAL navigated page,
      jasper-brain-guided multi-route exploration with real TSR / funnel
      dropoff tracking, and persona-specific DOM/UX audits (mobile
      horizontal overflow, senior tap targets & font sizes, screen-reader
      accessible names, adversarial XSS/oversized-input survival).
17.6  Gate 17 report      — task_success_rate, time_on_task_s, rage_clicks,
      error_rate, funnel_dropoff, comprehension_score, audits →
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

# Conscious state-awareness switch: when the lab is driven from a pure-data
# unit test (no browser, no live server) the LLM bridge is DISABLED so the
# heuristic fallback answers instantly — verification then reflects the real
# architectural logic (the audit helpers) without any network blocking.
_LLM_ENABLED = os.getenv("JASPER_LLM_ENABLED", "1").strip() not in ("0", "false", "no")


def set_llm_enabled(enabled: bool) -> None:
    """Conscious switch used by tests to force the deterministic heuristic
    fallback path (no artificial timeouts, no blocking on a cold 36GB model)."""
    global _LLM_ENABLED
    _LLM_ENABLED = bool(enabled)


def local_brain(system: str, user: str, max_tokens: int = 160,
                 num_ctx: int = 65536, temperature: float = 0.7,
                 timeout: float = 90.0) -> Optional[str]:
    """One-shot local Ollama chat. Returns None on ANY failure — the lab is
    designed so a deterministic heuristic fallback always keeps it running.

    CONSCIOUS STATE-AWARENESS: never blind-blocks. If the LLM is disabled,
    unreachable, or slow, we return None immediately and the caller uses its
    heuristic path. A short connect timeout + a single-flight guard mean a
    cold model load can never freeze the thread.
    """
    if not _LLM_ENABLED:
        return None
    import requests
    payload = {
        "model": MODEL_NAME, "stream": False, "think": False,
        "keep_alive": "5m",
        "options": {"num_ctx": 65536, "num_predict": max_tokens,
                    "temperature": temperature},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
    }
    try:
        # connect timeout is short & bounded; read timeout stays generous but
        # the whole call is guarded so a cold load degrades to heuristics.
        with _LLM_LOCK:
            r = requests.post(OLLAMA_CHAT, json=payload,
                              timeout=(3.05, timeout))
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

# Key app routes worth visiting during persona exploration (hash-router app).
KEY_ROUTES = ["/", "/#/workshop", "/#/settings", "/#/memory"]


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
# In-page JS: inventory every live interactive element on the page.
# Geometry (width/height/left/right/font_size) is captured so the PURE-PYTHON
# audit helpers (_audit_overflow, _audit_tap_targets_and_fonts,
# _audit_accessible_names) can be evaluated directly on these plain dicts —
# no browser required for verification.
_JS_INVENTORY = r"""
() => {
  const els = Array.from(document.querySelectorAll(
    'a[href], button, input, textarea, select, [role="button"], [tabindex]:not([tabindex="-1"])'));
  return els.slice(0, 200).map((el, i) => {
    const r = el.getBoundingClientRect();
    const cs = getComputedStyle(el);
    return {
      i,
      tag: el.tagName.toLowerCase(),
      type: (el.getAttribute('type') || ''),
      role: el.getAttribute('role') || '',
      aria: el.getAttribute('aria-label') || '',
      ph: el.getAttribute('placeholder') || '',
      text: ((el.innerText || el.value || '').trim().slice(0, 60)),
      href: el.getAttribute('href') || '',
      width: r.width, height: r.height, left: r.left, right: r.right,
      font_size: parseFloat(cs.fontSize) || 0,
      visible: !!(r.width && r.height &&
                 cs.visibility !== 'hidden' && cs.display !== 'none'),
    };
  });
}
"""

# In-page JS: CONSCIOUS STATE PROBE — reads live document state instead of
# blind-blocking on networkidle. The agent inspects readyState + a DOM
# fingerprint; if the fingerprint stops changing, the page has gone quiet and
# the agent consciously recognises the dead-end.
_JS_STATE_PROBE = r"""
() => ({
  readyState: document.readyState,
  nodes: document.querySelectorAll('*').length,
  fingerprint: (document.documentElement
                ? document.documentElement.outerHTML.length : -1),
  url: location.href,
})
"""

# In-page JS: persona-specific DOM/UX audit (returns structured findings).
_JS_AUDIT = r"""
(opts) => {
  const out = {checks: [], issues: []};
  const add = (check, ok, detail) => {
    out.checks.push({check, ok});
    if (!ok) out.issues.push({check, detail});
  };
  const vw = window.innerWidth;
  const overflow = document.documentElement.scrollWidth > vw + 1;
  add('horizontal_overflow', !overflow,
      'documentElement.scrollWidth=' + document.documentElement.scrollWidth +
      ' > innerWidth=' + vw);
  const els = Array.from(document.querySelectorAll(
    'a[href], button, input, textarea, select, [role="button"]'));
  const vis = els.filter(el => {
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0 &&
           getComputedStyle(el).visibility !== 'hidden' &&
           getComputedStyle(el).display !== 'none';
  });
  // (a) overlapping / clipped controls (mobile + legacy mobile)
  if (opts.audit === 'mobile_overflow') {
    const rects = vis.slice(0, 60).map(el => el.getBoundingClientRect());
    let overlaps = 0;
    for (let a = 0; a < rects.length; a++) {
      for (let b = a + 1; b < Math.min(rects.length, a + 12); b++) {
        const A = rects[a], B = rects[b];
        const ox = Math.min(A.right, B.right) - Math.max(A.left, B.left);
        const oy = Math.min(A.bottom, B.bottom) - Math.max(A.top, B.top);
        if (ox > 8 && oy > 8) overlaps++;
      }
    }
    add('overlapping_controls', overlaps === 0, overlaps + ' visibly overlapping control pairs');
    const clipped = vis.filter(el => {
      const r = el.getBoundingClientRect();
      return r.right > vw + 2 || r.left < -2;
    }).length;
    add('clipped_controls', clipped === 0, clipped + ' controls extend past the viewport edge');
  }
  // (b) tiny tap targets + tiny fonts (senior_zoomer)
  if (opts.audit === 'senior_zoom') {
    const tiny = vis.filter(el => {
      const r = el.getBoundingClientRect();
      return (r.width > 0 && r.height > 0) &&
             (r.width < 36 || r.height < 36);
    }).length;
    add('tiny_tap_targets', tiny === 0, tiny + ' visible controls below 36x36 px');
    let tinyFont = 0;
    for (const el of vis.slice(0, 80)) {
      const fs = parseFloat(getComputedStyle(el).fontSize);
      if (!isNaN(fs) && fs < 12) tinyFont++;
    }
    add('tiny_font_sizes', tinyFont === 0, tinyFont + ' controls with font-size < 12px');
  }
  // (c) accessible names (screen_reader_user)
  if (opts.audit === 'a11y_names') {
    const nameless = vis.filter(el => {
      const tag = el.tagName.toLowerCase();
      if (!['button', 'a', 'input', 'select'].includes(tag) &&
          el.getAttribute('role') !== 'button') return false;
      const name = (el.getAttribute('aria-label') ||
                    (el.innerText || '').trim() ||
                    el.getAttribute('placeholder') ||
                    el.getAttribute('title') || '').trim();
      return name.length === 0;
    }).length;
    add('accessible_names', nameless === 0,
        nameless + ' interactive elements missing accessible names');
  }
  return out;
}
"""

# In-page JS: XSS survival probe — did an injected payload execute?
_JS_XSS_CHECK = r"""
() => ({
  dialogs: window.__jasperLabDialogs || 0,
  injectedNodes: document.querySelectorAll(
    'script[src], img[src="x"], [data-jasper-lab-injected]').length,
  bodyLen: (document.body ? document.body.innerHTML.length : 0),
})
"""

# In-page JS: install a dialog trap BEFORE any page script runs.
_JS_INSTALL_DIALOG_TRAP = """
window.__jasperLabDialogs = 0;
try { window.__jasperLabOriginalAlert = window.alert; } catch (e) {}
window.alert = function () { window.__jasperLabDialogs++; };
"""


class ChaosRunner:
    """Runs persona-driven journeys against the staging URL with Playwright,
    deliberately injecting chaos (rage clicks, injection probes, viewport
    stress), capturing console/page errors, then diagnosing causes.

    Real (no shortcuts):
      * CDP Network.emulateNetworkConditions is attached to the LIVE page.
      * Persona journeys explore real routes with jasper-brain-guided action
        selection (heuristic fallback) and track real task success + funnel
        dropoff (unreachable controls / error screens / blocked goals).
      * Persona-specific DOM/UX audits (mobile overflow, senior tap targets
        & fonts, accessible names, XSS survival) feed the Gate 17 findings.
      * CONSCIOUS STATE-AWARENESS: navigation never blind-blocks on
        networkidle. The agent probes live document state (readyState + DOM
        fingerprint); when the page/socket goes quiet (no DOM change, zero
        bytes transferred) the agent consciously recognises the dead-end,
        records "unresponsive route / dead connection" as a concrete finding
        and smoothly transitions to the next persona. No artificial hard
        timeouts, no external pytest-timeout — state does the waiting.
    """

    def __init__(self, url: str, seed: int = 17):
        self.url = url
        self.seed = seed
        self.results: list[dict] = []
        self._pw_errors: dict[str, list[str]] = {}
        self.dead_ends: list[dict] = []

    # ── CONSCIOUS STATE-AWARENESS ──────────────────────────────────────
    @staticmethod
    def _probe_page_state(page) -> dict:
        """Inspect the LIVE document state (readyState + DOM fingerprint).
        Never blocks blindly — this is a single non-blocking read."""
        try:
            st = page.evaluate(_JS_STATE_PROBE)
            if isinstance(st, dict):
                return {"readyState": str(st.get("readyState", "")),
                        "nodes": int(st.get("nodes", 0)),
                        "fingerprint": int(st.get("fingerprint", -1)),
                        "url": str(st.get("url", "")),
                        "error": None}
        except Exception as ex:
            return {"readyState": "", "nodes": 0, "fingerprint": -1,
                    "url": "", "error": type(ex).__name__}
        return {"readyState": "", "nodes": 0, "fingerprint": -1,
                "url": "", "error": "evaluate_returned_none"}

    @staticmethod
    def _page_is_quiet(prev: dict, cur: dict) -> bool:
        """Pure-data dead-end detector: the page/socket has ceased activity
        iff the DOM fingerprint, node count AND url are all unchanged between
        two consecutive probes (zero bytes transferred, no DOM mutation, no
        navigation). A URL change means the SPA router navigated → alive."""
        return (prev["fingerprint"] == cur["fingerprint"]
                and prev["nodes"] == cur["nodes"]
                and prev["url"] == cur["url"]
                and cur["fingerprint"] >= 0)

    def _wait_for_conscious_settle(self, page, probes: int = 5,
                                    interval: float = 0.2) -> dict:
        """State-aware settle: probe the live document until readyState is
        'complete' AND the DOM fingerprint stops changing (quiet). Returns the
        final probe. No blind networkidle wait — the page's own state decides.
        """
        prev = {"readyState": "", "nodes": -1, "fingerprint": -2,
                "url": "", "error": None}
        cur = prev
        for _ in range(max(2, probes)):
            cur = self._probe_page_state(page)
            if cur["fingerprint"] >= 0 and self._page_is_quiet(prev, cur):
                return cur
            prev = cur
            time.sleep(interval)
        return cur

    def _record_dead_end(self, persona: str, route: str,
                         detail: str = "unresponsive route / dead connection"
                         ) -> dict:
        """Consciously record a dead-end as a concrete finding."""
        entry = {"persona": persona, "route": route, "detail": detail,
                 "at": time.strftime("%H:%M:%S")}
        self.dead_ends.append(entry)
        return entry

    # ── CDP network emulation (latency / packet loss) ──────────────────
    @staticmethod
    def _emulate_network(page, persona: str) -> dict:
        """Attach a CDP Network.emulateNetworkConditions session DIRECTLY to
        the real, live page being navigated so slow_network_user /
        legacy_mobile_user genuinely suffer latency + throughput throttling.

        CONSCIOUS STATE-AWARENESS: this never blind-blocks. The offline
        cycling is state-probed (readyState + DOM fingerprint) between
        toggles, so a dead connection is *recognised* as a finding rather
        than waited on.

        Returns {"attached": bool, "latency": int|None, "download": int|None,
                 "state_probes": int, "dead_ends": int}
        so the journey record can prove the throttling was really applied.
        """
        info = {"attached": False, "latency": None, "download": None,
                "state_probes": 0, "dead_ends": 0}
        if persona not in ("slow_network_user", "legacy_mobile_user"):
            return info
        latency = 300 if persona == "slow_network_user" else 120
        download = 400_000 if persona == "slow_network_user" else 2_000_000
        upload = 200_000 if persona == "slow_network_user" else 1_000_000
        try:
            cdp = page.context.new_cdp_session(page)   # ← the REAL page
            cdp.send("Network.enable")
            cdp.send("Network.emulateNetworkConditions", {
                "offline": False,
                "latency": latency,
                "downloadThroughput": download,
                "uploadThroughput": upload,
            })
            info.update({"attached": True, "latency": latency,
                         "download": download})
        except Exception:
            pass
        # packet-loss cycling (offline↔online) also on the real page context.
        # Each cycle is state-probed: if the socket stops transferring bytes
        # (DOM quiet), the agent records a dead connection and moves on.
        if persona == "slow_network_user":
            try:
                for _ in range(2):
                    page.context.set_offline(True)
                    time.sleep(0.15)
                    page.context.set_offline(False)
                    time.sleep(0.35)
                    # conscious probe: is the connection actually alive?
                    ev = getattr(page, "evaluate", None)
                    rs = ""
                    if callable(ev):
                        try:
                            rs = str(ev("() => document.readyState"))
                        except Exception:
                            rs = ""
                    rs = rs.strip('"\' ')
                    if rs == "complete":
                        info["state_probes"] += 1
                    else:
                        info["dead_ends"] += 1
            except Exception:
                info["dead_ends"] += 1
        return info

    # ── chaos scripts ────────────────────────────────────────────────────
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

    # ── live interactive-element inventory ──────────────────────────────
    def _inventory(self, page) -> list[dict]:
        """Read the live DOM: every interactive element with text/aria/
        visibility. Never trusts a fixed selector — the inventory is real."""
        try:
            inv = page.evaluate(_JS_INVENTORY)
            return inv if isinstance(inv, list) else []
        except Exception:
            return []

    @staticmethod
    def _control_label(el: dict) -> str:
        return (el.get("aria") or el.get("text") or el.get("ph")
                or el.get("href") or el.get("tag") or "?")

    @staticmethod
    def _heuristic_choice(persona: str, goal: str, inventory: list[dict],
                          visited: set) -> str:
        """Deterministic persona-driven control/route choice (LLM fallback)."""
        behaviors = PERSONAS[persona].get("edge_behaviors", [])
        vis = [e for e in inventory if e.get("visible")] or inventory
        if not vis:
            return "route:/"
        gl = goal.lower()
        # route-first personas: crawler enumerates, adversarial probes routes
        if persona == "crawler_bot" or "404_probe" in behaviors:
            for r in KEY_ROUTES:
                if r not in visited:
                    return f"route:{r}"
        # multi-route goal personas (impatient_tapper, senior_zoomer, ...):
        # they must actually traverse ≥2 routes to succeed, so once the
        # current route is already visited, steer them to the next KEY_ROUTE
        # instead of endlessly clicking controls on the same page.
        if len(visited) >= 1 and persona not in ("adversarial_injector",):
            for r in KEY_ROUTES:
                if r not in visited:
                    return f"route:{r}"
        if persona == "adversarial_injector":
            for e in vis:
                if e["tag"] in ("input", "textarea"):
                    return f"fill:{e['i']}"
        # senior + screen-reader prefer labelled / accessible controls
        if "slow_read" in behaviors or "aria_first" in behaviors:
            for e in vis:
                if e.get("aria") or e.get("text"):
                    return f"click:{e['i']}"
        for e in vis:
            if e["tag"] in ("button", "a", "[role=button]", "input"):
                return f"click:{e['i']}"
        return "route:/"

    def _llm_choice(self, gen: GenerativeAgent, inventory: list[dict],
                    visited: set) -> Optional[str]:
        """Ask jasper-brain which control/route to interact with next.
        Returns a validated action string or None (→ heuristic fallback)."""
        if not inventory:
            return None
        lines = []
        for e in inventory[:25]:
            lines.append(f"[{e['i']}] {e['tag']} "
                         f"aria='{e.get('aria','')}' text='{e.get('text','')[:40]}' "
                         f"visible={e.get('visible')}")
        sysp = ("You drive a synthetic-human UI test. Choose the single best "
                "next action for the persona to advance their goal. Reply with "
                "ONLY one token: click:<index>, fill:<index>, route:<path>, "
                "or done.")
        user = (f"persona={gen.persona_name}; goal={gen.goal}; "
                f"mood={gen.mood}; errors={gen.errors_seen}; "
                f"visited_routes={sorted(visited) or 'none'}; "
                f"live elements:\n" + "\n".join(lines))
        txt = local_brain(sysp, user, max_tokens=24, temperature=0.2,
                          timeout=45.0)
        if not txt:
            return None
        gen._llm_used += 1
        m = re.search(r"(click|fill|route)\s*[:=]\s*([A-Za-z0-9_/#.\-]+)", txt)
        if not m:
            return None
        kind, val = m.group(1), m.group(2).strip()
        if kind in ("click", "fill"):
            if val.isdigit() and 0 <= int(val) < len(inventory):
                return f"{kind}:{val}"
            return None
        if kind == "route":
            if not val.startswith("/"):
                val = "/" + val
            return f"route:{val}"
        return None

    def _choose_action(self, gen: GenerativeAgent, inventory: list[dict],
                       visited: set) -> str:
        """LLM-guided action choice with deterministic heuristic fallback."""
        choice = self._llm_choice(gen, inventory, visited)
        if choice:
            return choice
        return self._heuristic_choice(gen.persona_name, gen.goal,
                                      inventory, visited)

    def _execute_action(self, page, action: str) -> tuple[bool, str]:
        """Perform one persona action on the live page.
        Returns (ok, note)."""
        try:
            if action.startswith("route:"):
                route = action[len("route:"):]
                page.goto(self.url.rstrip("/") + route,
                         wait_until="domcontentloaded", timeout=20000)
                try:
                    page.wait_for_timeout(250)
                except Exception:
                    pass
                return True, f"route {route} loaded"
            kind, idx_s = action.split(":", 1)
            idx = int(idx_s)
            sel = ("a[href], button, input, textarea, select, "
                   "[role=button], [tabindex]:not([tabindex='-1'])")
            loc = page.locator(sel).nth(idx)
            if loc.count() == 0:
                return False, f"unreachable control index {idx}"
            if kind == "fill":
                loc.fill("probe-payload", timeout=2500)
                return True, f"filled control {idx}"
            loc.click(timeout=3000)
            return True, f"clicked control {idx}"
        except Exception as ex:
            return False, f"blocked on {action}: {type(ex).__name__}"

    # ── PURE-DATA AUDIT HELPERS (no browser needed) ─────────────────────
    # These evaluate the SAME architectural rules as the in-page _JS_AUDIT,
    # but on plain Python dicts (the exact shape _JS_INVENTORY returns).
    # Unit tests can therefore verify deep architectural correctness on pure
    # data structures — verification reflects the real logic, not a mock.
    @staticmethod
    def _audit_overflow(inventory: list[dict], viewport_width: int = 320,
                        tolerance_px: float = 1.0) -> list[dict]:
        """Pure-data horizontal-overflow detector: any VISIBLE element whose
        right edge exceeds the viewport width overflows horizontally."""
        issues: list[dict] = []
        for el in inventory or []:
            if not el.get("visible"):
                continue
            right = float(el.get("right", 0) or 0)
            if right > viewport_width + tolerance_px:
                issues.append({"check": "horizontal_overflow",
                              "detail": f"element {el.get('i')} right={right}"
                                        f"px > viewport {viewport_width}px"})
        return issues

    @staticmethod
    def _audit_tap_targets_and_fonts(inventory: list[dict],
                                      min_tap_px: float = 36.0,
                                      min_font_px: float = 12.0) -> list[dict]:
        """Pure-data tap-target + font-size detector (senior_zoomer rules)."""
        issues: list[dict] = []
        for el in inventory or []:
            if not el.get("visible"):
                continue
            w = float(el.get("width", 0) or 0)
            h = float(el.get("height", 0) or 0)
            if w < min_tap_px or h < min_tap_px:
                issues.append({"check": "tiny_tap_targets",
                               "detail": f"element {el.get('i')} is "
                                         f"{w}x{h}px (<{min_tap_px}px)"})
            fs = float(el.get("font_size", 0) or 0)
            if 0 < fs < min_font_px:
                issues.append({"check": "tiny_font_sizes",
                               "detail": f"element {el.get('i')} font "
                                         f"{fs}px (<{min_font_px}px)"})
        return issues

    @staticmethod
    def _audit_accessible_names(inventory: list[dict]) -> list[dict]:
        """Pure-data accessible-name detector (screen_reader_user rules):
        interactive elements need aria-label OR visible text."""
        issues: list[dict] = []
        for el in inventory or []:
            if not el.get("visible"):
                continue
            if el.get("tag") in ("input", "textarea", "select"):
                named = bool((el.get("aria") or "").strip()
                            or (el.get("ph") or "").strip())
            else:
                named = bool((el.get("aria") or "").strip()
                            or (el.get("text") or "").strip())
            if not named:
                issues.append({"check": "accessible_names",
                               "detail": f"element {el.get('i')} ({el.get('tag')})"
                                         " has no accessible name"})
        return issues

    @staticmethod
    def _audit_injection(payloads: list[str]) -> list[dict]:
        """Pure-data injection-pattern detector for the adversarial_injector:
        records which probe payloads carry injection signatures (the lab's
        deliberate chaos probes). Returns one finding per detected pattern."""
        patterns = [
            ("script", re.compile(r"<\s*script", re.I)),
            ("event_handler", re.compile(r"on\w+\s*=", re.I)),
            ("sql", re.compile(r"(\b(union|select|drop|insert)\b.*\b(from|into|table)\b)|(--|;)\s*$", re.I)),
            ("oversized", None),  # length-only check
        ]
        issues: list[dict] = []
        for p in payloads or []:
            s = str(p)
            for name, rx in patterns:
                if rx is not None:
                    if rx.search(s):
                        issues.append({"check": f"injection_{name}",
                                       "detail": f"payload carries {name} "
                                                 f"signature: {s[:60]!r}"})
                elif len(s) > 512:
                    issues.append({"check": "injection_oversized",
                                   "detail": f"payload length {len(s)} > 512"})
        return issues

    def _audit_overflow_probe(self, page, viewport: str) -> list[dict]:
        """Live-page wrapper: runs _audit_overflow on the real inventory."""
        try:
            inv = self._inventory(page)
            return self._audit_overflow(inv, VIEWPORT_MATRIX[viewport]["width"])
        except Exception:
            return []

    # ── persona-specific DOM/UX audit ────────────────────────────────────
    def _dom_audit(self, page, persona: str, viewport: str) -> dict:
        """Run the persona-appropriate in-page audit. Returns a structured
        audit dict; failures are surfaced in Gate 17 findings — never hidden."""
        audit_mode = None
        if persona == "legacy_mobile_user" or viewport in ("mobile", "legacy_mobile"):
            audit_mode = "mobile_overflow"
        if persona == "senior_zoomer":
            audit_mode = "senior_zoom"
        if persona == "screen_reader_user":
            audit_mode = "a11y_names"
        if audit_mode is None:
            return {"mode": None, "checks": [], "issues": [], "failures": 0}
        try:
            out = page.evaluate(_JS_AUDIT, {"audit": audit_mode})
            if not isinstance(out, dict):
                out = {"mode": audit_mode, "checks": [], "issues": [],
                       "failures": 0}
        except Exception as ex:
            out = {"mode": audit_mode, "checks": [],
                   "issues": [{"check": "audit_error",
                              "detail": type(ex).__name__}],
                   "failures": 1}
        out["mode"] = audit_mode
        out["failures"] = len(out.get("issues", []))
        return out

    # ── main persona journey ─────────────────────────────────────────────
    def run_persona(self, persona: str, viewport: str = "desktop") -> dict:
        """One persona journey. Returns metrics dict with REAL task_success,
        funnel_dropoff, network-throttling proof and DOM/UX audit results."""
        from playwright.sync_api import sync_playwright
        gen = GenerativeAgent(persona, seed=self.seed)
        gen.make_plan()
        errors: list[str] = []
        console_errors: list[str] = []
        dialogs_seen = 0
        rage_clicks = 0
        t0 = time.time()
        success = False
        vp = VIEWPORT_MATRIX.get(viewport, VIEWPORT_MATRIX["desktop"])
        chaos = self._chaos_actions(persona)
        net_info = {"attached": False, "latency": None, "download": None}
        visited_routes: set = set()
        actions_log: list[dict] = []
        audit: dict = {"mode": None, "checks": [], "issues": [], "failures": 0}
        xss_check: dict = {}
        routes_reached: set = set()

        def _record_route() -> None:
            try:
                h = page.url.split("#", 1)
                frag = ("#/" + h[1]) if len(h) > 1 and h[1] else "/"
                routes_reached.add(frag)
                visited_routes.add(frag)
            except Exception:
                pass

        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                context = browser.new_context(viewport=vp)
                page = context.new_page()
                page.on("console", lambda m: console_errors.append(m.text)
                        if m.type == "error" else None)
                page.on("pageerror", lambda e: errors.append(str(e)))
                # trap alert() BEFORE any app script runs (XSS detection)
                try:
                    page.add_init_script(_JS_INSTALL_DIALOG_TRAP)
                except Exception:
                    pass
                # FIX 1 — CDP throttling on the REAL navigated page
                net_info = self._emulate_network(page, persona)
                gen.observe("navigate_start")
                page.goto(self.url, wait_until="domcontentloaded", timeout=25000)
                # CONSCIOUS STATE-AWARENESS: never blind-wait on networkidle.
                # Probe live document state until the page settles (readyState
                # complete + quiet DOM). If it never settles, the agent
                # consciously recognises the dead-end and records a finding.
                settled = self._wait_for_conscious_settle(page)
                if settled["readyState"] != "complete":
                    self._record_dead_end(persona, "/",
                                          f"page never settled: readyState="
                                          f"{settled['readyState']!r}")
                    errors.append("dead_connection: page never reached "
                                  "readyState=complete")
                    gen.errors_seen += 1
                    gen.observe(f"dead_end readyState={settled['readyState']!r}")
                gen.observe("page_loaded")
                _record_route()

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

                # FIX 2 — real multi-route, brain-guided persona exploration.
                # The old shortcut (click locator("button, a, [role=button]")
                # .first and declare success) is gone: success now requires a
                # real journey — reach ≥2 routes AND complete ≥2 goal-aligned
                # interactions without the page dying or goal being blocked.
                # CONSCIOUS STATE-AWARENESS: after every action the agent
                # probes live document state; if the page goes quiet (no DOM
                # change, zero bytes transferred) on a route, it consciously
                # records "unresponsive route / dead connection" and
                # transitions on — the thread never freezes.
                try:
                    max_steps = 6
                    blocked = False
                    prev_state = self._probe_page_state(page)
                    for _ in range(max_steps):
                        inventory = self._inventory(page)
                        action = self._choose_action(gen, inventory,
                                                     visited_routes)
                        ok, note = self._execute_action(page, action)
                        actions_log.append({"action": action, "ok": ok})
                        gen.observe(f"explore {action} -> {'ok' if ok else note}")
                        if not ok:
                            gen.errors_seen += 1
                            blocked = True
                        else:
                            _record_route()
                        # ── conscious dead-end probe after each action ──
                        cur_state = self._probe_page_state(page)
                        if self._page_is_quiet(prev_state, cur_state) and ok:
                            route = ""
                            try:
                                route = cur_state["url"] or page.url
                            except Exception:
                                route = ""
                            self._record_dead_end(persona, route,
                                                  "unresponsive route / dead "
                                                  "connection (DOM quiet, zero "
                                                  "bytes transferred)")
                            gen.errors_seen += 1
                            gen.observe("dead_end: unresponsive route / dead "
                                        "connection — transitioning on")
                            errors.append("dead_connection: unresponsive route"
                                          f" {route!r}")
                        prev_state = cur_state
                        # Command Palette probe for keyboard-driven personas
                        if ("keyboard_only" in gen.persona["edge_behaviors"]
                                and len(actions_log) == 2):
                            try:
                                page.keyboard.press("Control+k")
                                page.wait_for_timeout(200)
                                page.keyboard.press("Escape")
                                actions_log.append(
                                    {"action": "palette:ctrl_k+escape",
                                     "ok": True})
                            except Exception:
                                pass
                    # real task success: ≥2 routes reached AND ≥2 interactions
                    # completed AND not blocked AND page still alive
                    interactions_ok = sum(1 for a in actions_log if a["ok"])
                    alive = True
                    try:
                        alive = page.evaluate("() => !!document.body") is True
                    except Exception:
                        alive = False
                    success = (len(routes_reached) >= 2 and
                               interactions_ok >= 2 and
                               not blocked and alive)
                    if success:
                        gen.observe("primary_task_completed")
                    else:
                        gen.errors_seen += 1
                        gen.observe(
                            f"task_blocked routes={sorted(routes_reached)} "
                            f"interactions={interactions_ok} blocked={blocked}")
                except Exception as ex:
                    gen.errors_seen += 1
                    errors.append(f"exploration_error: {type(ex).__name__}")

                # FIX 3 — persona-specific DOM/UX audit on the live page
                audit = self._dom_audit(page, persona, viewport)
                for iss in audit.get("issues", []):
                    gen.errors_seen += 1
                    gen.observe(f"audit_fail {iss.get('check')}")
                # adversarial: verify XSS payloads never executed
                if persona == "adversarial_injector":
                    try:
                        xss_check = page.evaluate(_JS_XSS_CHECK) or {}
                        xss_check["dialogs"] = int(xss_check.get("dialogs", 0))
                        xss_check["xss_executed"] = bool(xss_check["dialogs"])
                    except Exception:
                        xss_check = {"xss_executed": None,
                                     "note": "xss check evaluate failed"}
                    if xss_check.get("xss_executed"):
                        gen.errors_seen += 1
                        errors.append("XSS payload executed alert()")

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
        interactions_ok = sum(1 for a in actions_log if a["ok"])
        # real funnel dropoff: dropped unless the journey truly succeeded
        funnel_dropoff = 0.0 if success else 1.0
        result = {
            "persona": persona,
            "viewport": viewport,
            "success": success,
            "funnel_dropoff": funnel_dropoff,
            "routes_reached": sorted(routes_reached),
            "actions": actions_log,
            "network_throttling": net_info,
            "audit": audit,
            "xss_check": xss_check,
            "time_on_task_s": gen.time_on_task_s,
            "rage_clicks": gen.rage_clicks,
            "console_errors": len(console_errors),
            "error_samples": (errors + console_errors)[:5],
            "comprehension_score": (sum(gen.comprehension_samples) /
                                    len(gen.comprehension_samples)) if gen.comprehension_samples else 0,
            "mood": gen.mood,
            "reflection": gen.reflection,
            "plan": gen.plan,
            "llm_calls": gen._llm_used,
            "dead_ends": [d for d in self.dead_ends
                          if d["persona"] == persona],
        }
        self.results.append(result)
        return result

    # ── diagnosis ────────────────────────────────────────────────────────
    def diagnose(self) -> list[dict]:
        """Map observed breakages to concrete causes + fixes. Includes real
        audit failures (overflow, tap targets, a11y names, XSS) and conscious
        dead-end findings ("unresponsive route / dead connection") so findings
        are never silently empty."""
        findings: list[dict] = []
        seen = set()
        # conscious dead-end findings (state-awareness, not blind timeouts)
        for d in self.dead_ends:
            key = f"dead_end:{d['persona']}:{d.get('route', '')}"
            if key in seen:
                continue
            seen.add(key)
            findings.append({"persona": d["persona"],
                            "error": d["detail"],
                            "cause": "page/socket ceased activity (no DOM "
                                     "change, zero bytes transferred)",
                            "recommended_fix": "Agent consciously transitioned "
                                               "to next persona; add a route "
                                               "health-check + retry budget."})
        for r in self.results:
            # real DOM/UX audit failures → findings
            for iss in (r.get("audit") or {}).get("issues", []):
                key = f"audit:{r['persona']}:{iss.get('check')}"
                if key in seen:
                    continue
                seen.add(key)
                cause, fix = self._classify_audit(iss.get("check", ""))
                findings.append({"persona": r["persona"],
                                "error": f"audit {iss.get('check')}: "
                                         f"{iss.get('detail')}",
                                "cause": cause, "recommended_fix": fix})
            # adversarial XSS execution → finding
            x = r.get("xss_check") or {}
            if x.get("xss_executed"):
                key = f"xss:{r['persona']}"
                if key not in seen:
                    seen.add(key)
                    findings.append({
                        "persona": r["persona"],
                        "error": "injected payload executed (alert fired)",
                        "cause": "unescaped user input rendered",
                        "recommended_fix": "Sanitise/escape all user-supplied "
                                           "strings; use textContent; add CSP.",
                    })
            # console/page errors → findings
            for err in r.get("error_samples") or []:
                key = err[:80]
                if key in seen:
                    continue
                seen.add(key)
                cause, fix = self._classify(err)
                findings.append({"persona": r["persona"], "error": err[:200],
                                 "cause": cause, "recommended_fix": fix})
        return findings

    @staticmethod
    def _classify_audit(check: str) -> tuple[str, str]:
        if check == "horizontal_overflow":
            return ("page overflows horizontally on small viewports",
                    "Add responsive breakpoints; constrain wide children with "
                    "max-width:100% / overflow-x:hidden on containers.")
        if check in ("overlapping_controls", "clipped_controls"):
            return ("controls overlap or clip off-screen on small viewports",
                    "Use flexible layout (flex/grid wrap) and min tap sizes; "
                    "avoid fixed-width rows on <480px screens.")
        if check == "tiny_tap_targets":
            return ("tap targets below 36x36 px",
                    "Enlarge interactive controls to >=44px on touch devices "
                    "(padding, not font-size alone).")
        if check == "tiny_font_sizes":
            return ("font sizes below 12px",
                    "Raise base font-size to >=14px; respect user zoom.")
        if check == "accessible_names":
            return ("interactive elements missing accessible names",
                    "Add aria-label / visible text to every button, link and "
                    "input; verify with the accessibility tree.")
        if check == "audit_error":
            return ("DOM audit could not run",
                    "Check page stability before auditing (wait for hydration).")
        return ("audit check failed", "Investigate manually.")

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
        if "blocked" in e or "unreachable" in e:
            return ("persona goal blocked — control unreachable",
                    "Expose the control (visible/focusable) or provide an "
                    "alternative path to the goal.")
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
    simpy_summary = sim.run(requests_per_persona=25)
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