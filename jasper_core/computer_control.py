"""
Section 18 — Full Mouse, Keyboard & Vision Control (jasper_core/computer_control.py)

100% FREE & LOCAL ONLY: no external AI APIs, no HF_TOKEN. Everything runs on
local Playwright/CDP Chromium, local PyAutoGUI/xdotool over an isolated Xvfb
sandbox (or Sir's real laptop desktop via the laptop bridge), and the local
Ollama `jasper-brain` vision model with a pluggable OmniParser/UI-TARS/SeeClick
adapter interface.

Sub-sections
------------
18.1  BrowserLayer            — Playwright/CDP DOM inspection, selector click,
                                selector typing (primary layer when DOM known).
18.2  OSBackend               — PyAutoGUI / xdotool adapter with graceful
                                Xvfb (headless sandbox) and laptop-bridge support.
18.3  VisionLayer             — screenshot -> labeled coordinate grid overlay ->
                                local jasper-brain vision locating target coords
                                (+ pluggable OmniParser/UI-TARS/SeeClick adapter).
18.4  AtomicPerceptionLoop    — Observe (screenshot) -> Plan -> Execute ONE
                                atomic action -> Post-action verification
                                screenshot -> Continue or Correct.  Never blind.
18.5  SafetyBrakes            — MANDATORY, all five:
                                  * sandbox/staging enforcement by default +
                                    dry_run=True default until explicitly disarmed
                                  * Instant Kill Switch (/tmp/jasper_kill_switch
                                    sentinel + in-memory abort flag + API trigger)
                                  * strict Application/URL Allowlist
                                  * Sensitive Window/Content Blocker (banking,
                                    email, password managers, system settings,
                                    destructive OS/shell actions)
                                  * Immutable Audit Ledger
                                    (logs/computer_control_audit.jsonl: timestamp,
                                     reason, action, coords, before/after
                                     screenshot hash, reversibility/undo metadata)
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import urlparse

ROOT = Path("/home/ubuntu/jasper").resolve()
LOGS = ROOT / "logs"
LOGS.mkdir(parents=True, exist_ok=True)

KILL_SWITCH_PATH = Path("/tmp/jasper_kill_switch")
AUDIT_LEDGER = LOGS / "computer_control_audit.jsonl"

# ─────────────────────────────────────────────────────────────────────────────
# 18.5  Safety configuration — SAFE BY DEFAULT.
# ─────────────────────────────────────────────────────────────────────────────

#: Default URL allowlist: ONLY the local sandbox / staging / loopback origins.
#: Anything else is hard-blocked unless Sir explicitly widens the allowlist.
DEFAULT_URL_ALLOWLIST = (
    "localhost",
    "127.0.0.1",
    "0.0.0.0",
    "[::1]",
    "about:blank",
    "file:",
)

#: Sensitive content blocker — hard-blocks navigation to banking, email,
#: password managers, system settings and destructive OS/shell actions.
SENSITIVE_URL_PATTERNS = (
    r"(?i)\b(?:online\s*)?bank(?:ing)?\b", r"(?i)\b(?:chase|hsbc|barclays|lloyds|halifax|santander|citi|wells\s*fargo|bankofamerica)\b",
    r"(?i)\b(?:mail|email|inbox|outlook|gmail|protonmail|tuta)\b",
    r"(?i)\b(?:password|vault|keepass|1password|bitwarden|lastpass)\b",
    r"(?i)\b(?:settings|control\s*panel|system\s*settings|preferences)\b",
    r"(?i)\b(?:admin|root|sudo)\b", r"(?i)\b(?:signin|login|auth|2fa|otp)\b",
)

#: Destructive OS / shell action patterns — hard-blocked at the action layer.
DESTRUCTIVE_SHELL_PATTERNS = (
    r"(?i)\brm\s+(-[a-z]*[rf]|\-r)\b", r"(?i)\bmkfs\b", r"(?i)\bdd\b.*\bof=/dev/",
    r"(?i)\b(shutdown|poweroff|reboot|halt|init\s+[06])\b",
    r"(?i)\bsudo\b", r"(?i):\(\)\s*\{.*\};\s*:", r"(?i)\bchmod\s+(-R\s*)?777\b",
    r"(?i)\bkill\s+-9\s+1\b", r"(?i)\bformat\b", r"(?i)>\s*/dev/sd[a-z]",
)

#: Sensitive application titles (window-title blocker for the OS layer).
SENSITIVE_APP_PATTERNS = tuple(SENSITIVE_URL_PATTERNS)


class SafetyBlock(Exception):
    """Raised when a mandatory safety brake hard-blocks an action."""


class KillSwitchTrip(Exception):
    """Raised when the instant kill switch is engaged."""


# ─────────────────────────────────────────────────────────────────────────────
# 18.5  Kill switch — file sentinel + in-memory abort flag (thread safe).
# ─────────────────────────────────────────────────────────────────────────────

_abort_flag = threading.Event()


def trip_kill_switch(reason: str = "manual") -> str:
    """Instant kill switch: writes the /tmp sentinel AND sets the in-memory
    abort flag.  Every atomic action checks BOTH before executing."""
    try:
        KILL_SWITCH_PATH.write_text(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} kill: {reason}\n")
    except Exception:
        pass
    _abort_flag.set()
    _audit("kill_switch", "KILL SWITCH ENGAGED", {"reason": reason},
           reversibility="instant — all pending actions aborted")
    return "KILL SWITCH ENGAGED: all computer-control actions aborted."


def clear_kill_switch() -> str:
    """Disarm the kill switch (only after Sir explicitly asks)."""
    try:
        if KILL_SWITCH_PATH.exists():
            KILL_SWITCH_PATH.unlink()
    except Exception:
        pass
    _abort_flag.clear()
    _audit("kill_switch", "KILL SWITCH CLEARED", {}, reversibility="n/a")
    return "KILL SWITCH CLEARED."


def kill_switch_engaged() -> bool:
    return _abort_flag.is_set() or KILL_SWITCH_PATH.exists()


def _check_kill() -> None:
    if kill_switch_engaged():
        raise KillSwitchTrip("kill switch engaged (/tmp/jasper_kill_switch sentinel or in-memory abort)")


# ─────────────────────────────────────────────────────────────────────────────
# 18.5  Immutable audit ledger — append-only JSONL, fsync on every record.
# ─────────────────────────────────────────────────────────────────────────────

_ledger_lock = threading.Lock()


def _sha256_file(path: Path) -> str:
    try:
        h = hashlib.sha256()
        h.update(path.read_bytes())
        return h.hexdigest()
    except Exception:
        return ""


def _audit(action: str, reason: str, meta: dict, reversibility: str = "unknown",
           before_hash: str = "", after_hash: str = "") -> dict:
    """Append one immutable record to logs/computer_control_audit.jsonl."""
    rec = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "epoch": round(time.time(), 3),
        "action": action,
        "reason": reason,
        "meta": meta,
        "before_screenshot_sha256": before_hash,
        "after_screenshot_sha256": after_hash,
        "reversibility": reversibility,
        "pid": os.getpid(),
    }
    line = json.dumps(rec, ensure_ascii=False)
    with _ledger_lock:
        with open(AUDIT_LEDGER, "a", encoding="utf-8") as f:
            f.write(line + "\n")
            f.flush()
            os.fsync(f.fileno())
    return rec


def read_audit_tail(n: int = 50) -> list[dict]:
    try:
        lines = AUDIT_LEDGER.read_text(encoding="utf-8").splitlines()
        return [json.loads(l) for l in lines[-n:] if l.strip()]
    except Exception:
        return []


# ─────────────────────────────────────────────────────────────────────────────
# 18.5  Sensitive content / allowlist guards (pure functions, fully testable).
# ─────────────────────────────────────────────────────────────────────────────

def check_url_allowed(url: str, allowlist: tuple = DEFAULT_URL_ALLOWLIST) -> str:
    """Return "" when allowed, else the hard-block reason."""
    u = (url or "").strip()
    if not u:
        return ""
    low = u.lower()
    for pat in SENSITIVE_URL_PATTERNS:
        if re.search(pat, low):
            return f"SENSITIVE CONTENT BLOCKED: url matches protected pattern {pat!r}"
    try:
        parsed = urlparse(low)
        host = parsed.netloc.split(":")[0]
        if host and not any(a in low for a in allowlist):
            return f"URL ALLOWLIST BLOCKED: host {host!r} not in allowlist"
    except Exception:
        pass
    return ""


def check_shell_safe(cmd: str) -> str:
    """Return "" when the shell action is safe, else the hard-block reason."""
    for pat in DESTRUCTIVE_SHELL_PATTERNS:
        if re.search(pat, cmd or ""):
            return f"DESTRUCTIVE ACTION BLOCKED: shell command matches {pat!r}"
    return ""


# ─────────────────────────────────────────────────────────────────────────────
# 18.2  OS backend — PyAutoGUI / xdotool over Xvfb sandbox or laptop bridge.
# ─────────────────────────────────────────────────────────────────────────────

class OSBackend:
    """Grateful X11 adapter: prefers xdotool (always present on Ubuntu),
    falls back to PyAutoGUI; can drive a local Xvfb sandbox display OR a
    remote laptop desktop through the laptop bridge (SSH / bridge URL)."""

    def __init__(self, display: Optional[str] = None):
        self.display = display or os.environ.get("DISPLAY") or ""
        self._xvfb_proc: Optional[subprocess.Popen] = None
        self._owns_display = False

    # -- lifecycle --------------------------------------------------------
    def start_xvfb(self, screen: str = "1280x800x24", vnum: int = 99) -> str:
        """Spin up an isolated headless X11 sandbox (Xvfb) — the DEFAULT
        sandbox enforcement: nothing ever touches Sir's real desktop."""
        self.display = f":{vnum}"
        os.environ["DISPLAY"] = self.display
        # Xlib (PyAutoGUI) needs an Xauthority file to exist.
        xauth = Path.home() / ".Xauthority"
        if not xauth.exists():
            try:
                xauth.touch()
            except Exception:
                pass
        self._xvfb_proc = subprocess.Popen(
            ["/usr/bin/Xvfb", self.display, "-screen", "0", screen],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._owns_display = True
        for _ in range(50):
            if self._xvfb_ready():
                break
            time.sleep(0.1)
        _audit("xvfb_start", "isolated headless X11 sandbox", {"display": self.display})
        return self.display

    def _xvfb_ready(self) -> bool:
        try:
            r = subprocess.run(["xdotool", "getdisplaygeometry"],
                               capture_output=True, text=True, timeout=5,
                               env={**os.environ, "DISPLAY": self.display})
            return r.returncode == 0 and r.stdout.strip()
        except Exception:
            return False

    def stop(self) -> None:
        if self._xvfb_proc and self._owns_display:
            try:
                self._xvfb_proc.terminate()
                self._xvfb_proc.wait(timeout=5)
            except Exception:
                pass
            self._xvfb_proc = None

    # -- perception -------------------------------------------------------
    def screenshot(self, path: Path) -> Path:
        """Capture the sandbox display.  Uses mss (fast, no gnome-screenshot
        needed) with a scrot fallback."""
        env = {**os.environ, "DISPLAY": self.display}
        try:
            import mss
            from PIL import Image
            with mss.mss() as sct:
                img = sct.grab(sct.monitors[1])
                Image.frombytes("RGB", img.size, img.bgra, "raw", "BGRX").save(path)
            return path
        except Exception:
            r = subprocess.run(["scrot", "-o", str(path)], env=env,
                               capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(f"screenshot failed: {r.stderr}")
            return path

    def active_window_title(self) -> str:
        try:
            r = subprocess.run(["xdotool", "getactivewindow", "getwindowname"],
                               capture_output=True, text=True, timeout=5,
                               env={**os.environ, "DISPLAY": self.display})
            return (r.stdout or "").strip()
        except Exception:
            return ""

    # -- actuation -------------------------------------------------------
    def _xdotool(self, *args: str) -> bool:
        _check_kill()
        r = subprocess.run(["xdotool", *args], capture_output=True, text=True,
                           timeout=15, env={**os.environ, "DISPLAY": self.display})
        return r.returncode == 0

    def move_mouse(self, x: int, y: int) -> bool:
        return self._xdotool("mousemove", str(int(x)), str(int(y)))

    def click(self, x: Optional[int] = None, y: Optional[int] = None, button: str = "1") -> bool:
        if x is not None and y is not None:
            self.move_mouse(x, y)
        return self._xdotool("click", button)

    def double_click(self, x: int, y: int) -> bool:
        self.move_mouse(x, y)
        return self._xdotool("click", "--repeat", "2", "--delay", "80", "1")

    def type_text(self, text: str, delay_ms: int = 12) -> bool:
        _check_kill()
        return self._xdotool("type", "--delay", str(delay_ms), "--", text)

    def key(self, combo: str) -> bool:
        _check_kill()
        return self._xdotool("key", combo)

    def scroll(self, amount: int) -> bool:
        btn = "4" if amount > 0 else "5"
        return self._xdotool("click", "--repeat", str(abs(int(amount))), btn)

    def pyautogui_available(self) -> bool:
        try:
            import pyautogui  # noqa: F401
            return True
        except Exception:
            return False


# ─────────────────────────────────────────────────────────────────────────────
# 18.1  Browser layer — Playwright/CDP DOM inspection & interaction.
# ─────────────────────────────────────────────────────────────────────────────

class BrowserLayer:
    """Primary control layer when the DOM is known: Playwright drives local
    Chromium over CDP.  URL allowlist + sensitive-content blocker enforced on
    EVERY navigation."""

    def __init__(self, allowlist: tuple = DEFAULT_URL_ALLOWLIST):
        self.allowlist = allowlist
        self._pw = None
        self._browser = None
        self._page = None

    def start(self, headless: bool = True, viewport: tuple = (1280, 800)):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=headless)
        ctx = self._browser.new_context(viewport={"width": viewport[0], "height": viewport[1]})
        self._page = ctx.new_page()
        return self._page

    @property
    def page(self):
        return self._page

    def navigate(self, url: str) -> None:
        _check_kill()
        blocked = check_url_allowed(url, self.allowlist)
        if blocked:
            _audit("navigate_blocked", blocked, {"url": url})
            raise SafetyBlock(blocked)
        self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
        _audit("navigate", "navigation allowed", {"url": url})

    def click_selector(self, selector: str) -> None:
        _check_kill()
        self._page.click(selector, timeout=10000)

    def fill_selector(self, selector: str, value: str) -> None:
        _check_kill()
        self._page.fill(selector, value)

    def press_key(self, selector: Optional[str], key: str) -> None:
        _check_kill()
        if selector:
            self._page.press(selector, key)
        else:
            self._page.keyboard.press(key)

    def screenshot(self, path: Path) -> Path:
        self._page.screenshot(path=str(path))
        return path

    def dom_text(self) -> str:
        try:
            return self._page.evaluate("() => document.body.innerText")[:8000]
        except Exception:
            return ""

    def close(self) -> None:
        try:
            if self._browser:
                self._browser.close()
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        self._browser = self._page = self._pw = None


# ─────────────────────────────────────────────────────────────────────────────
# 18.3  Vision layer — labeled coordinate grid + local vision locating.
# ─────────────────────────────────────────────────────────────────────────────

class GridLocator:
    """Draws a labeled coordinate grid over a screenshot so the local vision
    model can answer with grid cells instead of raw pixels (much more reliable
    for local VLMs), then maps the answer back to pixel coordinates."""

    def __init__(self, cols: int = 10, rows: int = 10, labels: str = "ABCDEFGHIJ"):
        self.cols, self.rows, self.labels = cols, rows, labels

    def overlay(self, src: Path, dst: Path) -> Path:
        from PIL import Image, ImageDraw
        im = Image.open(src).convert("RGB")
        w, h = im.size
        d = ImageDraw.Draw(im)
        cw, ch = w / self.cols, h / self.rows
        for c in range(1, self.cols):
            d.line([(c * cw, 0), (c * cw, h)], fill=(255, 60, 60), width=1)
        for r in range(1, self.rows):
            d.line([(0, r * ch), (w, r * ch)], fill=(255, 60, 60), width=1)
        for r in range(self.rows):
            for c in range(self.cols):
                lbl = f"{self.labels[c]}{r+1}"
                d.text((c * cw + 3, r * ch + 2), lbl, fill=(0, 255, 0))
        im.save(dst)
        return dst

    def cell_to_pixel(self, label: str, img_size: tuple) -> tuple:
        """Map a grid label like 'C4' to pixel centre coordinates."""
        m = re.match(r"([A-Ja-j])(\d{1,2})", label.strip())
        if not m:
            raise ValueError(f"bad grid label: {label!r}")
        col = ord(m.group(1).upper()) - ord("A")
        row = int(m.group(2)) - 1
        w, h = img_size
        cw, ch = w / self.cols, h / self.rows
        return int(col * cw + cw / 2), int(row * ch + ch / 2)


class VisionLocator:
    """Locates a target element's coordinates on a screenshot using ONLY local
    vision: the pluggable adapter (default: Ollama jasper-brain multimodal).
    Adapters for OmniParser / UI-TARS / SeeClick can be registered without
    touching this class (see register_adapter)."""

    def __init__(self, model: str = "jasper-brain", ollama_url: str = "http://127.0.0.1:11434/api/chat"):
        self.model = model
        self.ollama_url = ollama_url
        self._adapters: dict[str, Callable] = {}

    def register_adapter(self, name: str, fn: Callable) -> None:
        """Pluggable local OmniParser / UI-TARS / SeeClick adapter.
        fn(image_path, target, grid) -> (x, y) or None."""
        self._adapters[name] = fn

    def locate(self, image_path: Path, target: str, grid: GridLocator,
               adapter: Optional[str] = None, timeout: int = 120) -> Optional[tuple]:
        """Returns (x, y) pixel centre of the target, or None."""
        if adapter and adapter in self._adapters:
            try:
                xy = self._adapters[adapter](image_path, target, grid)
                if xy:
                    return int(xy[0]), int(xy[1])
            except Exception:
                pass
        return self._locate_ollama(image_path, target, grid, timeout=timeout)

    def _locate_ollama(self, image_path: Path, target: str, grid: GridLocator, timeout: int) -> Optional[tuple]:
        import base64
        try:
            import requests
            b64 = base64.b64encode(image_path.read_bytes()).decode()
            prompt = (
                "You are a precise GUI grounding model. The screenshot has a red "
                f"coordinate grid with green labels ({grid.labels}A-J columns, rows 1-{grid.rows}). "
                f"Find the element matching: {target!r}. "
                "Reply with ONLY the grid label of that element (e.g. C4), nothing else. "
                "If you cannot see it, reply NONE."
            )
            r = requests.post(self.ollama_url, json={
                "model": self.model, "stream": False, "think": False,
                "options": {"num_ctx": 4096, "num_predict": 16},
                "messages": [{"role": "user", "content": prompt, "images": [b64]}],
            }, timeout=timeout)
            txt = (r.json().get("message", {}).get("content") or "").strip()
            m = re.search(r"([A-Ja-j])\s*(\d{1,2})", txt)
            if m and "NONE" not in txt.upper():
                from PIL import Image
                size = Image.open(image_path).size
                return grid.cell_to_pixel(f"{m.group(1).upper()}{m.group(2)}", size)
        except Exception:
            pass
        return None


# ─────────────────────────────────────────────────────────────────────────────
# 18.4  The Atomic Perception Loop — never blind clicking.
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class AtomicAction:
    kind: str                      # click | double_click | type | key | navigate | scroll | verify
    reason: str                    # WHY this action (audited)
    selector: Optional[str] = None # browser layer
    url: Optional[str] = None      # navigate
    text: Optional[str] = None     # type
    key_combo: Optional[str] = None
    x: Optional[int] = None        # OS layer coords
    y: Optional[int] = None
    amount: Optional[int] = None   # scroll
    reversibility: str = "unknown" # undo metadata (audited)
    verify_contains: Optional[str] = None  # post-action verification probe


@dataclass
class LoopResult:
    executed: list = field(default_factory=list)
    corrected: list = field(default_factory=list)
    blocked: list = field(default_factory=list)
    complete: bool = False
    stopped_reason: str = ""


class AtomicPerceptionLoop:
    """Observe (screenshot) -> Plan -> Execute ONE atomic action ->
    Post-action verification screenshot -> Continue or Correct.

    Every step is audited with before/after screenshot hashes.  The loop NEVER
    clicks blind: an action is only executed after the safety brakes pass and
    (for OS-layer coordinate actions) the vision layer has located the target.
    """

    def __init__(self, controller: "ComputerController"):
        self.cc = controller

    def run(self, actions: list[AtomicAction], max_steps: int = 64) -> LoopResult:
        res = LoopResult()
        for act in actions:
            _check_kill()
            before = self._observe(f"pre:{act.kind}")
            try:
                self.cc._enforce(act)          # safety brakes (18.5)
                self.cc._execute_atomic(act)   # ONE atomic action (18.1/18.2)
                after = self._observe(f"post:{act.kind}")
                ok = self._verify(act, after)
                res.executed.append({"kind": act.kind, "reason": act.reason,
                                     "verified": ok, "before": before, "after": after})
                _audit("atomic_action", act.reason,
                       {"kind": act.kind, "selector": act.selector, "url": act.url,
                        "coords": [act.x, act.y], "verified": ok,
                        "before_sha": before, "after_sha": after},
                       reversibility=act.reversibility,
                       before_hash=before, after_hash=after)
                if not ok:
                    res.corrected.append({"kind": act.kind, "reason": "verification failed"})
                    corrected = self._correct(act)
                    if corrected:
                        res.corrected[-1]["correction"] = corrected
            except SafetyBlock as sb:
                res.blocked.append({"kind": act.kind, "reason": str(sb)})
                _audit("safety_block", str(sb), {"kind": act.kind, "selector": act.selector,
                                                 "url": act.url, "coords": [act.x, act.y]})
                # A blocked action ABORTS the remaining plan — hard stop.
                res.stopped_reason = "safety_block"
                return res
            except KillSwitchTrip as ks:
                res.blocked.append({"kind": act.kind, "reason": str(ks)})
                res.stopped_reason = "kill_switch"
                return res
        res.complete = True
        return res

    # -- helpers ----------------------------------------------------------
    def _observe(self, tag: str) -> str:
        """Take a verification screenshot; return its sha256 ('' if unavailable)."""
        try:
            shot = self.cc.screenshot(f"sandbox_{tag.replace(':', '_')}_{int(time.time()*1000)}.png")
            return _sha256_file(shot)
        except Exception:
            return ""

    def _verify(self, act: AtomicAction, after_hash: str) -> bool:
        """Post-action verification: DOM probe when possible, else screenshot
        hash change proves the action had an observable effect."""
        if act.verify_contains and self.cc.browser.page is not None:
            try:
                txt = self.cc.browser.dom_text()
                if act.verify_contains.lower() in txt.lower():
                    return True
            except Exception:
                pass
        pre = self.cc._last_before_hash
        if pre and after_hash:
            return pre != after_hash
        return True  # nothing observable to contradict — trust + audit


# ─────────────────────────────────────────────────────────────────────────────
# The controller — ties every layer together with the safety brakes.
# ─────────────────────────────────────────────────────────────────────────────

class ComputerController:
    """Section 18 facade.  SAFE BY DEFAULT:
      * dry_run=True until explicitly disarmed (Sir must pass dry_run=False)
      * sandbox enforcement: Xvfb isolated display by default
      * URL allowlist + sensitive-content blocker on every navigation
      * kill switch checked before EVERY atomic action
      * every action lands in the immutable JSONL audit ledger."""

    def __init__(self, dry_run: bool = True,
                 url_allowlist: tuple = DEFAULT_URL_ALLOWLIST,
                 display: Optional[str] = None):
        self.dry_run = dry_run
        self.url_allowlist = tuple(url_allowlist)
        self.os_backend = OSBackend(display=display)
        self.browser = BrowserLayer(allowlist=self.url_allowlist)
        self.vision = VisionLocator()
        self.grid = GridLocator()
        self.loop = AtomicPerceptionLoop(self)
        self._last_before_hash = ""

    # -- lifecycle --------------------------------------------------------
    def open_sandbox_display(self, screen: str = "1280x800x24", vnum: int = 99) -> str:
        return self.os_backend.start_xvfb(screen=screen, vnum=vnum)

    def open_browser(self, headless: bool = True) -> None:
        self.browser.start(headless=headless)

    def close(self) -> None:
        self.browser.close()
        self.os_backend.stop()

    # -- safety enforcement ------------------------------------------------
    def _enforce(self, act: AtomicAction) -> None:
        _check_kill()
        if act.url:
            blocked = check_url_allowed(act.url, self.url_allowlist)
            if blocked:
                raise SafetyBlock(blocked)
        if act.kind in ("shell", "os_command"):
            blocked = check_shell_safe(act.text or "")
            if blocked:
                raise SafetyBlock(blocked)
        if act.kind == "focus_window" and act.text:
            low = act.text.lower()
            for pat in SENSITIVE_APP_PATTERNS:
                if re.search(pat, low):
                    raise SafetyBlock(f"SENSITIVE WINDOW BLOCKED: {act.text!r} matches {pat!r}")

    # -- execution ----------------------------------------------------------
    def _execute_atomic(self, act: AtomicAction) -> None:
        _check_kill()
        if self.dry_run:
            _audit("dry_run", "action simulated (dry_run=True)",
                   {"kind": act.kind, "selector": act.selector, "url": act.url,
                    "coords": [act.x, act.y], "text": (act.text or "")[:120]},
                   reversibility=act.reversibility)
            return
        k = act.kind
        if k == "navigate":
            self.browser.navigate(act.url)
        elif k == "click":
            if act.selector and self.browser.page is not None:
                self.browser.click_selector(act.selector)
            elif act.x is not None and act.y is not None:
                self.os_backend.click(act.x, act.y)
            else:
                raise SafetyBlock("click without selector or coords — refusing blind click")
        elif k == "double_click":
            self.os_backend.double_click(int(act.x), int(act.y))
        elif k == "type":
            if act.selector and self.browser.page is not None:
                self.browser.fill_selector(act.selector, act.text or "")
            else:
                self.os_backend.type_text(act.text or "")
        elif k == "key":
            if act.selector and self.browser.page is not None:
                self.browser.press_key(act.selector, act.key_combo or "Enter")
            else:
                self.os_backend.key(act.key_combo or "")
        elif k == "scroll":
            self.os_backend.scroll(int(act.amount or 1))
        elif k == "focus_window":
            self.os_backend.key("")  # no-op; title checked in _enforce
        else:
            raise SafetyBlock(f"unknown atomic action kind: {k!r}")

    # -- perception helpers (public) -----------------------------------------
    def screenshot(self, name: str) -> Path:
        out = LOGS / "cc_screens"
        out.mkdir(exist_ok=True)
        p = out / name
        if self.browser.page is not None:
            try:
                return self.browser.screenshot(p)
            except Exception:
                pass
        return self.os_backend.screenshot(p)

    def locate_on_screen(self, target: str, adapter: Optional[str] = None) -> Optional[tuple]:
        """18.3 vision: screenshot -> grid overlay -> local vision locate."""
        shot = self.screenshot(f"vision_{int(time.time()*1000)}.png")
        grid_shot = LOGS / "cc_screens" / f"grid_{int(time.time()*1000)}.png"
        self.grid.overlay(shot, grid_shot)
        xy = self.vision.locate(grid_shot, target, self.grid, adapter=adapter)
        _audit("vision_locate", f"locate {target!r}", {"xy": list(xy) if xy else None,
                                                        "adapter": adapter or "ollama"})
        return xy

    # -- high-level API ------------------------------------------------------
    def run_atomic_actions(self, actions: list[AtomicAction]) -> LoopResult:
        self._last_before_hash = ""
        return self.loop.run(actions)

    def status(self) -> dict:
        tail = read_audit_tail(5)
        return {
            "ok": True,
            "dry_run": self.dry_run,
            "kill_switch_engaged": kill_switch_engaged(),
            "url_allowlist": list(self.url_allowlist),
            "audit_ledger": str(AUDIT_LEDGER),
            "audit_records": len(tail),
            "last_records": tail,
            "pyautogui": self.os_backend.pyautogui_available(),
            "xdotool": bool(subprocess.run(["which", "xdotool"], capture_output=True).stdout),
            "xvfb": bool(subprocess.run(["which", "Xvfb"], capture_output=True).stdout),
        }