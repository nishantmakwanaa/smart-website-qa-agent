"""Integration tests for bounded link and image reachability checking (T06)."""

from __future__ import annotations

import httpx

from qa_agent.analyzers.html_checks import ExtractedResourceRef
from qa_agent.analyzers.link_checker import check_resource_references
from qa_agent.config import Settings
from qa_agent.schemas import Severity


async def _public_resolver(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


async def test_detects_broken_links_images_and_bot_blocked_externals(
    test_settings: Settings,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/missing":
            return httpx.Response(404)
        if request.url.path == "/broken.png":
            return httpx.Response(404)
        if request.url.path == "/head-blocked-ok":
            if request.method == "HEAD":
                return httpx.Response(405)
            return httpx.Response(200, text="ok", headers={"Content-Type": "text/html"})
        if request.url.host == "partner.example.org":
            return httpx.Response(403)
        return httpx.Response(200, headers={"Content-Type": "image/png"})

    refs = [
        ExtractedResourceRef(
            page_url="https://example.com/",
            target_url="https://example.com/missing",
            resource_type="link",
        ),
        ExtractedResourceRef(
            page_url="https://example.com/",
            target_url="https://example.com/broken.png",
            resource_type="image",
        ),
        ExtractedResourceRef(
            page_url="https://example.com/",
            target_url="https://example.com/head-blocked-ok",
            resource_type="link",
        ),
        ExtractedResourceRef(
            page_url="https://example.com/",
            target_url="https://partner.example.org/profile",
            resource_type="link",
        ),
        ExtractedResourceRef(
            page_url="https://example.com/",
            target_url="http://127.0.0.1/secret",
            resource_type="link",
        ),
    ]

    transport = httpx.MockTransport(handler)
    async with SafeAsyncFetcherWrapper(test_settings, transport) as fetcher:
        findings, limitations = await check_resource_references(
            refs,
            canonical_origin_url="https://example.com/",
            already_checked_statuses={"https://example.com/": 200},
            fetcher=fetcher,
            settings=test_settings,
        )

    by_target = {f.target_url: f for f in findings}
    assert by_target["https://example.com/missing"].check_key == "broken_link"
    assert by_target["https://example.com/missing"].severity == Severity.HIGH
    assert by_target["https://example.com/broken.png"].check_key == "broken_image"
    assert by_target["http://127.0.0.1/secret"].check_key == "unsafe_resource_reference"
    assert by_target["https://partner.example.org/profile"].check_key == "external_link_bot_or_auth_blocked"
    assert "https://example.com/head-blocked-ok" not in by_target
    assert limitations == []


class SafeAsyncFetcherWrapper:
    def __init__(self, settings: Settings, transport: httpx.MockTransport) -> None:
        from qa_agent.security import SafeAsyncFetcher

        self._fetcher = SafeAsyncFetcher(
            settings, transport=transport, resolver=_public_resolver
        )

    async def __aenter__(self):
        return await self._fetcher.__aenter__()

    async def __aexit__(self, *args):
        return await self._fetcher.__aexit__(*args)
