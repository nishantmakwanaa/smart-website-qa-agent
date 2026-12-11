"""Integration tests for FastAPI routes, whole-site execution, XSS-safe exports, and SSRF rejection (T07)."""

from __future__ import annotations

import json
import time

import httpx
from fastapi.testclient import TestClient

from qa_agent.ai.enricher import enrich_report
from qa_agent.api.app import create_app
from qa_agent.config import Settings
from qa_agent.orchestrator import AuditOrchestrator
from qa_agent.schemas import AIEnrichmentResult, AIFindingAnnotation


async def _public_resolver(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


class _FakeAI:
    provider_label = "fake:e2e"

    async def generate_enrichment(
        self, _system_prompt: str, user_payload: str
    ) -> AIEnrichmentResult:
        # Extract first finding ID from minimized payload dynamically
        first_id = "QA-00000000"
        if '"id": "' in user_payload:
            first_id = user_payload.split('"id": "', 1)[1].split('"', 1)[0]
        return AIEnrichmentResult(
            executive_summary="Whole-site QA completed with grounded findings.",
            top_priorities=[f"Address {first_id} first."],
            annotations=[
                AIFindingAnnotation(
                    finding_id=first_id,
                    priority_rank=1,
                    impact_explanation="Impacts user metadata and accessibility.",
                    recommended_fix="Update the affected element.",
                )
            ],
        )


def test_api_async_background_audit_with_browser_and_ai(test_settings: Settings) -> None:
    pages = {
        "/": (
            '<!DOCTYPE html><html lang="en"><head>'
            '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
            "<title>Clean Landing Page</title>"
            "</head><body><main><h1>Welcome</h1>"
            '<a href="/contact">Contact Us</a>'
            "<p>" + ("clean copy " * 25) + "</p>"
            "</main></body></html>"
        ),
        "/contact": (
            '<!DOCTYPE html><html lang="en"><head>'
            '<meta name="viewport" content="width=device-width, initial-scale=1.0">'
            "<title>Contact Page Title</title>"
            '<meta name="description" content="Contact page description long enough to satisfy length check cleanly.">'
            "</head><body><main><h1>Contact</h1>"
            "<form action='/send' method='post'><label for='em'>Email</label>"
            "<input id='em' name='email' type='email'/><button type='submit'>Send</button></form>"
            "<p>" + ("contact text " * 25) + "</p>"
            "</main></body></html>"
        ),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path in ("/robots.txt", "/sitemap.xml"):
            return httpx.Response(404)
        if request.url.path in pages:
            return httpx.Response(200, text=pages[request.url.path], headers={"Content-Type": "text/html"})
        return httpx.Response(404)

    async def fake_ai_runner(report, spelling_candidates, settings):
        return await enrich_report(report, spelling_candidates, settings, provider=_FakeAI())

    transport = httpx.MockTransport(handler)
    orch = AuditOrchestrator(
        test_settings,
        transport=transport,
        resolver=_public_resolver,
        ai_runner=fake_ai_runner,
    )
    app = create_app(test_settings, orchestrator=orch)

    with TestClient(app) as client:
        submitted = client.post(
            "/api/audits",
            json={"url": "https://example.com/", "run_browser_checks": True, "enable_ai": True},
        )
        assert submitted.status_code == 202
        audit_id = submitted.json()["audit_id"]

        final_data = None
        for _ in range(40):
            polled = client.get(f"/api/audits/{audit_id}")
            assert polled.status_code == 200
            body = polled.json()
            if body["status"] == "completed":
                final_data = body
                break
            time.sleep(0.15)

        assert final_data is not None
        assert final_data["summary"]["pages_discovered"] == 2
        assert final_data["summary"]["browser_pages_checked"] == 2
        assert final_data["ai_status"] == "completed"
        assert final_data["ai_enrichment"]["executive_summary"].startswith("Whole-site QA")


def test_api_whole_site_audit_and_escaped_exports(test_settings: Settings) -> None:
    xss_payload = '<script>alert("xss")</script>'
    pages = {
        "/": (
            "<html><head><title>Example Home Page</title></head>"
            "<body><h1>Welcome</h1>"
            '<a href="/about">About</a>'
            '<img src="/ok.png" alt="Logo" />'
            f"<button type='submit' aria-label='{xss_payload}'></button>"
            "<p>This site tests end to end deterministic QA analysis without AI credentials.</p>"
            "</body></html>"
        ),
        "/about": (
            '<html><head><title>About Us Page</title><meta name="description" content="About page description long enough for check validation pass."></head>'
            "<body><h1>About</h1><p>" + ("content " * 35) + "</p></body></html>"
        ),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        if request.url.path == "/sitemap.xml":
            return httpx.Response(404)
        if request.url.path == "/ok.png":
            return httpx.Response(200, content=b"PNG", headers={"Content-Type": "image/png"})
        if request.url.path in pages:
            return httpx.Response(200, text=pages[request.url.path], headers={"Content-Type": "text/html"})
        return httpx.Response(404, text="not found", headers={"Content-Type": "text/html"})

    transport = httpx.MockTransport(handler)
    orch = AuditOrchestrator(test_settings, transport=transport, resolver=_public_resolver)
    app = create_app(test_settings, orchestrator=orch)

    with TestClient(app) as client:
        # Dashboard loads cleanly with inline icon (prevents 404 /favicon.ico)
        home = client.get("/")
        assert home.status_code == 200
        assert "Smart Website QA Agent" in home.text
        assert 'rel="icon"' in home.text

        # Health endpoint exposes no secrets
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["ai_configured"] is False

        # Private SSRF target is rejected immediately with 422
        bad = client.post("/api/audits", json={"url": "http://127.0.0.1/admin"})
        assert bad.status_code == 422

        # Whole-site synchronous run
        res = client.post(
            "/api/audits?wait=true",
            json={"url": "https://example.com/", "run_browser_checks": False, "enable_ai": False},
        )
        assert res.status_code == 202
        report = res.json()
        assert report["status"] == "completed"
        assert report["summary"]["pages_discovered"] == 2
        assert report["ai_status"] == "disabled"

        audit_id = report["audit_id"]
        fetched = client.get(f"/api/audits/{audit_id}")
        assert fetched.status_code == 200

        # JSON export valid
        json_exp = client.get(f"/api/audits/{audit_id}/export?format=json")
        assert json_exp.status_code == 200
        parsed_json = json.loads(json_exp.text)
        assert parsed_json["audit_id"] == audit_id

        # HTML export escapes injected <script> tag from crawled <title>
        html_exp = client.get(f"/api/audits/{audit_id}/export?format=html")
        assert html_exp.status_code == 200
        assert '<script>alert("xss")</script>' not in html_exp.text
        assert "&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;" in html_exp.text
