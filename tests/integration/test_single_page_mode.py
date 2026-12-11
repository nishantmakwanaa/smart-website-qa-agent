"""Regression tests for mandatory CR-01 single-page audit mode (T12)."""

from __future__ import annotations

import httpx
from fastapi.testclient import TestClient

from qa_agent.api.app import create_app
from qa_agent.config import Settings
from qa_agent.orchestrator import AuditOrchestrator


async def _public_resolver(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


def test_single_page_mode_audits_only_target_and_never_crawls_sitemap_or_siblings(
    test_settings: Settings,
) -> None:
    recorded_requests: list[tuple[str, str]] = []

    pages = {
        "/landing": (
            '<!DOCTYPE html><html lang="en"><head>'
            '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
            "<title>Landing Page Only</title>"
            '<meta name="description" content="Landing page description long enough to pass validation checks.">'
            "</head><body><main><h1>Landing</h1>"
            '<a href="/about">About</a>'
            '<a href="/broken-dest">Broken Link</a>'
            '<img src="/hero.png" alt="Hero" />'
            "<p>" + ("landing copy " * 25) + "</p>"
            "</main></body></html>"
        ),
        "/about": (
            "<html><head><title>Sibling About</title></head>"
            '<body><h1>About</h1><a href="/deep-sibling">Deep</a></body></html>'
        ),
        "/deep-sibling": "<html><body>Deep</body></html>",
        "/sitemap-secret": "<html><body>Secret</body></html>",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        recorded_requests.append((request.method, request.url.path))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        if request.url.path == "/sitemap.xml":
            return httpx.Response(
                200,
                text=(
                    '<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                    "<url><loc>https://example.com/sitemap-secret</loc></url></urlset>"
                ),
                headers={"Content-Type": "application/xml"},
            )
        if request.url.path == "/hero.png":
            return httpx.Response(200, content=b"PNG", headers={"Content-Type": "image/png"})
        if request.url.path in pages:
            return httpx.Response(200, text=pages[request.url.path], headers={"Content-Type": "text/html"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    orch = AuditOrchestrator(test_settings, transport=transport, resolver=_public_resolver)
    app = create_app(test_settings, orchestrator=orch)

    with TestClient(app) as client:
        res = client.post(
            "/api/audits?wait=true",
            json={
                "url": "https://example.com/landing",
                "scope": "page",
                "run_browser_checks": True,
                "enable_ai": False,
            },
        )
        assert res.status_code == 202
        report = res.json()

        assert report["scope"] == "page"
        assert report["summary"]["pages_discovered"] == 1
        assert report["summary"]["browser_pages_checked"] == 1
        assert [p["url"] for p in report["pages"]] == ["https://example.com/landing"]

        # Verify zero discovery requests to robots.txt, sitemap.xml, sitemap pages, or 2nd-hop links
        requested_paths = [path for _, path in recorded_requests]
        assert "/robots.txt" not in requested_paths
        assert "/sitemap.xml" not in requested_paths
        assert "/sitemap-secret" not in requested_paths
        assert "/deep-sibling" not in requested_paths

        # Sibling link /about was NEVER crawled via GET as an HTML page
        assert ("GET", "/about") not in recorded_requests

        # Broken link on /landing is still detected as a finding without crawling it
        broken = [f for f in report["findings"] if f["check_key"] == "broken_link"]
        assert len(broken) == 1
        assert broken[0]["target_url"] == "https://example.com/broken-dest"

        # HTML export includes explicit page scope
        html_exp = client.get(f"/api/audits/{report['audit_id']}/export?format=html")
        assert html_exp.status_code == 200
        assert "<strong>Scope:</strong> page" in html_exp.text


def test_single_page_mode_enforces_ssrf_and_site_mode_remains_default(
    test_settings: Settings,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in ("/robots.txt", "/sitemap.xml"):
            return httpx.Response(404)
        if request.url.path == "/":
            return httpx.Response(
                200,
                text='<html><head><title>Home Page</title></head><body><h1>Home</h1><a href="/next">Next</a></body></html>',
                headers={"Content-Type": "text/html"},
            )
        if request.url.path == "/next":
            return httpx.Response(
                200,
                text="<html><head><title>Next Page</title></head><body><h1>Next</h1></body></html>",
                headers={"Content-Type": "text/html"},
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    orch = AuditOrchestrator(test_settings, transport=transport, resolver=_public_resolver)
    app = create_app(test_settings, orchestrator=orch)

    with TestClient(app) as client:
        ssrf = client.post(
            "/api/audits",
            json={"url": "http://169.254.169.254/latest/meta-data/", "scope": "page"},
        )
        assert ssrf.status_code == 422

        # Default scope remains "site" and crawls /next
        site_res = client.post(
            "/api/audits?wait=true",
            json={"url": "https://example.com/", "run_browser_checks": False, "enable_ai": False},
        )
        assert site_res.status_code == 202
        site_report = site_res.json()
        assert site_report["scope"] == "site"
        assert site_report["summary"]["pages_discovered"] == 2
