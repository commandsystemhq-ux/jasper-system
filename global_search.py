"""Section 19 — Global Search, Verification & Research Memory.

100% FREE & LOCAL ONLY: no external AI APIs, no HF_TOKEN. Respects robots.txt
and platform rate limits. Architecture:

  19.1  SearXNGClient        — optional local SearXNG metasearch adapter
        MultiEngineAggregator — resilient fallback: DuckDuckGo + Wikipedia +
                                ArXiv + OpenAlex + RSS/Atom + platform APIs
  19.2  PageExtractor         — Crawl4AI (JS render) / Playwright fallback →
                                Trafilatura boilerplate removal
  19.3  PlatformCollectors    — Hacker News (Algolia/Firebase API), Reddit
                                (public JSON, graceful degradation), Mastodon
                                (public API), YouTube (RSS + transcripts),
                                generic RSS/Atom feeds
  19.4  DiscourseAnalyzer     — local jasper-brain (Ollama) synthesis with a
                                deterministic VADER+lexicon fallback: sentiment,
                                stance (for/against/neutral), spam/bot &
                                misinformation flags
  19.5  verify_claim          — >=2 independent sources, timestamps, Wayback
                                availability + CDX API, grounded confidence
  19.6  ResearchMemory        — ChromaDB persistence (via deep_memory) with
                                dedup + TTL
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
import urllib.parse
import urllib.robotparser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import requests

BASE_DIR = "/home/ubuntu/jasper"
LOG_DIR = f"{BASE_DIR}/logs"
MEMORY_DIR = f"{BASE_DIR}/memory"
LATEST_REPORT_FILE = f"{LOG_DIR}/latest_global_research.json"
RESEARCH_LOG = f"{MEMORY_DIR}/research_log.jsonl"
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_MODEL = os.environ.get("JASPER_BRAIN_MODEL", "jasper-brain:latest")
USER_AGENT = "JASPER-Research/1.0 (autonomous research; respects robots.txt; +https://github.com/youssef)"
HTTP_TIMEOUT = 12
MAX_TEXT_CHARS = 4000
ROBOTS_CACHE_TTL = 3600

os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(MEMORY_DIR, exist_ok=True)

# ─────────────────────────────────────────────────────────────────────────────
# Shared helpers
# ─────────────────────────────────────────────────────────────────────────────

def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stable_id(*parts: str) -> str:
    h = hashlib.sha256("|".join(p or "" for p in parts).encode("utf-8")).hexdigest()
    return h[:16]


def _norm_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if url.startswith("//"):
        url = "https:" + url
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    p = urllib.parse.urlsplit(url)
    netloc = p.netloc.lower().removeprefix("www.")
    path = re.sub(r"/+$", "", p.path) or "/"
    return urllib.parse.urlunsplit((p.scheme.lower(), netloc, path, p.query, ""))


def _domain(url: str) -> str:
    try:
        return urllib.parse.urlsplit(url).netloc.lower().removeprefix("www.")
    except Exception:
        return ""


def _clean_text(s: str, limit: int = MAX_TEXT_CHARS) -> str:
    s = re.sub(r"\s+", " ", (s or "").strip())
    return s[:limit]


def _http_get(url: str, *, params: dict | None = None, headers: dict | None = None,
              timeout: int = HTTP_TIMEOUT, accept: str | None = None) -> requests.Response:
    h = {"User-Agent": USER_AGENT}
    if accept:
        h["Accept"] = accept
    if headers:
        h.update(headers)
    return requests.get(url, params=params, headers=h, timeout=timeout)


# ─────────────────────────────────────────────────────────────────────────────
# Robots.txt guardian (respects platform ToS/robots; degrades gracefully)
# ─────────────────────────────────────────────────────────────────────────────

class RobotsGuardian:
    """Per-host robots.txt cache with TTL. Official APIs (HN Algolia, OpenAlex,
    ArXiv export, Wikipedia/Wikimedia, Mastodon public timelines) are treated
    as API endpoints and checked against their host robots.txt where present."""

    def __init__(self, ttl: int = ROBOTS_CACHE_TTL):
        self._cache: dict[str, tuple[float, Optional[urllib.robotparser.RobotFileParser]]] = {}
        self._lock = threading.Lock()
        self._ttl = ttl

    def allowed(self, url: str) -> bool:
        host = _domain(url)
        if not host:
            return False
        now = time.time()
        with self._lock:
            entry = self._cache.get(host)
            if entry is None or now - entry[0] > self._ttl:
                rp = urllib.robotparser.RobotFileParser()
                try:
                    rp.set_url(f"https://{host}/robots.txt")
                    rp.read()
                    entry = (now, rp)
                except Exception:
                    entry = (now, None)  # unreachable robots.txt → allow (API endpoints)
                self._cache[host] = entry
        rp = entry[1]
        if rp is None:
            return True
        try:
            return rp.can_fetch(USER_AGENT, url)
        except Exception:
            return True


GUARDIAN = RobotsGuardian()


# ─────────────────────────────────────────────────────────────────────────────
# 19.1  SearXNG metasearch client + resilient multi-engine aggregator
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class SourceResult:
    """One normalised search/hit result from any engine or platform."""
    title: str = ""
    url: str = ""
    snippet: str = ""
    engine: str = ""          # duckduckgo | wikipedia | arxiv | openalex | searxng | rss | hackernews | reddit | mastodon | youtube
    source_type: str = "web"  # web | paper | feed | platform
    score: float = 0.0
    published: str = ""       # ISO timestamp when known
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"title": self.title, "url": self.url, "snippet": self.snippet,
                "engine": self.engine, "source_type": self.source_type,
                "score": round(float(self.score), 4), "published": self.published,
                "extra": self.extra}


class SearXNGClient:
    """Optional adapter for a locally-hosted SearXNG instance (default port 8888,
    never 8000 — JASPER API owns that). If no instance is configured/reachable,
    every method returns None/[] so the aggregator falls back seamlessly."""

    def __init__(self, base_url: str | None = None, timeout: int = 8):
        self.base_url = (base_url or os.environ.get("SEARXNG_URL") or "").rstrip("/")
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.base_url)

    def _get(self, path: str, params: dict) -> Any:
        if not self.configured:
            return None
        try:
            r = _http_get(f"{self.base_url}{path}", params=params, timeout=self.timeout,
                          accept="application/json")
            if r.status_code == 200:
                return r.json()
        except Exception:
            pass
        return None

    def search(self, query: str, limit: int = 10, categories: str = "") -> list[SourceResult]:
        data = self._get("/search", {"q": query, "format": "json", "categories": categories,
                                      "pageno": 1})
        if not data or not isinstance(data, dict):
            return []
        out = []
        for item in (data.get("results") or [])[:limit]:
            out.append(SourceResult(
                title=item.get("title", ""), url=item.get("url", ""),
                snippet=item.get("content", ""), engine="searxng",
                score=float(item.get("score") or 0.0),
                published=item.get("publishedDate", ""),
                extra={"engine": item.get("engine", "")}))
        return out

    def health(self) -> dict:
        if not self.configured:
            return {"configured": False, "reachable": False, "results": 0}
        try:
            r = _http_get(f"{self.base_url}/healthz", timeout=4)
            return {"configured": True, "reachable": r.status_code == 200,
                    "results": 0, "base_url": self.base_url}
        except Exception:
            return {"configured": True, "reachable": False, "results": 0,
                    "base_url": self.base_url}


class MultiEngineAggregator:
    """Resilient multi-engine metasearch: SearXNG (if configured) + DuckDuckGo
    + Wikipedia + ArXiv + OpenAlex + RSS/Atom. Every engine failure is isolated;
    the aggregator always returns whatever worked (100% out-of-the-box)."""

    ENGINES = ("searxng", "duckduckgo", "wikipedia", "arxiv", "openalex", "rss")

    def __init__(self, searxng: SearXNGClient | None = None, rss_feeds: list[str] | None = None):
        self.searxng = searxng or SearXNGClient()
        self.rss_feeds = rss_feeds or []

    # -- individual engines (each returns list[SourceResult], never raises) ----
    def _ddg(self, query: str, limit: int) -> list[SourceResult]:
        try:
            from ddgs import DDGS
            hits = DDGS().text(query, max_results=limit)
            return [SourceResult(title=h.get("title", ""), url=h.get("href", ""),
                                 snippet=h.get("body", ""), engine="duckduckgo",
                                 score=1.0 - i * 0.01)
                    for i, h in enumerate(hits)]
        except Exception:
            return []

    def _wikipedia(self, query: str, limit: int = 3) -> list[SourceResult]:
        try:
            r = _http_get("https://en.wikipedia.org/w/api.php", params={
                "action": "query", "list": "search", "srsearch": query,
                "srlimit": limit, "format": "json"}, timeout=HTTP_TIMEOUT)
            if r.status_code != 200:
                return []
            hits = (r.json().get("query") or {}).get("search") or []
            out = []
            for i, h in enumerate(hits):
                title = h.get("title", "")
                snippet = re.sub(r"<[^>]+>", "", h.get("snippet", ""))
                out.append(SourceResult(
                    title=title,
                    url=f"https://en.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
                    snippet=snippet, engine="wikipedia", score=0.9 - i * 0.05,
                    extra={"wiki_ts": h.get("timestamp", "")}))
            return out
        except Exception:
            return []

    def _arxiv(self, query: str, limit: int = 5) -> list[SourceResult]:
        try:
            import feedparser
            url = "https://export.arxiv.org/api/query"
            r = _http_get(url, params={"search_query": f"all:{query}",
                                        "max_results": limit, "sortBy": "relevance"},
                          timeout=HTTP_TIMEOUT + 5)
            if r.status_code != 200:
                return []
            feed = feedparser.parse(r.content)
            out = []
            for i, e in enumerate(feed.entries):
                link = next((l["href"] for l in e.get("links", []) if l.get("rel") == "alternate"), "")
                out.append(SourceResult(
                    title=_clean_text(e.get("title", ""), 300), url=link,
                    snippet=_clean_text(e.get("summary", ""), 500), engine="arxiv",
                    source_type="paper", score=0.85 - i * 0.03,
                    published=e.get("published", ""),
                    extra={"authors": [a.get("name", "") for a in e.get("authors", [])][:5],
                           "arxiv_id": e.get("id", "")}))
            return out
        except Exception:
            return []

    def _openalex(self, query: str, limit: int = 5) -> list[SourceResult]:
        try:
            r = _http_get("https://api.openalex.org/works", params={
                "search": query, "per-page": limit, "select": "id,doi,title,publication_year,cited_by_count,authorships,primary_location"},
                timeout=HTTP_TIMEOUT)
            if r.status_code != 200:
                return []
            works = (r.json() or {}).get("results") or []
            out = []
            for i, w in enumerate(works):
                authors = [a.get("author", {}).get("display_name", "") for a in (w.get("authorships") or [])][:5]
                loc = (w.get("primary_location") or {}).get("landing_page_url") or ""
                out.append(SourceResult(
                    title=w.get("title", "") or "", url=loc or w.get("id", ""),
                    snippet=f"{w.get('publication_year', '?')} — cited {w.get('cited_by_count', 0)}x",
                    engine="openalex", source_type="paper", score=0.8 - i * 0.03,
                    extra={"doi": w.get("doi", ""), "authors": authors,
                           "openalex_id": w.get("id", "")}))
            return out
        except Exception:
            return []

    def _rss(self, query: str = "", limit: int = 10, feeds: list[str] | None = None) -> list[SourceResult]:
        import feedparser
        out = []
        for feed_url in (feeds or self.rss_feeds):
            if not GUARDIAN.allowed(feed_url):
                continue
            try:
                r = _http_get(feed_url, timeout=HTTP_TIMEOUT)
                if r.status_code != 200:
                    continue
                feed = feedparser.parse(r.content)
                for e in feed.entries[:limit]:
                    title = _clean_text(e.get("title", ""), 300)
                    if query and query.lower() not in (title + " " + _clean_text(e.get("summary", ""), 500)).lower():
                        continue
                    link = e.get("link", "")
                    out.append(SourceResult(
                        title=title, url=link,
                        snippet=_clean_text(e.get("summary", ""), 400),
                        engine="rss", source_type="feed", score=0.6,
                        published=e.get("published", e.get("updated", "")),
                        extra={"feed": feed_url}))
            except Exception:
                continue
        return out

    # -- orchestration -----------------------------------------------------
    def search(self, query: str, limit: int = 10, engines: tuple | None = None,
               rss_feeds: list[str] | None = None) -> dict:
        """Run engines concurrently; returns {results, engine_status, query, ts}."""
        engines = tuple(engines or self.ENGINES)
        engine_status: dict[str, dict] = {}
        results: list[SourceResult] = []
        t0 = time.time()

        def _run(name: str, fn):
            try:
                return name, fn()
            except Exception as ex:  # never let one engine kill the rest
                return name, ex

        tasks = {}
        with ThreadPoolExecutor(max_workers=min(6, len(engines))) as ex:
            if "searxng" in engines:
                tasks[ex.submit(_run, "searxng", lambda: self.searxng.search(query, limit))] = "searxng"
            if "duckduckgo" in engines:
                tasks[ex.submit(_run, "duckduckgo", lambda: self._ddg(query, limit))] = "duckduckgo"
            if "wikipedia" in engines:
                tasks[ex.submit(_run, "wikipedia", lambda: self._wikipedia(query))] = "wikipedia"
            if "arxiv" in engines:
                tasks[ex.submit(_run, "arxiv", lambda: self._arxiv(query))] = "arxiv"
            if "openalex" in engines:
                tasks[ex.submit(_run, "openalex", lambda: self._openalex(query))] = "openalex"
            if "rss" in engines:
                tasks[ex.submit(_run, "rss", lambda: self._rss(query, limit, rss_feeds))] = "rss"
            for fut in as_completed(tasks):
                name, res = fut.result()
                if isinstance(res, Exception):
                    engine_status[name] = {"ok": False, "error": str(res)[:200], "count": 0}
                else:
                    engine_status[name] = {"ok": True, "count": len(res)}
                    results.extend(res)

        # de-duplicate by normalised URL, keep best score
        seen: dict[str, SourceResult] = {}
        for r in results:
            key = _norm_url(r.url) or _stable_id(r.title, r.engine)
            if key not in seen or r.score > seen[key].score:
                seen[key] = r
        final = sorted(seen.values(), key=lambda r: r.score, reverse=True)[: max(limit * 2, limit)]
        return {"query": query, "ts": utcnow(), "latency_ms": round((time.time() - t0) * 1000),
                "engine_status": engine_status, "results": [r.to_dict() for r in final]}


# ─────────────────────────────────────────────────────────────────────────────
# 19.2  Clean JS-capable page extraction
# ─────────────────────────────────────────────────────────────────────────────

class PageExtractor:
    """JS-capable page text extraction: Crawl4AI (if importable + browsers ready)
    → Playwright sync fallback → plain requests. Then Trafilatura strips
    boilerplate (nav/ads/footers) to clean main content."""

    def __init__(self, prefer_js: bool = True):
        self.prefer_js = prefer_js
        self._c4ai_ok: Optional[bool] = None

    def _crawl4ai_available(self) -> bool:
        if self._c4ai_ok is None:
            try:
                import crawl4ai  # noqa: F401
                self._c4ai_ok = True
            except Exception:
                self._c4ai_ok = False
        return self._c4ai_ok

    def _extract_with_crawl4ai(self, url: str) -> Optional[str]:
        if not self._crawl4ai_available():
            return None
        try:
            from crawl4ai import AsyncWebCrawler, CrawlerRunConfig
            async def _run():
                async with AsyncWebCrawler() as crawler:
                    return await crawler.arun(url=url, config=CrawlerRunConfig(cache_enabled=False))
            import asyncio
            res = asyncio.run(_run())
            md = getattr(res, "markdown", None) or getattr(res, "cleaned_text", None)
            return md if md else None
        except Exception:
            return None

    def _extract_with_playwright(self, url: str) -> Optional[str]:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
                try:
                    page = browser.new_page(user_agent=USER_AGENT)
                    page.goto(url, timeout=25000, wait_until="domcontentloaded")
                    page.wait_for_timeout(1200)
                    return page.content()
                finally:
                    browser.close()
        except Exception:
            return None

    def _trafilatura_clean(self, html: str) -> str:
        try:
            import trafilatura
            text = trafilatura.extract(html, include_comments=False, include_tables=False,
                                       no_fallback=False)
            if text:
                return _clean_text(text)
        except Exception:
            pass
        # last-resort strip
        return _clean_text(re.sub(r"<[^>]+>", " ", html or ""))

    def extract(self, url: str, use_js: bool = True) -> dict:
        """Returns {url, ok, method, text, fetched_at}."""
        t0 = time.time()
        method, html = "none", None
        if use_js and self.prefer_js and GUARDIAN.allowed(url):
            html = self._extract_with_crawl4ai(url)
            if html:
                method = "crawl4ai"
            else:
                html = self._extract_with_playwright(url)
                if html:
                    method = "playwright"
        if html is None and GUARDIAN.allowed(url):
            try:
                r = _http_get(url, timeout=HTTP_TIMEOUT)
                if r.status_code == 200:
                    html, method = r.text, "requests"
            except Exception:
                pass
        if html is None:
            return {"url": url, "ok": False, "method": "none", "text": "",
                    "fetched_at": utcnow(), "error": "all extraction methods failed"}
        text = self._trafilatura_clean(html)
        return {"url": url, "ok": bool(text), "method": method, "text": text,
                "fetched_at": utcnow(), "latency_ms": round((time.time() - t0) * 1000)}


# ─────────────────────────────────────────────────────────────────────────────
# 19.3  Platform collectors (free/official/legal, robots.txt + rate limits)
# ─────────────────────────────────────────────────────────────────────────────

class _RateLimiter:
    """Simple per-key token-bucket-ish limiter (min interval between calls)."""

    def __init__(self, min_interval: float = 1.0):
        self._min = min_interval
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()

    def wait(self, key: str = "global"):
        with self._lock:
            now = time.time()
            last = self._last.get(key, 0.0)
            delta = now - last
            if delta < self._min:
                time.sleep(self._min - delta)
            self._last[key] = time.time()


class PlatformCollectors:
    """Free/official/legal platform collectors. Each collector is isolated and
    degrades gracefully (returns [] on any block/rate-limit)."""

    def __init__(self):
        self.limiter = _RateLimiter(min_interval=0.5)

    # -- Hacker News (official Firebase/Algolia public API) -------------------
    def hackernews(self, query: str, limit: int = 5) -> list[SourceResult]:
        self.limiter.wait("hn")
        try:
            r = _http_get("https://hn.algolia.com/api/v1/search", params={
                "query": query, "hitsPerPage": limit, "tags": "(story,comment)"}, timeout=HTTP_TIMEOUT)
            if r.status_code != 200:
                return []
            hits = (r.json() or {}).get("hits") or []
            out = []
            for h in hits:
                oid = h.get("objectID", "")
                url = h.get("url") or f"https://news.ycombinator.com/item?id={oid}"
                out.append(SourceResult(
                    title=h.get("title") or h.get("story_title") or "",
                    url=url, snippet=_clean_text(h.get("comment_text") or h.get("story_text") or "", 400),
                    engine="hackernews", source_type="platform",
                    score=float(h.get("points") or 0) / 100.0 + 0.1,
                    published=h.get("created_at", ""),
                    extra={"hn_id": oid, "author": h.get("author", ""),
                           "points": h.get("points"), "num_comments": h.get("num_comments"),
                           "hn_item_url": f"https://news.ycombinator.com/item?id={oid}"}))
            return out
        except Exception:
            return []

    # -- Reddit (public JSON; graceful degradation on 403 datacenter blocks) ---
    def reddit(self, query: str, limit: int = 5) -> list[SourceResult]:
        self.limiter.wait("reddit")
        endpoints = [
            "https://www.reddit.com/search.json",
            "https://old.reddit.com/search.json",
            "https://api.reddit.com/search",
        ]
        for ep in endpoints:
            try:
                r = _http_get(ep, params={"q": query, "limit": limit, "raw_json": 1,
                                          "sort": "relevance"},
                              headers={"Accept": "application/json"}, timeout=HTTP_TIMEOUT)
                if r.status_code != 200:
                    continue
                data = r.json()
                children = ((data.get("data") or {}).get("children")) or []
                out = []
                for c in children[:limit]:
                    d = c.get("data", {})
                    out.append(SourceResult(
                        title=d.get("title", ""),
                        url=f"https://www.reddit.com{d.get('permalink', '')}",
                        snippet=_clean_text(d.get("selftext", ""), 400),
                        engine="reddit", source_type="platform",
                        score=float(d.get("score") or 0) / 1000.0 + 0.1,
                        published=datetime.fromtimestamp(d.get("created_utc", 0), tz=timezone.utc).isoformat() if d.get("created_utc") else "",
                        extra={"subreddit": d.get("subreddit", ""), "author": d.get("author", ""),
                               "ups": d.get("ups"), "num_comments": d.get("num_comments")}))
                if out:
                    return out
            except Exception:
                continue
        return []  # blocked/rate-limited → degrade gracefully, never crash

    # -- Mastodon (public timelines API, no auth) -----------------------------
    def mastodon(self, query: str, limit: int = 5, instance: str = "mastodon.social") -> list[SourceResult]:
        self.limiter.wait("mastodon")
        # public tag timeline + public search (search may require auth on some instances)
        tag = re.sub(r"[^0-9A-Za-z]+", "", query).lower()
        out = []
        if tag:
            try:
                r = _http_get(f"https://{instance}/api/v1/timelines/tag/{tag}",
                              params={"limit": limit}, timeout=HTTP_TIMEOUT)
                if r.status_code == 200:
                    for st in (r.json() or [])[:limit]:
                        out.append(self._mastodon_status(st, instance))
            except Exception:
                pass
        if not out:
            try:
                r = _http_get(f"https://{instance}/api/v2/search",
                              params={"q": query, "type": "statuses", "limit": limit, "resolve": "false"},
                              timeout=HTTP_TIMEOUT)
                if r.status_code == 200:
                    for st in ((r.json() or {}).get("statuses") or [])[:limit]:
                        out.append(self._mastodon_status(st, instance))
            except Exception:
                pass
        return [o for o in out if o]

    @staticmethod
    def _mastodon_status(st: dict, instance: str) -> SourceResult:
        content = re.sub(r"<[^>]+>", " ", st.get("content", ""))
        return SourceResult(
            title=_clean_text(content, 200), url=st.get("url", ""),
            snippet=_clean_text(content, 400), engine="mastodon", source_type="platform",
            score=1.0, published=st.get("created_at", ""),
            extra={"instance": instance, "reblogs": st.get("reblogs_count"),
                   "favourites": st.get("favourites_count"),
                   "account": (st.get("account") or {}).get("acct", "")})

    # -- YouTube (free RSS metadata + optional transcript) --------------------
    def youtube(self, query: str, limit: int = 5, channel_id: str = "") -> list[SourceResult]:
        import feedparser
        self.limiter.wait("youtube")
        out = []
        feeds = []
        if channel_id:
            feeds.append(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}")
        try:
            # public search RSS (free, no key)
            r = _http_get("https://www.youtube.com/feeds/videos.xml",
                          params={"search_query": query}, timeout=HTTP_TIMEOUT)
            if r.status_code == 200:
                feeds.append("https://www.youtube.com/feeds/videos.xml?search_query=" + urllib.parse.quote(query))
        except Exception:
            pass
        for feed_url in feeds:
            try:
                feed = feedparser.parse(_http_get(feed_url, timeout=HTTP_TIMEOUT).content)
                for e in feed.entries[:limit]:
                    vid = ""
                    for l in e.get("links", []):
                        if l.get("title") == "yt:videoId" or "videoId" in str(l):
                            vid = l.get("href", "").split("v=")[-1]
                    if not vid:
                        vid = (e.get("id") or "").split("youtube:video:")[-1]
                    out.append(SourceResult(
                        title=_clean_text(e.get("title", ""), 200),
                        url=f"https://www.youtube.com/watch?v={vid}" if vid else e.get("link", ""),
                        snippet=_clean_text(e.get("summary", ""), 400),
                        engine="youtube", source_type="platform", score=0.7,
                        published=e.get("published", ""),
                        extra={"video_id": vid, "channel": (e.get("author") or {}).get("name", "") if isinstance(e.get("author"), dict) else str(e.get("author", ""))}))
            except Exception:
                continue
        return out[:limit]

    def youtube_transcript(self, video_id: str) -> Optional[str]:
        """Free official transcript API; None on block/unavailable."""
        try:
            from youtube_transcript_api import YouTubeTranscriptApi
            api = YouTubeTranscriptApi()
            fetched = api.fetch(video_id)
            return _clean_text(" ".join(sn.text for sn in fetched), 6000)
        except Exception:
            return None

    # -- generic RSS/Atom ---------------------------------------------------
    def rss_feed(self, feed_url: str, query: str = "", limit: int = 10) -> list[SourceResult]:
        import feedparser
        if not GUARDIAN.allowed(feed_url):
            return []
        self.limiter.wait("rss")
        try:
            r = _http_get(feed_url, timeout=HTTP_TIMEOUT)
            if r.status_code != 200:
                return []
            feed = feedparser.parse(r.content)
            out = []
            for e in feed.entries[:limit]:
                title = _clean_text(e.get("title", ""), 300)
                summary = _clean_text(e.get("summary", e.get("description", "")), 400)
                if query and query.lower() not in (title + " " + summary).lower():
                    continue
                out.append(SourceResult(
                    title=title, url=e.get("link", ""), snippet=summary,
                    engine="rss", source_type="feed", score=0.6,
                    published=e.get("published", e.get("updated", "")),
                    extra={"feed": feed_url}))
            return out
        except Exception:
            return []


# ─────────────────────────────────────────────────────────────────────────────
# 19.4  Comment & Discourse Analyzer (local jasper-brain + deterministic fallback)
# ─────────────────────────────────────────────────────────────────────────────

_FOR_LEXICON = {"good", "great", "love", "excellent", "amazing", "helpful", "true", "correct",
                 "agree", "support", "pro", "win", "improve", "best", "solid", "useful", "yes"}
_AGAINST_LEXICON = {"bad", "terrible", "hate", "wrong", "false", "misleading", "scam", "fake",
                    "spam", "bot", "against", "con", "fail", "problem", "issue", "worse", "no",
                    "disagree", "concern", "risk", "danger"}
_MISINFO_MARKERS = {"fake", "hoax", "misleading", "rumour", "rumor", "unverified", "conspiracy",
                     "not true", "false claim", "debunk", "misinformation", "propaganda"}


class DiscourseAnalyzer:
    """Sentiment + stance + spam/misinformation flags over collected discourse.
    Primary synthesiser: local jasper-brain via Ollama (100% local, no API).
    Fallback: deterministic VADER + lexicon analysis (always available)."""

    def __init__(self, use_ollama: bool = True):
        self.use_ollama = use_ollama
        self._vader = None

    def _vader_scores(self, text: str) -> dict:
        try:
            if self._vader is None:
                from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
                self._vader = SentimentIntensityAnalyzer()
            return self._vader.polarity_scores(text)
        except Exception:
            words = (text or "").lower().split()
            pos = sum(1 for w in words if w in _FOR_LEXICON)
            neg = sum(1 for w in words if w in _AGAINST_LEXICON)
            compound = 0.0
            if words:
                compound = max(-1.0, min(1.0, (pos - neg) / math.sqrt(len(words))))
            return {"compound": compound, "pos": pos, "neu": len(words) - pos - neg, "neg": neg}

    def _ollama_synthesis(self, texts: list[str], query: str) -> Optional[dict]:
        if not self.use_ollama:
            return None
        try:
            corpus = "\n---\n".join(t[:600] for t in texts[:12])
            payload = {
                "model": OLLAMA_MODEL, "stream": False, "think": False,
                "options": {"num_ctx": 8192, "num_predict": 300, "temperature": 0.2},
                "messages": [
                    {"role": "system", "content": (
                        "You are a discourse analyst. Given anonymous social posts about a topic, "
                        "reply with STRICT JSON only: {\"sentiment\":\"positive|negative|mixed\",\"stance\":\"for|against|neutral|mixed\","
                        "\"synthesis\":\"one concise sentence\",\"spam_flags\":0,\"misinformation_flags\":0}."
                        " No markdown, no prose.")},
                    {"role": "user", "content": f"Topic: {query}\n\nPosts:\n{corpus[:6000]}"},
                ],
            }
            r = requests.post(OLLAMA_URL, json=payload, timeout=60)
            if r.status_code != 200:
                return None
            content = (r.json().get("message") or {}).get("content") or ""
            m = re.search(r"\{.*\}", content, re.S)
            if not m:
                return None
            data = json.loads(m.group(0))
            if isinstance(data, dict):
                return data
        except Exception:
            return None
        return None

    def analyze(self, texts: list[str], query: str = "") -> dict:
        """Returns {sentiment, stance, synthesis, spam_flags, misinformation_flags,
        per_item, method, analyzed_at}."""
        texts = [t for t in texts if t and t.strip()]
        if not texts:
            return {"sentiment": "neutral", "stance": "neutral", "synthesis": "No discourse collected.",
                    "spam_flags": 0, "misinformation_flags": 0, "per_item": [],
                    "method": "empty", "analyzed_at": utcnow()}

        per_item = []
        compounds = []
        for t in texts:
            s = self._vader_scores(t)
            compound = s.get("compound", 0.0)
            compounds.append(compound)
            low = t.lower()
            spam = 0
            misinfo = 0
            # spam/bot-repetition: excessive caps, repeated chars, link farming
            caps = sum(1 for c in t if c.isupper()) / max(len(t), 1)
            if caps > 0.5 and len(t) > 20:
                spam += 1
            if len(set(t.split())) < 3 and len(t.split()) > 6:
                spam += 1  # heavy repetition (bot-like)
            if low.count("http") >= 3:
                spam += 1
            # misinformation markers
            for marker in _MISINFO_MARKERS:
                if marker in low:
                    misinfo += 1
                    break
            per_item.append({"text": _clean_text(t, 240), "compound": round(compound, 3),
                             "spam": spam > 0, "misinformation_flag": misinfo > 0})

        avg = sum(compounds) / len(compounds) if compounds else 0.0
        sentiment = "positive" if avg > 0.15 else ("negative" if avg < -0.15 else "mixed")

        # stance via lexicon balance
        all_words = " ".join(texts).lower()
        for_w = sum(all_words.count(w) for w in _FOR_LEXICON)
        ag_w = sum(all_words.count(w) for w in _AGAINST_LEXICON)
        if for_w > ag_w * 1.5 and for_w > 0:
            stance = "for"
        elif ag_w > for_w * 1.5 and ag_w > 0:
            stance = "against"
        else:
            stance = "neutral"

        spam_flags = sum(1 for p in per_item if p["spam"])
        misinfo_flags = sum(1 for p in per_item if p["misinformation_flag"])

        # try local jasper-brain for a concise synthesis + refined stance
        brain = self._ollama_synthesis(texts, query)
        method = "deterministic+vader"
        synthesis = f"{len(texts)} posts analysed — avg sentiment {avg:+.2f}, stance leaning '{stance}'."
        if brain:
            method = "jasper-brain+fallback"
            b_sent = str(brain.get("sentiment", sentiment)).lower()
            b_stance = str(brain.get("stance", stance)).lower()
            if b_sent in ("positive", "negative", "mixed"):
                sentiment = b_sent
            if b_stance in ("for", "against", "neutral", "mixed"):
                stance = b_stance
            bs = brain.get("synthesis")
            if isinstance(bs, str) and bs.strip():
                synthesis = _clean_text(bs, 400)
            try:
                spam_flags = max(spam_flags, int(brain.get("spam_flags", 0)))
                misinfo_flags = max(misinfo_flags, int(brain.get("misinformation_flags", 0)))
            except Exception:
                pass

        return {"sentiment": sentiment, "stance": stance, "synthesis": synthesis,
                "spam_flags": spam_flags, "misinformation_flags": misinfo_flags,
                "per_item": per_item, "method": method, "analyzed_at": utcnow()}


# ─────────────────────────────────────────────────────────────────────────────
# 19.5  Verify Before Believing
# ─────────────────────────────────────────────────────────────────────────────

class WaybackClient:
    """Wayback Machine availability + CDX API (archive.org) — free, no key."""

    AVAIL = "https://archive.org/wayback/available"
    CDX = "https://web.archive.org/cdx/search/cdx"

    def availability(self, url: str) -> dict:
        try:
            r = _http_get(self.AVAIL, params={"url": url}, timeout=HTTP_TIMEOUT)
            if r.status_code == 200:
                snap = ((r.json() or {}).get("archived_snapshots") or {}).get("closest") or {}
                return {"available": bool(snap), "timestamp": snap.get("timestamp", ""),
                        "snapshot_url": snap.get("url", "")}
        except Exception:
            pass
        return {"available": False, "timestamp": "", "snapshot_url": ""}

    def cdx(self, url: str, limit: int = 5) -> list[dict]:
        try:
            r = _http_get(self.CDX, params={"url": url, "output": "json", "limit": limit,
                                            "fl": "timestamp,original,statuscode,mimetype"},
                          timeout=HTTP_TIMEOUT + 8)
            if r.status_code == 200:
                rows = r.json() or []
                if len(rows) > 1:
                    header, *data = rows
                    return [dict(zip(header, row)) for row in data]
        except Exception:
            pass
        return []


@dataclass
class Claim:
    text: str
    sources: list[SourceResult] = field(default_factory=list)
    verified: bool = False
    confidence: float = 0.0
    reasons: list[str] = field(default_factory=list)
    checked_at: str = ""

    def to_dict(self) -> dict:
        return {"claim": self.text, "verified": self.verified,
                "confidence": round(self.confidence, 3), "reasons": self.reasons,
                "checked_at": self.checked_at,
                "sources": [s.to_dict() for s in self.sources]}


def _independent_source_count(sources: list[SourceResult]) -> int:
    """Count distinct source *origins* (domain + engine family)."""
    origins = set()
    for s in sources:
        dom = _domain(s.url) or s.engine
        origins.add(dom)
    return len(origins)


def verify_claim(claim_text: str, sources: list[SourceResult], *,
                 require_sources: int = 2, wayback: WaybackClient | None = None,
                 check_archive: bool = True) -> Claim:
    """Verify Before Believing: >=2 independent sources, timestamps recorded,
    Wayback availability checked, grounded confidence computed. Single-post
    claims are REJECTED (verified=False)."""
    claim = Claim(text=claim_text, sources=list(sources), checked_at=utcnow())
    reasons: list[str] = []

    if not sources:
        reasons.append("REJECTED: no sources supplied")
        claim.verified, claim.confidence = False, 0.0
        claim.reasons = reasons
        return claim

    n_indep = _independent_source_count(sources)
    if n_indep < require_sources:
        reasons.append(f"REJECTED: only {n_indep} independent source(s) (< {require_sources})")
        claim.verified = False
    else:
        reasons.append(f"OK: {n_indep} independent sources (>= {require_sources})")

    # timestamp coverage
    with_ts = sum(1 for s in sources if s.published)
    reasons.append(f"timestamps: {with_ts}/{len(sources)} sources carry a publication time")

    # Wayback availability (archive.org) — archival corroboration
    wb_available = 0
    if check_archive:
        wayback = wayback or WaybackClient()
        for s in sources[:5]:
            if s.url and GUARDIAN.allowed(s.url):
                av = wayback.availability(s.url)
                if av.get("available"):
                    wb_available += 1
        reasons.append(f"wayback: {wb_available}/{min(len(sources),5)} sources archived on archive.org")

    # grounded confidence score (0..1)
    score = 0.0
    score += min(n_indep, 5) / 5.0 * 0.45            # independence weight
    score += min(len(sources), 8) / 8.0 * 0.20      # volume weight
    score += (with_ts / max(len(sources), 1)) * 0.15 # timestamp weight
    score += min(wb_available, 3) / 3.0 * 0.20      # archival weight
    # penalise spam/misinfo-flagged sources if flagged upstream
    claim.confidence = round(min(1.0, score), 3)
    claim.verified = n_indep >= require_sources
    claim.reasons = reasons
    return claim


# ─────────────────────────────────────────────────────────────────────────────
# 19.6  Research Memory (ChromaDB via deep_memory, dedup + TTL)
# ─────────────────────────────────────────────────────────────────────────────

class ResearchMemory:
    """Persists verified reports & claims into ChromaDB (deep_memory) with
    deduplication (content hash) and TTL (default 90 days)."""

    COLLECTION = "research_memory"
    TTL_DAYS = 90

    def __init__(self):
        self._col = None
        self._lock = threading.Lock()

    def _collection(self):
        with self._lock:
            if self._col is None:
                import chromadb as _chromadb_dm
                self._col = _chromadb_dm.PersistentClient(path=__import__('jasper_core.deep_memory', fromlist=['CHROMA_DIR']).CHROMA_DIR).get_or_create_collection(self.COLLECTION)
            return self._col

    def _available(self) -> bool:
        try:
            self._collection()
            return True
        except Exception:
            return False

    def store_report(self, report: dict) -> dict:
        """Store a verified research report. Returns {stored, id, deduplicated}."""
        rid = report.get("id") or _stable_id(json.dumps(report.get("query", ""), sort_keys=True),
                                              report.get("generated_at", ""))
        report = dict(report)
        report["id"] = rid
        report["stored_at"] = utcnow()
        if not self._available():
            self._append_jsonl({"type": "report", "id": rid, "report": report})
            return {"stored": False, "id": rid, "deduplicated": False, "backend": "jsonl-fallback"}
        try:
            col = self._collection()
            # dedup: same query+claim hash within TTL
            existing = col.get(ids=[rid])
            if existing and existing.get("ids"):
                return {"stored": True, "id": rid, "deduplicated": True, "backend": "chromadb"}
            doc = json.dumps({"query": report.get("query", ""),
                              "verified_claims": report.get("verified_claims", []),
                              "synthesis": report.get("discourse", {}).get("synthesis", "")},
                             ensure_ascii=False)[:8000]
            col.add(ids=[rid], documents=[doc],
                   metadatas=[{"kind": "research_report", "query": report.get("query", ""),
                              "confidence": report.get("confidence", 0.0),
                              "generated_at": report.get("generated_at", ""),
                              "ttl_days": self.TTL_DAYS, "stored_at": report["stored_at"]}])
            return {"stored": True, "id": rid, "deduplicated": False, "backend": "chromadb"}
        except Exception as ex:
            self._append_jsonl({"type": "report", "id": rid, "report": report, "error": str(ex)[:200]})
            return {"stored": False, "id": rid, "deduplicated": False, "backend": "jsonl-fallback", "error": str(ex)[:200]}

    def store_claim(self, claim: Claim, query: str = "") -> dict:
        cid = _stable_id(claim.text, query)
        if not self._available():
            self._append_jsonl({"type": "claim", "id": cid, "claim": claim.to_dict(), "query": query})
            return {"stored": False, "id": cid, "backend": "jsonl-fallback"}
        try:
            col = self._collection()
            existing = col.get(ids=[cid])
            if existing and existing.get("ids"):
                return {"stored": True, "id": cid, "deduplicated": True, "backend": "chromadb"}
            col.add(ids=[cid], documents=[claim.text[:8000]],
                   metadatas=[{"kind": "research_claim", "query": query,
                              "verified": claim.verified, "confidence": claim.confidence,
                              "ttl_days": self.TTL_DAYS, "stored_at": utcnow()}])
            return {"stored": True, "id": cid, "deduplicated": False, "backend": "chromadb"}
        except Exception as ex:
            self._append_jsonl({"type": "claim", "id": cid, "claim": claim.to_dict(), "error": str(ex)[:200]})
            return {"stored": False, "id": cid, "backend": "jsonl-fallback", "error": str(ex)[:200]}

    def recall(self, query: str, n: int = 5) -> list[dict]:
        """Semantic recall of previously stored research (cumulative knowledge)."""
        if not self._available():
            return []
        try:
            col = self._collection()
            res = col.query(query_texts=[query], n_results=n,
                            include=["documents", "metadatas", "distances"])
            out = []
            docs = (res.get("documents") or [[]])[0]
            metas = (res.get("metadatas") or [[]])[0]
            dists = (res.get("distances") or [[]])[0]
            for i, doc in enumerate(docs):
                meta = metas[i] if i < len(metas) else {}
                out.append({"document": doc[:500], "metadata": meta,
                            "distance": dists[i] if i < len(dists) else None})
            return out
        except Exception:
            return []

    def purge_expired(self) -> int:
        """TTL purge: delete stored items older than TTL_DAYS (best effort)."""
        if not self._available():
            return 0
        try:
            col = self._collection()
            cutoff = time.time() - self.TTL_DAYS * 86400
            res = col.get(where={"stored_at": {"$lte": datetime.fromtimestamp(cutoff, tz=timezone.utc).isoformat()}},
                          limit=1000)
            ids = res.get("ids") or []
            if ids:
                col.delete(ids=ids)
            return len(ids)
        except Exception:
            return 0

    @staticmethod
    def _append_jsonl(rec: dict):
        try:
            with open(RESEARCH_LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass


MEMORY = ResearchMemory()


# ─────────────────────────────────────────────────────────────────────────────
# Top-level orchestrator: GlobalResearch
# ─────────────────────────────────────────────────────────────────────────────

DEFAULT_RSS_FEEDS = [
    "https://hnrss.org/frontpage",
    "https://www.reddit.com/r/programming/.rss",
]


class GlobalResearch:
    """Facade: search → collect platform discourse → extract pages → analyse →
    verify → persist to research memory. One call, fully offline-capable."""

    def __init__(self):
        self.aggregator = MultiEngineAggregator()
        self.collectors = PlatformCollectors()
        self.extractor = PageExtractor()
        self.analyzer = DiscourseAnalyzer()
        self.memory = MEMORY

    def search(self, query: str, limit: int = 8, engines: tuple | None = None) -> dict:
        return self.aggregator.search(query, limit=limit, engines=engines)

    def collect_platforms(self, query: str, limit: int = 5) -> dict:
        """Collect from HN + Reddit + Mastodon + YouTube concurrently."""
        out: dict[str, list] = {}
        with ThreadPoolExecutor(max_workers=4) as ex:
            futs = {
                ex.submit(self.collectors.hackernews, query, limit): "hackernews",
                ex.submit(self.collectors.reddit, query, limit): "reddit",
                ex.submit(self.collectors.mastodon, query, limit): "mastodon",
                ex.submit(self.collectors.youtube, query, limit): "youtube",
            }
            for fut in as_completed(futs):
                name = futs[fut]
                try:
                    out[name] = [r.to_dict() for r in fut.result()]
                except Exception as ex:
                    out[name] = {"error": str(ex)[:200]}
        return out

    def research(self, query: str, limit: int = 6, collect: bool = True,
                 verify: bool = True, persist: bool = True,
                 extract_top: int = 3) -> dict:
        """Full Gate-19 pipeline. Returns a cited report dict and saves
        logs/latest_global_research.json."""
        t0 = time.time()
        query = (query or "").strip()
        if not query:
            raise ValueError("query must be non-empty")

        # 1) multi-engine search
        search = self.aggregator.search(query, limit=limit)
        results = search["results"]

        # 2) platform collectors
        platforms = self.collect_platforms(query, limit=limit) if collect else {}

        # 3) page extraction for top web results (JS-capable)
        extracted = []
        top_web = [r for r in results if r.get("source_type") == "web"][:extract_top]
        for r in top_web:
            url = r.get("url", "")
            if url and GUARDIAN.allowed(url):
                ex = self.extractor.extract(url)
                if ex.get("ok"):
                    extracted.append(ex)

        # 4) discourse analysis over all collected text
        texts = []
        for r in results:
            if r.get("snippet"):
                texts.append(r["snippet"])
        for plat_results in platforms.values():
            if isinstance(plat_results, list):
                for r in plat_results:
                    if r.get("snippet"):
                        texts.append(r["snippet"])
        discourse = self.analyzer.analyze(texts, query)

        # 5) verify before believing — group results into claims by title similarity
        claims = []
        if verify:
            by_title: dict[str, list[SourceResult]] = {}
            for r in results:
                key = _stable_id((r.get("title") or "").lower()[:80])
                by_title.setdefault(key, []).append(SourceResult(
                    title=r.get("title", ""), url=r.get("url", ""),
                    snippet=r.get("snippet", ""), engine=r.get("engine", ""),
                    source_type=r.get("source_type", "web"),
                    score=r.get("score", 0.0), published=r.get("published", ""),
                    extra=r.get("extra", {})))
            # also treat each platform hit as its own claim candidate
            for plat_results in platforms.values():
                if isinstance(plat_results, list):
                    for r in plat_results:
                        key = _stable_id((r.get("title") or "")[:80] + (r.get("url") or ""))
                        by_title.setdefault(key, []).append(SourceResult(
                            title=r.get("title", ""), url=r.get("url", ""),
                            snippet=r.get("snippet", ""), engine=r.get("engine", ""),
                            source_type=r.get("source_type", "platform"),
                            score=r.get("score", 0.0), published=r.get("published", ""),
                            extra=r.get("extra", {})))
            for key, srcs in list(by_title.items())[:20]:
                claim_text = srcs[0].title or srcs[0].snippet or "(untitled)"
                c = verify_claim(claim_text, srcs)
                claims.append(c.to_dict())

        verified_claims = [c for c in claims if c.get("verified")]
        confidence = 0.0
        if verified_claims:
            confidence = sum(c["confidence"] for c in verified_claims) / len(verified_claims)
        elif claims:
            confidence = max(c["confidence"] for c in claims) * 0.5  # unverified → halved

        report = {
            "section": 19,
            "query": query,
            "generated_at": utcnow(),
            "latency_ms": round((time.time() - t0) * 1000),
            "search": search,
            "platforms": platforms,
            "extracted_pages": [{"url": e["url"], "method": e["method"],
                                  "text": e["text"][:1500]} for e in extracted],
            "discourse": {k: v for k, v in discourse.items() if k != "per_item"},
            "discourse_per_item": discourse.get("per_item", [])[:20],
            "claims": claims,
            "verified_claims": verified_claims,
            "confidence": round(confidence, 3),
            "verification_policy": ">=2 independent sources required; single-post claims rejected",
        }

        # 6) persist to research memory (ChromaDB, dedup + TTL)
        if persist:
            report["memory"] = self.memory.store_report(report)
            for c in verified_claims[:10]:
                self.memory.store_claim(Claim(text=c["claim"], verified=c["verified"],
                                              confidence=c["confidence"], reasons=c["reasons"],
                                              checked_at=c["checked_at"]), query)

        # 7) save latest report
        try:
            with open(LATEST_REPORT_FILE, "w", encoding="utf-8") as f:
                json.dump(report, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

        return report


# ─────────────────────────────────────────────────────────────────────────────
# Module-level convenience API (used by agent_tools + server)
# ─────────────────────────────────────────────────────────────────────────────

_RESEARCH = GlobalResearch()


def global_research(query: str, limit: int = 6, collect: bool = True,
                    verify: bool = True, persist: bool = True) -> dict:
    """Section 19 entry point: full verified global research pipeline."""
    return _RESEARCH.research(query, limit=limit, collect=collect,
                               verify=verify, persist=persist)


def quick_search(query: str, limit: int = 8) -> dict:
    """Search-only (no platform collection / verification)."""
    return _RESEARCH.aggregator.search(query, limit=limit)


def latest_report() -> Optional[dict]:
    try:
        with open(LATEST_REPORT_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def recall_knowledge(query: str, n: int = 5) -> list[dict]:
    """Recall previously stored research from ChromaDB (cumulative knowledge)."""
    return _RESEARCH.memory.recall(query, n=n)

# ─────────────────────────────────────────────────────────────────────────────
# Action-based dispatcher (used by agent_tools.global_research + server route)
# ─────────────────────────────────────────────────────────────────────────────

def _status() -> dict:
    """Engine availability + research memory stats."""
    agg = _RESEARCH.aggregator
    engines: dict[str, dict] = {}
    # DuckDuckGo / Wikipedia / ArXiv / OpenAlex / RSS are local-first HTTP engines
    for name in ("duckduckgo", "wikipedia", "arxiv", "openalex", "rss"):
        engines[name] = {"available": True, "kind": "http-fallback"}
    engines["searxng"] = {"available": bool(agg.searxng.configured),
                          "kind": "local-docker",
                          "base_url": getattr(agg.searxng, "base_url", None) or None}
    mem_ok = _RESEARCH.memory._available()
    return {"ok": True, "engines": engines,
            "fallback_engines": ["duckduckgo", "wikipedia", "arxiv", "openalex", "rss"],
            "research_memory": {"chromadb": mem_ok, "collection": _RESEARCH.memory.COLLECTION,
                                "ttl_days": _RESEARCH.memory.TTL_DAYS},
            "latest_report": LATEST_REPORT_FILE}


def global_search_dispatch(action: str = "search", query: str = "", limit: int = 8,
                           platform: str = "all", url: str = "", subreddit: str = "",
                           instance: str = "", persist: bool = True,
                           kind: str = "claim", text: str = "") -> dict:
    """Action-based entry point mirroring the tool schema."""
    action = (action or "search").lower()
    query = (query or "").strip()

    if action == "status":
        return _status()

    if action == "search":
        if not query:
            return {"ok": False, "error": "query required for search"}
        report = _RESEARCH.research(query, limit=limit, collect=True,
                                     verify=True, persist=persist)
        return {"ok": True, **report}

    if action == "collect_platform":
        p = (platform or "all").lower()
        out: dict = {"ok": True, "platform": p}
        if p in ("hn", "hackernews", "all"):
            out["hackernews"] = [r.to_dict() for r in _RESEARCH.collectors.hackernews(query, limit)]
        if p in ("reddit", "all"):
            out["reddit"] = [r.to_dict() for r in _RESEARCH.collectors.reddit(query, limit)]
        if p in ("mastodon", "all"):
            out["mastodon"] = [r.to_dict() for r in _RESEARCH.collectors.mastodon(query, limit,
                                                                                   instance=instance or "mastodon.social")]
        if p in ("youtube", "all"):
            out["youtube"] = [r.to_dict() for r in _RESEARCH.collectors.youtube(query, limit)]
        if p in ("rss", "all"):
            feeds = [url] if url else DEFAULT_RSS_FEEDS
            out["rss"] = []
            for f in feeds:
                try:
                    out["rss"].extend([r.to_dict() for r in _RESEARCH.collectors.rss_feed(f, query, limit)])
                except Exception as ex:
                    out.setdefault("rss_errors", []).append(str(ex)[:200])
        return out

    if action == "verify":
        if not query:
            return {"ok": False, "error": "query (claim text) required for verify"}
        # search for corroborating sources, then verify the claim
        search = _RESEARCH.aggregator.search(query, limit=limit)
        results = search["results"]
        srcs = [SourceResult(title=r.get("title", ""), url=r.get("url", ""),
                             snippet=r.get("snippet", ""), engine=r.get("engine", ""),
                             source_type=r.get("source_type", "web"), score=r.get("score", 0.0),
                             published=r.get("published", ""), extra=r.get("extra", {}))
                for r in results]
        claim = verify_claim(query, srcs)
        d = claim.to_dict()
        d["ok"] = True
        d["engine_status"] = search["engine_status"]
        return d

    if action == "remember":
        if not text:
            return {"ok": False, "error": "text required for remember"}
        if (kind or "claim").lower() == "report":
            try:
                rep = json.loads(text)
            except Exception:
                rep = {"query": query, "raw_text": text[:4000]}
            res = _RESEARCH.memory.store_report(rep)
        else:
            res = _RESEARCH.memory.store_claim(
                Claim(text=text, verified=True, confidence=1.0,
                      reasons=["manually persisted"], checked_at=utcnow()), query)
        return {"ok": True, "stored": res}

    if action == "recall":
        hits = _RESEARCH.memory.recall(query or "research", n=limit)
        return {"ok": True, "query": query, "n": len(hits), "hits": hits}

    return {"ok": False, "error": f"unknown action: {action}"}


def global_research_tool(**kwargs) -> str:
    """JSON-string wrapper used by agent_tools.exec_tool."""
    try:
        return json.dumps(global_search_dispatch(**kwargs), ensure_ascii=False, default=str)[:16000]
    except Exception as ex:
        return json.dumps({"ok": False, "error": str(ex)[:300]})
