"""Playwright browser checks tests: console/runtime errors, responsive viewports, a11y, and SSRF egress blocking (T08)."""

from __future__ import annotations

import httpx

from qa_agent.analyzers.browser_checks import run_browser_checks
from qa_agent.config import Settings
from qa_agent.schemas import PageAuditRecord
from qa_agent.security import SafeAsyncFetcher


async def _public_resolver(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


async def test_browser_checks_detect_console_overflow_a11y_and_block_ssrf_egress(
    test_settings: Settings,
) -> None:
    html = """
    <html>
      <head><title>Browser Fixture</title></head>
      <body>
        <div style="width: 900px; height: 20px;">Wide fixed container</div>
        <form>
          <input type="text" name="email" />
          <button type="submit"></button>
        </form>
        <div tabindex="3">Positive tabindex</div>
        <img src="http://127.0.0.1/secret.png" alt="Internal probe" />
        <script>
          console.error("Simulated console failure");
          setTimeout(() => { throw new Error("Simulated runtime crash"); }, 10);
        </script>
      </body>
    </html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/":
            return httpx.Response(200, text=html, headers={"Content-Type": "text/html"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with SafeAsyncFetcher(
        test_settings, transport=transport, resolver=_public_resolver
    ) as fetcher:
        pages = [
            PageAuditRecord(
                url="https://example.com/",
                final_url="https://example.com/",
                status_code=200,
            )
        ]
        findings, notes, checked = await run_browser_checks(pages, fetcher, test_settings)

    assert "https://example.com/" in checked
    keys = {f.check_key for f in findings}
    assert "missing_html_lang" in keys
    assert "missing_main_landmark" in keys
    assert "unlabeled_form_control" in keys
    assert "interactive_element_missing_name" in keys
    assert "positive_tabindex" in keys
    assert "missing_viewport_meta" in keys
    assert "mobile_horizontal_overflow" in keys
    assert "console_error" in keys
    assert "page_runtime_error" in keys
    assert "blocked_unsafe_browser_egress" in keys
    assert notes == []


async def test_browser_checks_block_redirect_from_public_subresource_to_private_ip(
    test_settings: Settings,
) -> None:
    html = """
    <!DOCTYPE html>
    <html lang="en">
      <head>
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <title>Clean Responsive Page</title>
      </head>
      <body>
        <main>
          <h1>Clean Page</h1>
          <img src="https://cdn.example.org/redirect-internal.png" alt="Redirect probe" />
        </main>
      </body>
    </html>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "example.com" and request.url.path == "/":
            return httpx.Response(200, text=html, headers={"Content-Type": "text/html"})
        if request.url.host == "cdn.example.org":
            return httpx.Response(
                302,
                headers={"Location": "http://169.254.169.254/latest/meta-data/"},
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with SafeAsyncFetcher(
        test_settings, transport=transport, resolver=_public_resolver
    ) as fetcher:
        pages = [
            PageAuditRecord(
                url="https://example.com/",
                final_url="https://example.com/",
                status_code=200,
            )
        ]
        findings, _notes, checked = await run_browser_checks(pages, fetcher, test_settings)

    assert "https://example.com/" in checked
    keys = {f.check_key for f in findings}
    assert "blocked_unsafe_browser_egress" in keys
    assert "mobile_horizontal_overflow" not in keys
    assert "desktop_horizontal_overflow" not in keys
