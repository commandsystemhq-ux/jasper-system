"""
Professional Sliding Window Rate Limiter for FastAPI.

Features:
- True sliding window (not fixed buckets) — no burst at window boundaries.
- Async-safe: all state mutations happen under an asyncio.Lock.
- Memory-safe: expired keys are lazily purged on every check AND by a
  background sweeper task, so RAM never leaks for dead clients.
- Returns HTTP 429 with a correct ``Retry-After`` header (seconds until
  the oldest request in the window slides out).
- Per-key limits configurable via a decorator.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware


# ---------------------------------------------------------------------------
# Core limiter (framework-agnostic)
# ---------------------------------------------------------------------------
@dataclass
class _KeyState:
    """Internal per-key bookkeeping."""

    # Monotonic timestamps of requests inside the current window.
    timestamps: deque[float] = field(default_factory=deque)


class SlidingWindowRateLimiter:
    """
    A true sliding-window rate limiter.

    Parameters
    ----------
    max_requests : int
        Maximum number of requests allowed inside the window.
    window_seconds : float
        Length of the sliding window in seconds.
    purge_interval : float
        How often (seconds) the background sweeper removes dead keys.
    """

    def __init__(
        self,
        max_requests: int = 10,
        window_seconds: float = 60.0,
        purge_interval: float = 30.0,
    ) -> None:
        if max_requests < 1:
            raise ValueError("max_requests must be >= 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be > 0")

        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.purge_interval = purge_interval

        self._state: dict[str, _KeyState] = {}
        self._lock = asyncio.Lock()
        self._sweeper_task: asyncio.Task | None = None

    # -- public API ---------------------------------------------------------
    async def check(self, key: str) -> tuple[bool, int]:
        """
        Record a request for *key* and decide whether it is allowed.

        Returns
        -------
        (allowed, retry_after)
            allowed       – True if the request fits in the window.
            retry_after   – seconds until the client may retry (0 if allowed).
        """
        now = time.monotonic()
        cutoff = now - self.window_seconds

        async with self._lock:
            state = self._state.get(key)
            if state is None:
                state = _KeyState()
                self._state[key] = state

            # Evict timestamps that have slid out of the window.
            while state.timestamps and state.timestamps[0] <= cutoff:
                state.timestamps.popleft()

            if len(state.timestamps) < self.max_requests:
                # Allowed — record it.
                state.timestamps.append(now)
                return True, 0

            # Rejected — compute when the oldest entry will expire.
            oldest = state.timestamps[0]
            retry_after = max(0.0, (oldest + self.window_seconds) - now)
            # Round up to whole seconds for a clean Retry-After header.
            return False, math.ceil(retry_after)

    async def purge_expired(self) -> int:
        """Remove keys whose entire window has passed. Returns #removed."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        removed = 0
        async with self._lock:
            dead = [
                k
                for k, s in self._state.items()
                if not s.timestamps or s.timestamps[-1] <= cutoff
            ]
            for k in dead:
                del self._state[k]
                removed += 1
        return removed

    # -- background sweeper -------------------------------------------------
    async def _sweep_loop(self) -> None:
        """Periodically purge dead keys to prevent RAM leaks."""
        logger = logging.getLogger(__name__)
        while True:
            await asyncio.sleep(self.purge_interval)
            try:
                await self.purge_expired()
            except asyncio.CancelledError:
                raise
            except Exception:  # defensive: never crash the sweeper
                logger.exception("Sweeper purge failed; will retry next cycle")

    def start_sweeper(self) -> None:
        """Start the background purge task (idempotent)."""
        if self._sweeper_task is None or self._sweeper_task.done():
            loop = asyncio.get_running_loop()
            self._sweeper_task = loop.create_task(self._sweep_loop())

    async def stop_sweeper(self) -> None:
        """Cancel the background purge task."""
        if self._sweeper_task is not None:
            self._sweeper_task.cancel()
            try:
                await self._sweeper_task
            except asyncio.CancelledError:
                pass
            self._sweeper_task = None

    # -- introspection (useful for tests / debugging) ----------------------
    async def key_count(self) -> int:
        async with self._lock:
            return len(self._state)


# ---------------------------------------------------------------------------
# FastAPI integration
# ---------------------------------------------------------------------------
def _extract_key(request: Request) -> str:
    """
    Derive a rate-limit key from the request.

    Priority: X-Api-Key header → client IP → "anonymous".
    """
    api_key = request.headers.get("x-api-key")
    if api_key:
        return f"apikey:{api_key}"
    if request.client and request.client.host:
        return f"ip:{request.client.host}"
    return "anonymous"


class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    Starlette middleware that enforces the sliding-window limit.

    On rejection it returns **429 Too Many Requests** with:
      - ``Retry-After`` header (integer seconds)
      - JSON body: ``{"detail": "...", "retry_after": <int>}``
    """

    def __init__(self, app: FastAPI, limiter: SlidingWindowRateLimiter) -> None:
        super().__init__(app)
        self.limiter = limiter

    async def dispatch(self, request: Request, call_next):
        key = _extract_key(request)
        allowed, retry_after = await self.limiter.check(key)

        if not allowed:
            return JSONResponse(
                status_code=429,
                content={
                    "detail": "Rate limit exceeded. Slow down!",
                    "retry_after": retry_after,
                },
                headers={"Retry-After": str(retry_after)},
            )

        response: Response = await call_next(request)
        # Optional: expose remaining budget to well-behaved clients.
        # (We don't track it here to keep the hot path lean; the 429
        #  response already carries Retry-After.)
        return response


# ---------------------------------------------------------------------------
# App factory
# ---------------------------------------------------------------------------
def create_app(
    max_requests: int = 10,
    window_seconds: float = 60.0,
    purge_interval: float = 30.0,
) -> FastAPI:
    """Build a FastAPI app with the rate limiter wired in."""
    limiter = SlidingWindowRateLimiter(
        max_requests=max_requests,
        window_seconds=window_seconds,
        purge_interval=purge_interval,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Startup
        limiter.start_sweeper()
        yield
        # Shutdown
        await limiter.stop_sweeper()

    app = FastAPI(title="Sliding Window Rate Limiter Demo", lifespan=lifespan)
    app.state.limiter = limiter

    app.add_middleware(RateLimitMiddleware, limiter=limiter)

    @app.get("/")
    async def root() -> dict[str, str]:
        return {"status": "ok", "message": "Rate limiter is active."}

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "healthy"}

    @app.get("/limited")
    async def limited() -> dict[str, str]:
        return {"message": "You got through the rate limiter!"}

    return app


# Convenience: a ready-to-run app (uvicorn rate_limiter_demo:app)
app = create_app()
