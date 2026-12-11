"""Pytest suite for ``swarm_monitor.health_check``."""

from __future__ import annotations

import json
import urllib.error

import pytest

import swarm_monitor.health_check as hc


@pytest.fixture
def tmp_root(tmp_path, monkeypatch):
    """Point the tool at an isolated temp root with empty stores."""
    for name in ("facts", "lessons", "skills"):
        (tmp_path / name).mkdir()
    (tmp_path / "workspace.txt").write_text("hello")
    monkeypatch.setenv("JASPER_ROOT", str(tmp_path))
    return tmp_path


def test_report_schema(tmp_root):
    report = hc.run_checks()
    assert set(report.keys()) == {"timestamp", "overall", "checks"}
    assert report["overall"] in {"PASS", "WARN"}
    assert isinstance(report["checks"], list)
    assert len(report["checks"]) == 7
    for check in report["checks"]:
        assert set(check.keys()) == {"name", "status", "value", "threshold", "detail"}
    # timestamp is ISO-8601
    assert "T" in report["timestamp"]


def test_each_check_status(tmp_root):
    report = hc.run_checks()
    names = {c["name"] for c in report["checks"]}
    assert names == {"disk", "memory", "facts", "lessons", "skills", "workspace", "ollama"}
    for check in report["checks"]:
        assert check["status"] in {"PASS", "WARN"}


def test_ollama_unreachable_warn(tmp_root, monkeypatch):
    def boom(*_args, **_kwargs):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(hc.urllib.request, "urlopen", boom)
    result = hc._check_ollama()
    assert result["status"] == "WARN"
    assert "unreachable" in result["detail"]
    assert result["value"] is None


def test_overall_warn_on_any_warn(tmp_root, monkeypatch):
    # Force every check to PASS, then inject a single WARN.
    def fake_pass(name):
        return {
            "name": name,
            "status": "PASS",
            "value": 1,
            "threshold": 1,
            "detail": "ok",
        }

    monkeypatch.setattr(hc, "_check_disk", lambda: fake_pass("disk"))
    monkeypatch.setattr(hc, "_check_memory", lambda: fake_pass("memory"))
    monkeypatch.setattr(hc, "_check_workspace", lambda: fake_pass("workspace"))
    monkeypatch.setattr(hc, "_check_ollama", lambda: fake_pass("ollama"))
    monkeypatch.setattr(
        hc,
        "CHECKS",
        (
            lambda: fake_pass("disk"),
            lambda: fake_pass("memory"),
            lambda: fake_pass("facts"),
            lambda: fake_pass("lessons"),
            lambda: fake_pass("skills"),
            lambda: fake_pass("workspace"),
            lambda: fake_pass("ollama"),
        ),
    )

    report = hc.run_checks()
    assert report["overall"] == "PASS"

    # Now inject a WARN into one check.
    warn_ollama = {
        "name": "ollama",
        "status": "WARN",
        "value": None,
        "threshold": 3000,
        "detail": "unreachable",
    }
    monkeypatch.setattr(
        hc,
        "CHECKS",
        (
            lambda: fake_pass("disk"),
            lambda: fake_pass("memory"),
            lambda: fake_pass("facts"),
            lambda: fake_pass("lessons"),
            lambda: fake_pass("skills"),
            lambda: fake_pass("workspace"),
            lambda: warn_ollama,
        ),
    )
    report = hc.run_checks()
    assert report["overall"] == "WARN"


def test_disk_check(tmp_root):
    result = hc._check_disk()
    assert result["name"] == "disk"
    assert isinstance(result["value"], (int, float))
    assert result["value"] >= 0
    assert result["threshold"] == hc.DISK_FREE_MIN_BYTES
    assert result["status"] in {"PASS", "WARN"}


def test_store_counts(tmp_root):
    # Empty stores -> WARN
    assert hc._check_store("facts")["status"] == "WARN"
    assert hc._check_store("facts")["value"] == 0

    # Add a JSON entry -> PASS
    (tmp_root / "facts" / "a.json").write_text("{}")
    assert hc._check_store("facts")["status"] == "PASS"
    assert hc._check_store("facts")["value"] == 1

    # Non-JSON/MD files are ignored
    (tmp_root / "facts" / "ignore.txt").write_text("x")
    assert hc._check_store("facts")["value"] == 1


def test_workspace_bounds(tmp_root):
    result = hc._check_workspace()
    assert result["name"] == "workspace"
    assert result["value"] >= 1
    assert result["status"] in {"PASS", "WARN"}


def test_main_exit_codes(tmp_root, monkeypatch, capsys):
    # Force all PASS -> exit 0
    def fake_pass(name):
        return {
            "name": name,
            "status": "PASS",
            "value": 1,
            "threshold": 1,
            "detail": "ok",
        }

    monkeypatch.setattr(
        hc,
        "CHECKS",
        (
            lambda: fake_pass("disk"),
            lambda: fake_pass("memory"),
            lambda: fake_pass("facts"),
            lambda: fake_pass("lessons"),
            lambda: fake_pass("skills"),
            lambda: fake_pass("workspace"),
            lambda: fake_pass("ollama"),
        ),
    )

    rc = hc.main([])
    out = capsys.readouterr().out
    assert rc == 0
    parsed = json.loads(out)
    assert parsed["overall"] == "PASS"

    # Force one WARN -> exit 1
    warn_ollama = {
        "name": "ollama",
        "status": "WARN",
        "value": None,
        "threshold": 3000,
        "detail": "unreachable",
    }
    monkeypatch.setattr(
        hc,
        "CHECKS",
        (
            lambda: fake_pass("disk"),
            lambda: fake_pass("memory"),
            lambda: fake_pass("facts"),
            lambda: fake_pass("lessons"),
            lambda: fake_pass("skills"),
            lambda: fake_pass("workspace"),
            lambda: warn_ollama,
        ),
    )
    rc = hc.main([])
    out = capsys.readouterr().out
    assert rc == 1
    parsed = json.loads(out)
    assert parsed["overall"] == "WARN"


def test_check_isolation(tmp_root, monkeypatch):
    """A raising check must not abort the run."""

    def explode():
        raise RuntimeError("boom")

    explode.__name__ = "disk"
    monkeypatch.setattr(
        hc,
        "CHECKS",
        (
            explode,
            lambda: {"name": "memory", "status": "PASS", "value": 1, "threshold": 1, "detail": "ok"},
            lambda: {"name": "facts", "status": "PASS", "value": 1, "threshold": 1, "detail": "ok"},
            lambda: {"name": "lessons", "status": "PASS", "value": 1, "threshold": 1, "detail": "ok"},
            lambda: {"name": "skills", "status": "PASS", "value": 1, "threshold": 1, "detail": "ok"},
            lambda: {"name": "workspace", "status": "PASS", "value": 1, "threshold": 1, "detail": "ok"},
            lambda: {"name": "ollama", "status": "PASS", "value": 1, "threshold": 1, "detail": "ok"},
        ),
    )
    report = hc.run_checks()
    assert report["overall"] == "WARN"
    disk = next(c for c in report["checks"] if c["name"] == "disk")
    assert disk["status"] == "WARN"
    assert "check raised" in disk["detail"]
    # Other checks still ran
    assert len(report["checks"]) == 7
