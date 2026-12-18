"""Section 19 — Global Search, Verification & Research Memory test suite.

Run: pytest tests/test_global_search.py -v
Network tests skip gracefully when offline. Includes a LIVE multi-source
verification query saving logs/latest_global_research.json.
"""
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import jasper_core.global_search as gs
from jasper_core.global_search import (
    GlobalResearch,
    MultiEngineAggregator,
    PlatformCollectors,
    ResearchMemory,
    SourceResult,
    WaybackClient,
    global_research,
    global_research_tool,
    global_search_dispatch,
    quick_search,
    recall_knowledge,
    latest_report,
    verify_claim,
    _clean_text,
    _domain,
    _norm_url,
    _stable_id,
    utcnow,
    GUARDIAN,
)

RESEARCH = GlobalResearch()


# ── Pure-logic unit tests (always run) ──────────────────────────────────────
def test_clean_text():
    assert _clean_text("  hello   world\n\n") == "hello world"
    assert _clean_text("") == ""


def test_domain_and_norm_url():
    assert _domain("https://news.ycombinator.com/item?id=1") == "news.ycombinator.com"
    assert _domain("https://arxiv.org/abs/2401.00001") == "arxiv.org"
    assert _domain("not a url") == ""
    assert _norm_url("HTTPS://Example.com/path/") .startswith("https://example.com")


def test_stable_id_deterministic():
    a = _stable_id("hello", "world")
    b = _stable_id("hello", "world")
    assert a == b and len(a) >= 8


def test_utcnow_iso():
    ts = utcnow()
    assert "T" in ts and ts.endswith("Z") or "+" in ts


def test_verify_claim_rejects_single_source():
    srcs = [SourceResult(title="t", url="https://a.com/1", snippet="s", engine="ddg")]
    claim = verify_claim("some claim", srcs, check_archive=False)
    assert claim.verified is False
    assert any("REJECTED" in r for r in claim.reasons)


def test_verify_claim_accepts_two_independent_sources():
    srcs = [
        SourceResult(title="t1", url="https://a.com/1", snippet="s", engine="ddg"),
        SourceResult(title="t2", url="https://b.com/2", snippet="s", engine="wiki"),
    ]
    claim = verify_claim("some claim", srcs, check_archive=False)
    assert claim.verified is True
    assert claim.confidence > 0.0
    assert len(claim.sources) == 2


def test_verify_claim_no_sources():
    claim = verify_claim("orphan claim", [], check_archive=False)
    assert claim.verified is False
    assert claim.confidence == 0.0


def test_independent_source_count_dedups_domains():
    srcs = [
        SourceResult(url="https://a.com/1"),
        SourceResult(url="https://a.com/2"),
        SourceResult(url="https://b.com/1"),
    ]
    assert gs._independent_source_count(srcs) == 2


def test_status_action():
    out = global_search_dispatch(action="status")
    assert out["ok"] is True
    assert "engines" in out
    assert len(out["fallback_engines"]) >= 5
    for eng in ("duckduckgo", "wikipedia", "arxiv", "openalex", "rss"):
        assert eng in out["engines"]


def test_unknown_action():
    out = global_search_dispatch(action="bogus_action")
    assert out["ok"] is False
    assert "unknown action" in out["error"].lower()


def test_search_requires_query():
    out = global_search_dispatch(action="search", query="")
    assert out["ok"] is False


def test_tool_wrapper_returns_json_string():
    s = global_research_tool(action="status")
    assert isinstance(s, str)
    data = json.loads(s)
    assert data["ok"] is True


def test_research_memory_available_flag():
    mem = ResearchMemory()
    # must not raise; returns bool
    assert mem._available() in (True, False)


def test_remember_and_recall_roundtrip():
    ts = int(time.time())
    text = f"pytest-section19-memory-claim-{ts}"
    out = global_search_dispatch(action="remember", kind="claim", text=text, query="pytest")
    assert out["ok"] is True
    assert out["stored"]
    # recall must not crash (may be empty if ChromaDB unavailable)
    out2 = global_search_dispatch(action="recall", query=text, limit=3)
    assert out2["ok"] is True
    assert isinstance(out2["hits"], list)


# ── Live network tests (skip gracefully if offline) ─────────────────────────
@pytest.mark.network
def test_live_hn_collector():
    items = RESEARCH.collectors.hackernews("python", limit=5)
    if not items:
        pytest.skip("HN unreachable (offline?)")
    assert len(items) >= 1
    d = items[0].to_dict()
    assert d["engine"] == "hackernews"
    assert d["url"].startswith("https://")


@pytest.mark.network
def test_live_arxiv_search():
    agg = MultiEngineAggregator()
    res = agg._arxiv("quantum computing", limit=3)
    if not res:
        pytest.skip("ArXiv unreachable")
    assert len(res) >= 1
    assert all(r.engine == "arxiv" for r in res)


@pytest.mark.network
def test_live_wikipedia_search():
    agg = MultiEngineAggregator()
    res = agg._wikipedia("Alan Turing", limit=3)
    if not res:
        pytest.skip("Wikipedia unreachable")
    assert len(res) >= 1
    assert any("wikipedia.org" in r.url for r in res)


@pytest.mark.network
def test_live_openalex_search():
    agg = MultiEngineAggregator()
    res = agg._openalex("large language models", limit=3)
    if not res:
        pytest.skip("OpenAlex unreachable")
    assert len(res) >= 1
    assert all(r.title for r in res)


@pytest.mark.network
def test_live_duckduckgo_fallback():
    agg = MultiEngineAggregator()
    res = agg._ddg("site:python.org documentation", limit=4)
    if not res:
        pytest.skip("DuckDuckGo unreachable")
    assert len(res) >= 1
    assert all(r.engine == "duckduckgo" for r in res)


@pytest.mark.network
def test_live_rss_collector():
    items = RESEARCH.collectors.rss_feed("https://hnrss.org/frontpage", limit=5)
    if not items:
        pytest.skip("RSS feed unreachable")
    assert len(items) >= 1
    assert all(r.url for r in items)


@pytest.mark.network
def test_live_reddit_collector():
    items = RESEARCH.collectors.reddit("python", limit=5)
    if not items:
        pytest.skip("Reddit unreachable / rate-limited")
    assert len(items) >= 1
    assert all(r.engine == "reddit" for r in items)


@pytest.mark.network
def test_live_youtube_collector():
    items = RESEARCH.collectors.youtube("python tutorial", limit=3)
    if not items:
        pytest.skip("YouTube unreachable")
    assert len(items) >= 1
    assert all(r.engine == "youtube" for r in items)


@pytest.mark.network
def test_live_mastodon_collector():
    items = RESEARCH.collectors.mastodon("python", limit=3)
    if not items:
        pytest.skip("Mastodon unreachable")
    assert len(items) >= 1


@pytest.mark.network
def test_live_page_extraction():
    ex = RESEARCH.extractor.extract("https://example.com")
    if not ex.get("ok"):
        pytest.skip("example.com unreachable")
    assert ex["ok"] is True
    assert isinstance(ex["text"], str) and len(ex["text"]) > 0


@pytest.mark.network
def test_live_wayback_availability():
    wb = WaybackClient()
    av = wb.availability("https://example.com")
    assert isinstance(av, dict)
    if av.get("available"):
        assert "snapshot" in json.dumps(av).lower() or av.get("available")


@pytest.mark.network
def test_live_robots_guardian():
    # example.com has no disallow → allowed
    assert GUARDIAN.allowed("https://example.com/") is True


@pytest.mark.network
def test_live_full_pipeline_and_report_file():
    """LIVE Gate-19 query: search → collect → verify → persist → report file."""
    query = "solid state battery energy density"
    report = RESEARCH.research(query, limit=6, collect=True, verify=True, persist=True)
    assert report["query"] == query
    assert report["section"] == 19
    assert "search" in report and "results" in report["search"]
    assert "verification_policy" in report
    assert isinstance(report["confidence"], float)
    # latest report file written
    lr = latest_report()
    assert lr is not None
    assert lr["query"] == query
    f = Path(gs.LATEST_REPORT_FILE)
    assert f.exists() and f.stat().st_size > 100


@pytest.mark.network
def test_live_verify_claim_action():
    out = global_search_dispatch(action="verify",
                                  query="Python 3.12 was released in October 2023",
                                  limit=6)
    assert out["ok"] is True
    assert "verified" in out
    assert isinstance(out["sources"], list)
    assert "confidence" in out


@pytest.mark.network
def test_live_collect_platform_action():
    out = global_search_dispatch(action="collect_platform", platform="hn",
                                  query="python", limit=3)
    assert out["ok"] is True
    if out.get("hackernews"):
        assert isinstance(out["hackernews"], list)


@pytest.mark.network
def test_live_quick_search():
    res = quick_search("open source LLM inference", limit=4)
    assert res["query"] == "open source LLM inference"
    assert isinstance(res["results"], list)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v", "--tb=short"]))
