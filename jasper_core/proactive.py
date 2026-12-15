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
