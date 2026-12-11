"""
Comprehensive tests for the Sliding Window Rate Limiter.

Covers:
- Core limiter logic (allow / reject / sliding window / retry-after)
- Async lock safety under concurrent load
- Memory purge (expired keys removed)
- FastAPI middleware: 200 vs 429, Retry-After header, JSON body
- Key extraction (API key vs IP vs anonymous)
"""

from __future__ import annotations

import asyncio

import pytest
from fastapi.testclient import TestClient

from rate_limiter_demo import (
    SlidingWindowRateLimiter,
    _extract_key,
    create_app,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def make_limiter(
    max_requests: int = 5,
    window_seconds: float = 1.0,
    purge_interval: float = 0.1,
) -> SlidingWindowRateLimiter:
    return SlidingWindowRateLimiter(
        max_requests=max_requests,
        window_seconds=window_seconds,
        purge_interval=purge_interval,
    )


# ---------------------------------------------------------------------------
# Core limiter unit tests
# ---------------------------------------------------------------------------
class TestCoreLimiter:
    @pytest.mark.anyio
    async def test_allows_up_to_limit(self):
        limiter = make_limiter(max_requests=3, window_seconds=10)
        for _ in range(3):
            allowed, retry = await limiter.check("user1")
            assert allowed is True
            assert retry == 0

    @pytest.mark.anyio
    async def test_rejects_over_limit(self):
        limiter = make_limiter(max_requests=3, window_seconds=10)
        for _ in range(3):
            await limiter.check("user1")
        allowed, retry = await limiter.check("user1")
        assert allowed is False
        assert retry > 0

    @pytest.mark.anyio
    async def test_sliding_window_allows_after_expiry(self):
        limiter = make_limiter(max_requests=2, window_seconds=0.2)
        # Fill the window
        await limiter.check("u")
        await limiter.check("u")
        # Should be rejected now
        allowed, _ = await limiter.check("u")
        assert allowed is False
        # Wait for the window to slide
        await asyncio.sleep(0.25)
        allowed, retry = await limiter.check("u")
        assert allowed is True
        assert retry == 0

    @pytest.mark.anyio
    async def test_retry_after_is_reasonable(self):
        limiter = make_limiter(max_requests=1, window_seconds=10)
        await limiter.check("u")
        _, retry = await limiter.check("u")
        # Should be roughly window_seconds (10) minus elapsed (~0)
        assert 1 <= retry <= 10

    @pytest.mark.anyio
    async def test_independent_keys(self):
        limiter = make_limiter(max_requests=1, window_seconds=10)
        allowed_a, _ = await limiter.check("alice")
        allowed_b, _ = await limiter.check("bob")
        assert allowed_a is True
        assert allowed_b is True
        # Second request from alice should fail
        allowed_a2, _ = await limiter.check("alice")
        assert allowed_a2 is False

    @pytest.mark.anyio
    async def test_invalid_params_raise(self):
        with pytest.raises(ValueError):
            SlidingWindowRateLimiter(max_requests=0)
        with pytest.raises(ValueError):
            SlidingWindowRateLimiter(window_seconds=-1)


# ---------------------------------------------------------------------------
# Async lock safety / concurrency
# ---------------------------------------------------------------------------
class TestConcurrency:
    @pytest.mark.anyio
    async def test_concurrent_requests_respect_limit(self):
        """
        Fire 50 concurrent requests against a limit of 5.
        Exactly 5 must be allowed (no race condition).
        """
        limiter = make_limiter(max_requests=5, window_seconds=10)
        results = await asyncio.gather(*[limiter.check("hot") for _ in range(50)])
        allowed_count = sum(1 for a, _ in results if a)
        assert allowed_count == 5

    @pytest.mark.anyio
    async def test_concurrent_different_keys(self):
        """Different keys don't interfere with each other."""
        limiter = make_limiter(max_requests=2, window_seconds=10)
        tasks = []
        for i in range(10):
            tasks.append(limiter.check(f"user{i % 3}"))
        results = await asyncio.gather(*tasks)
        # 3 users × 2 allowed each = 6 allowed total
        allowed_count = sum(1 for a, _ in results if a)
        assert allowed_count == 6


# ---------------------------------------------------------------------------
# Memory / purge tests
# ---------------------------------------------------------------------------
class TestMemoryPurge:
    @pytest.mark.anyio
    async def test_purge_removes_expired_keys(self):
        limiter = make_limiter(max_requests=5, window_seconds=0.1)
        # Create several keys
        for i in range(5):
            await limiter.check(f"key{i}")
        assert await limiter.key_count() == 5

        # Wait for all to expire
        await asyncio.sleep(0.15)
        removed = await limiter.purge_expired()
        assert removed == 5
        assert await limiter.key_count() == 0

    @pytest.mark.anyio
    async def test_purge_keeps_active_keys(self):
        limiter = make_limiter(max_requests=5, window_seconds=10)
        await limiter.check("active")
        await limiter.check("stale")
        # "stale" won't expire in 10s, so both stay
        removed = await limiter.purge_expired()
        assert removed == 0
        assert await limiter.key_count() == 2

    @pytest.mark.anyio
    async def test_sweeper_task_lifecycle(self):
        limiter = make_limiter(max_requests=5, window_seconds=0.1, purge_interval=0.05)
        limiter.start_sweeper()
        # Should not raise on double-start
        limiter.start_sweeper()
        await limiter.check("temp")
        await asyncio.sleep(0.2)
        # Sweeper should have cleaned it up
        assert await limiter.key_count() == 0
        await limiter.stop_sweeper()
        # Stop again — should be safe
        await limiter.stop_sweeper()


# ---------------------------------------------------------------------------
# FastAPI middleware integration tests
# ---------------------------------------------------------------------------
class TestFastAPIIntegration:
    def _client(self, max_requests: int = 3, window_seconds: float = 60.0) -> TestClient:
        app = create_app(max_requests=max_requests, window_seconds=window_seconds)
        return TestClient(app)

    def test_root_returns_200(self):
        client = self._client()
        resp = client.get("/")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    def test_limited_endpoint_ok_under_limit(self):
        client = self._client(max_requests=5)
        for _ in range(5):
            resp = client.get("/limited")
            assert resp.status_code == 200

    def test_returns_429_over_limit(self):
        client = self._client(max_requests=3)
        for _ in range(3):
            client.get("/limited")
        resp = client.get("/limited")
        assert resp.status_code == 429

    def test_429_has_retry_after_header(self):
        client = self._client(max_requests=2, window_seconds=60)
        client.get("/limited")
        client.get("/limited")
        resp = client.get("/limited")
        assert resp.status_code == 429
        assert "Retry-After" in resp.headers
        retry_val = int(resp.headers["Retry-After"])
        assert 1 <= retry_val <= 60

    def test_429_json_body(self):
        client = self._client(max_requests=1)
        client.get("/limited")
        resp = client.get("/limited")
        assert resp.status_code == 429
        body = resp.json()
        assert "detail" in body
        assert "retry_after" in body
        assert isinstance(body["retry_after"], int)

    def test_api_key_isolation(self):
        """Two different API keys have independent budgets."""
        client = self._client(max_requests=2)
        # Exhaust key A
        client.get("/limited", headers={"X-Api-Key": "AAA"})
        client.get("/limited", headers={"X-Api-Key": "AAA"})
        # Key A is now blocked
        resp_a = client.get("/limited", headers={"X-Api-Key": "AAA"})
        assert resp_a.status_code == 429
        # Key B still has full budget
        resp_b = client.get("/limited", headers={"X-Api-Key": "BBB"})
        assert resp_b.status_code == 200

    def test_health_endpoint(self):
        client = self._client()
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "healthy"


# ---------------------------------------------------------------------------
# Key extraction unit tests
# ---------------------------------------------------------------------------
class TestKeyExtraction:
    def test_api_key_priority(self):
        from starlette.requests import Request

        scope = {
            "type": "http",
            "headers": [(b"x-api-key", b"secret123")],
            "client": ("1.2.3.4", 12345),
        }
        req = Request(scope)
        assert _extract_key(req) == "apikey:secret123"

    def test_falls_back_to_ip(self):
        from starlette.requests import Request

        scope = {
            "type": "http",
            "headers": [],
            "client": ("10.0.0.1", 9999),
        }
        req = Request(scope)
        assert _extract_key(req) == "ip:10.0.0.1"

    def test_anonymous_fallback(self):
        from starlette.requests import Request

        scope = {
            "type": "http",
            "headers": [],
            "client": None,
        }
        req = Request(scope)
        assert _extract_key(req) == "anonymous"
