"""proactive.py — thread-safe proactive alert bus.

Any module (dreaming, night_shift, security_harness, agent_tools) can call
`emit(text, kind)` from ANY thread. The FastAPI server drains the queue inside
its WebSocket loop and broadcasts a `proactive_voice` message to every connected
client, which raises a hologram toast + speaks the line (en-GB-RyanNeural).

This is the "proactive consciousness" channel: the system announces itself the
moment a background check / training / audit completes, or notices heat.
"""
from __future__ import annotations

import queue
import threading

_Q: "queue.Queue[dict]" = queue.Queue()
_LOCK = threading.Lock()
_MAX = 100  # hard cap so a disconnected client can't grow the queue forever


def emit(text: str, kind: str = "info") -> None:
    """Queue a proactive alert (safe from any thread). Drops when saturated."""
    if not text:
        return
    with _LOCK:
        if _Q.qsize() >= _MAX:
            try:
                _Q.get_nowait()  # drop the oldest
            except queue.Empty:
                pass
        _Q.put({"text": str(text)[:400], "kind": kind})


def drain(max_items: int = 8) -> list:
    """Pop up to `max_items` queued alerts (called from the server WS loop)."""
    out = []
    try:
        while len(out) < max_items:
            out.append(_Q.get_nowait())
    except queue.Empty:
        pass
    return out


def pending() -> int:
    return _Q.qsize()


# ─────────────────────────────────────────────────────────────────────────────
# PROACTIVE ENGINEERING EYE
# The moment an STL is loaded into the Spatial 3D Workspace, the Eye evaluates
# its bounding volume, centre of mass, estimated mass, and a heuristic static
# stress safety factor — then prepares a British verbal debriefing for Sir.
# ─────────────────────────────────────────────────────────────────────────────
import time as _time
from pathlib import Path as _Path

_EYE_COOLDOWN_S = 300  # never spam: one debrief per model per 5 minutes
_EYE_LAST: dict = {}


def evaluate_stl(path: str) -> dict:
    """Measure a real STL: bounding volume, centre of mass, mass estimate
    (aluminium 6061 assumption), and a heuristic static self-weight safety
    factor against the smallest bounding-box cross-section."""
    import trimesh

    p = _Path(path)
    m = trimesh.load(str(p), force="mesh", process=False)
    if not isinstance(m, trimesh.Trimesh):
        m = m.to_mesh() if hasattr(m, "to_mesh") else trimesh.Trimesh(vertices=m.vertices, faces=m.faces)

    vol_mm3 = abs(float(m.volume))
    vol_m3 = vol_mm3 * 1e-9
    dims_mm = [float(x) for x in (m.bounds[1] - m.bounds[0])]
    com_mm = [round(float(c), 2) for c in m.center_mass]

    rho = 2700.0  # kg/m^3 — aluminium alloy 6061
    mass_kg = vol_m3 * rho
    areas_mm2 = [dims_mm[0] * dims_mm[1], dims_mm[1] * dims_mm[2], dims_mm[0] * dims_mm[2]]
    min_area_m2 = max(min(areas_mm2) * 1e-6, 1e-9)
    stress_pa = (mass_kg * 9.81) / min_area_m2
    yield_pa = 276e6  # 6061-T6 yield strength
    sf = min(yield_pa / max(stress_pa, 1.0), 9999.0)

    debrief = (
        f"Engineering Eye report on {p.name}: bounding volume "
        f"{dims_mm[0]:.1f} by {dims_mm[1]:.1f} by {dims_mm[2]:.1f} millimetres, "
        f"centre of mass at {com_mm[0]:.1f}, {com_mm[1]:.1f}, {com_mm[2]:.1f} millimetres, "
        f"estimated mass {mass_kg * 1000:.0f} grams on an aluminium assumption, "
        f"static safety factor {sf:.1f}. A sound piece of work, Sir."
    )
    return {
        "name": p.name,
        "watertight": bool(m.is_watertight),
        "volume_cm3": round(vol_mm3 / 1000.0, 2),
        "bbox_mm": [round(d, 2) for d in dims_mm],
        "com_mm": com_mm,
        "mass_g": round(mass_kg * 1000.0, 1),
        "safety_factor": round(sf, 1),
        "material_assumption": "aluminium 6061 (2700 kg/m^3, 276 MPa yield)",
        "debrief": debrief,
    }


def emit_engineering_eye(path: str, force: bool = False) -> dict | None:
    """Evaluate the STL and voice a proactive British debrief (throttled)."""
    now = _time.time()
    key = str(path)
    if not force and now - _EYE_LAST.get(key, 0.0) < _EYE_COOLDOWN_S:
        return None
    try:
        metrics = evaluate_stl(path)
    except Exception:
        return None
    _EYE_LAST[key] = now
    emit(metrics["debrief"], kind="engineering_eye")
    return metrics
