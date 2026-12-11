"""Integration tests for robots.txt, defusedxml sitemap security, and bounded BFS discovery (T05)."""

from __future__ import annotations

import httpx

from qa_agent.config import Settings
from qa_agent.crawler import discover_and_fetch_site
from qa_agent.security import SafeAsyncFetcher


async def _public_resolver(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


async def test_sitemap_xxe_is_blocked_and_crawl_respects_bounds(test_settings: Settings) -> None:
    xxe_sitemap = """<?xml version="1.0"?>
<!DOCTYPE urlset [
  <!ENTITY secret SYSTEM "file:///etc/passwd">
]>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/&secret;</loc></url>
</urlset>"""

    pages_html = {
        "/": (
            '<html><body>'
            '<a href="/about">About</a>'
            '<a href="/blocked-by-robots">Secret</a>'
            '<a href="https://external.example.org/out">External</a>'
            '<a href="/p1">P1</a><a href="/p2">P2</a><a href="/p3">P3</a><a href="/p4">P4</a>'
            "</body></html>"
        ),
        "/about": '<html><body><a href="/deep1">Deep1</a></body></html>',
        "/deep1": '<html><body><a href="/too-deep">TooDeep</a></body></html>',
        "/too-deep": "<html><body>Should not be visited</body></html>",
        "/p1": "<html><body>P1</body></html>",
        "/p2": "<html><body>P2</body></html>",
        "/p3": "<html><body>P3</body></html>",
        "/p4": "<html><body>P4</body></html>",
    }

    visited_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        visited_paths.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(
                200,
                text="User-agent: *\nDisallow: /blocked-by-robots\n",
                headers={"Content-Type": "text/plain"},
            )
        if request.url.path == "/sitemap.xml":
            return httpx.Response(200, text=xxe_sitemap, headers={"Content-Type": "application/xml"})
        if request.url.path in pages_html:
            return httpx.Response(
                200,
                text=pages_html[request.url.path],
                headers={"Content-Type": "text/html"},
            )
        return httpx.Response(404, text="not found", headers={"Content-Type": "text/html"})

    bounded = test_settings.model_copy(update={"max_crawl_pages": 4, "max_crawl_depth": 2})
    transport = httpx.MockTransport(handler)
    async with SafeAsyncFetcher(bounded, transport=transport, resolver=_public_resolver) as fetcher:
        result = await discover_and_fetch_site("https://example.com/", fetcher, bounded)

    assert len(result.pages) == 4
    assert result.crawl_truncated is True
    assert "/blocked-by-robots" not in visited_paths
    assert "/too-deep" not in visited_paths
    assert any("Unsafe XML blocked" in note for note in result.limitations)


async def test_valid_sitemap_discovers_same_origin_pages_only(test_settings: Settings) -> None:
    sitemap = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/pricing</loc></url>
  <url><loc>https://evil.example.net/phish</loc></url>
  <url><loc>http://127.0.0.1/internal</loc></url>
</urlset>"""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == "/sitemap.xml":
            return httpx.Response(200, text=sitemap, headers={"Content-Type": "application/xml"})
        if request.url.path in ("/", "/pricing"):
            return httpx.Response(200, text="<html><body>OK</body></html>", headers={"Content-Type": "text/html"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with SafeAsyncFetcher(
        test_settings, transport=transport, resolver=_public_resolver
    ) as fetcher:
        result = await discover_and_fetch_site("https://example.com/", fetcher, test_settings)

    urls = {p.url for p in result.pages}
    assert urls == {"https://example.com/", "https://example.com/pricing"}


async def test_concurrent_redirect_alias_does_not_duplicate_pages(test_settings: Settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in ("/robots.txt", "/sitemap.xml"):
            return httpx.Response(404)
        if request.url.path == "/":
            return httpx.Response(
                200,
                text='<html><body><a href="/alias">Alias</a><a href="/target">Target</a></body></html>',
                headers={"Content-Type": "text/html"},
            )
        if request.url.path == "/alias":
            return httpx.Response(302, headers={"Location": "https://example.com/target"})
        if request.url.path == "/target":
            return httpx.Response(
                200,
                text="<html><body>Target page</body></html>",
                headers={"Content-Type": "text/html"},
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with SafeAsyncFetcher(
        test_settings, transport=transport, resolver=_public_resolver
    ) as fetcher:
        result = await discover_and_fetch_site("https://example.com/", fetcher, test_settings)

    urls = [p.url for p in result.pages]
    assert urls == ["https://example.com/", "https://example.com/target"]
