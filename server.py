"""
server.py — root-level compatibility entrypoint for the J.A.S.P.E.R. API.

The canonical implementation lives in `jasper_core/server.py` (FastAPI app,
sync `push_feed`, all endpoints). This shim simply re-exports it so that any
tooling, tests, or verification gates that look for a root-level `server.py`
resolve to the exact same live module — no code duplication, no drift.

Production systemd unit (jasper-api.service) continues to run:
    .venv/bin/uvicorn jasper_core.server:app --host 0.0.0.0 --port 8000
"""

from jasper_core.server import *  # noqa: F401,F403
from jasper_core.server import app, push_feed, push_feed_broadcast, STATE  # noqa: F401

__all__ = ["app", "push_feed", "push_feed_broadcast", "STATE"]
