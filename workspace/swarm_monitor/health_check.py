"""JASPER environment health check.

Audits disk space, process memory, knowledge stores (facts/lessons/skills),
workspace size and Ollama responsiveness, then emits a structured JSON report
with an overall status of ``PASS`` or ``WARN``.

Stdlib only (``psutil`` is optional and gracefully replaced by ``resource``).
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

PASS = "PASS"
WARN = "WARN"

# Thresholds (kept at module level so tests can inspect/override them).
DISK_FREE_MIN_BYTES = 10 * 1024**3  # 10 GB
MEMORY_RSS_MAX_BYTES = 512 * 1024**2  # 512 MB
WORKSPACE_MIN_FILES = 1
WORKSPACE_MAX_FILES = 10_000
OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODEL = "llama3"
OLLAMA_TIMEOUT_S = 3.0
OLLAMA_MAX_LATENCY_MS = 3000

# Base directory for knowledge stores + workspace. Defaults to the parent of
# the ``swarm_monitor`` package (i.e. the project root) but can be overridden
# via the ``JASPER_ROOT`` environment variable or directly in tests.
DEFAULT_ROOT = Path(__file__).resolve().parent.parent


def _root() -> Path:
    env = os.environ.get("JASPER_ROOT")
    if env:
        return Path(env)
    return DEFAULT_ROOT


def _check_disk() -> dict:
    """Free space on the volume holding the workspace root."""
    try:
        usage = shutil.disk_usage(str(_root()))
        free = usage.free
        status = PASS if free > DISK_FREE_MIN_BYTES else WARN
        detail = f"free={free} bytes"
    except OSError as exc:  # pragma: no cover - defensive
        free = 0
        status = WARN
        detail = f"disk_usage failed: {exc}"
    return {
        "name": "disk",
        "status": status,
        "value": free,
        "threshold": DISK_FREE_MIN_BYTES,
        "detail": detail,
    }


def _rss_bytes() -> int:
    """Best-effort resident set size of the current process, in bytes."""
    try:
        import psutil  # type: ignore

        return int(psutil.Process(os.getpid()).memory_info().rss)
    except ImportError:
        pass
    try:
        import resource

        # ru_maxrss is KB on Linux, bytes on macOS.
        value = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        if sys.platform == "darwin":
            return int(value)
        return int(value) * 1024
    except (ImportError, AttributeError):
        return 0


def _check_memory() -> dict:
    rss = _rss_bytes()
    status = PASS if rss < MEMORY_RSS_MAX_BYTES else WARN
    return {
        "name": "memory",
        "status": status,
        "value": rss,
        "threshold": MEMORY_RSS_MAX_BYTES,
        "detail": f"rss={rss} bytes",
    }


def _count_store(name: str) -> int:
    """Count JSON/MD entries in a knowledge store directory."""
    store = _root() / name
    if not store.is_dir():
        return 0
    count = 0
    for entry in store.iterdir():
        if entry.is_file() and entry.suffix.lower() in {".json", ".md"}:
            count += 1
    return count


def _check_store(name: str) -> dict:
    count = _count_store(name)
    status = PASS if count >= 1 else WARN
    return {
        "name": name,
        "status": status,
        "value": count,
        "threshold": 1,
        "detail": f"{count} entries in {name}/",
    }


def _count_workspace_files() -> int:
    root = _root()
    if not root.is_dir():
        return 0
    count = 0
    for _dirpath, _dirnames, filenames in os.walk(root):
        count += len(filenames)
    return count


def _check_workspace() -> dict:
    count = _count_workspace_files()
    status = (
        PASS
        if WORKSPACE_MIN_FILES <= count <= WORKSPACE_MAX_FILES
        else WARN
    )
    return {
        "name": "workspace",
        "status": status,
        "value": count,
        "threshold": f"{WORKSPACE_MIN_FILES}..{WORKSPACE_MAX_FILES}",
        "detail": f"{count} files in workspace",
    }


def _check_ollama() -> dict:
    """Ping Ollama; graceful WARN when the service is unreachable."""
    payload = json.dumps({"model": OLLAMA_MODEL, "prompt": "ping"}).encode("utf-8")
    req = urllib.request.Request(
        OLLAMA_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT_S) as resp:
            latency_ms = int((time.perf_counter() - start) * 1000)
            code = resp.getcode()
            resp.read()
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return {
            "name": "ollama",
            "status": WARN,
            "value": None,
            "threshold": OLLAMA_MAX_LATENCY_MS,
            "detail": f"unreachable: {exc.__class__.__name__}",
        }
    except http.client.HTTPException as exc:
        return {
            "name": "ollama",
            "status": WARN,
            "value": None,
            "threshold": OLLAMA_MAX_LATENCY_MS,
            "detail": f"error: {exc.__class__.__name__}",
        }

    ok = code == 200 and latency_ms < OLLAMA_MAX_LATENCY_MS
    return {
        "name": "ollama",
        "status": PASS if ok else WARN,
        "value": latency_ms,
        "threshold": OLLAMA_MAX_LATENCY_MS,
        "detail": f"status={code} latency={latency_ms}ms",
    }


CHECKS = (
    _check_disk,
    _check_memory,
    lambda: _check_store("facts"),
    lambda: _check_store("lessons"),
    lambda: _check_store("skills"),
    _check_workspace,
    _check_ollama,
)


def run_checks() -> dict:
    """Execute every check and return the structured report dict.

    Each check is isolated: a failure in one check never aborts the run.
    """
    checks: list[dict] = []
    for check in CHECKS:
        try:
            result = check()
        except Exception as exc:  # noqa: BLE001 - isolation by design
            result = {
                "name": getattr(check, "__name__", "unknown"),
                "status": WARN,
                "value": None,
                "threshold": None,
                "detail": f"check raised: {exc.__class__.__name__}: {exc}",
            }
        checks.append(result)

    overall = WARN if any(c["status"] == WARN for c in checks) else PASS
    return {
        "timestamp": datetime.now(UTC).isoformat(),
        "overall": overall,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="swarm_monitor.health_check",
        description="Audit the JASPER environment and emit a JSON report.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit raw JSON (default behaviour; kept for CLI parity).",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print the JSON report.",
    )
    args = parser.parse_args(argv)

    report = run_checks()
    if args.pretty:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(json.dumps(report, ensure_ascii=False))
    return 0 if report["overall"] == PASS else 1


if __name__ == "__main__":
    sys.exit(main())
