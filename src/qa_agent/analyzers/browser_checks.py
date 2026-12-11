"""Isolated Playwright Chromium checks: console/runtime errors, viewports, and accessibility."""

from __future__ import annotations

from urllib.parse import urlsplit

from playwright.async_api import Route, async_playwright

from qa_agent.config import Settings
from qa_agent.reporting.builder import create_finding
from qa_agent.schemas import (
    Finding,
    FindingCategory,
    FindingConfidence,
    PageAuditRecord,
    Severity,
)
from qa_agent.security.http_client import FetchError, SafeAsyncFetcher
from qa_agent.security.url_policy import UnsafeURLError

_A11Y_AND_LAYOUT_JS = """
() => {
  const doc = document;
  const htmlEl = doc.documentElement;
  const lang = (htmlEl.getAttribute('lang') || '').trim();
  const hasMain = Boolean(doc.querySelector('main, [role="main"]'));
  const hasViewportMeta = Boolean(doc.querySelector('meta[name="viewport" i]'));

  const overflowPx = Math.max(0, htmlEl.scrollWidth - window.innerWidth);
  const wideNodes = [];
  if (overflowPx > 2) {
    const all = doc.querySelectorAll('body *');
    for (const el of all) {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0 && rect.right > window.innerWidth + 2) {
        wideNodes.push(`${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''} (right=${Math.round(rect.right)}px)`);
        if (wideNodes.length >= 3) break;
      }
    }
  }

  const unlabeledInputs = [];
  const controls = doc.querySelectorAll('input, select, textarea');
  for (const ctrl of controls) {
    const tag = ctrl.tagName.toLowerCase();
    const type = (ctrl.getAttribute('type') || '').toLowerCase();
    if (tag === 'input' && ['hidden', 'submit', 'button', 'reset', 'image'].includes(type)) continue;
    const style = window.getComputedStyle(ctrl);
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    const hasLabelElem = ctrl.labels && ctrl.labels.length > 0;
    const ariaLabel = (ctrl.getAttribute('aria-label') || '').trim();
    const ariaLabelledBy = (ctrl.getAttribute('aria-labelledby') || '').trim();
    const title = (ctrl.getAttribute('title') || '').trim();
    if (!hasLabelElem && !ariaLabel && !ariaLabelledBy && !title) {
      unlabeledInputs.push(`${tag}[type=${type || 'text'}][name=${ctrl.getAttribute('name') || 'unnamed'}]`);
    }
  }

  const unnamedInteractive = [];
  const interactives = doc.querySelectorAll('button, a[href], [role="button"]');
  for (const el of interactives) {
    const style = window.getComputedStyle(el);
    if (style.display === 'none' || style.visibility === 'hidden') continue;
    const text = (el.innerText || el.textContent || '').trim();
    const ariaLabel = (el.getAttribute('aria-label') || '').trim();
    const ariaLabelledBy = (el.getAttribute('aria-labelledby') || '').trim();
    const title = (el.getAttribute('title') || '').trim();
    const imgAlt = Array.from(el.querySelectorAll('img')).some((img) => (img.getAttribute('alt') || '').trim().length > 0);
    if (!text && !ariaLabel && !ariaLabelledBy && !title && !imgAlt) {
      unnamedInteractive.push(`${el.tagName.toLowerCase()}${el.getAttribute('href') ? '[href=' + el.getAttribute('href').slice(0, 40) + ']' : ''}`);
    }
  }

  const positiveTabindex = [];
  for (const el of doc.querySelectorAll('[tabindex]')) {
    const val = parseInt(el.getAttribute('tabindex') || '0', 10);
    if (!Number.isNaN(val) && val > 0) {
      positiveTabindex.push(`${el.tagName.toLowerCase()}[tabindex=${val}]`);
    }
  }

  const smallTargets = [];
  for (const el of doc.querySelectorAll('a[href], button, input:not([type="hidden"]), select')) {
    const rect = el.getBoundingClientRect();
    if (rect.width > 0 && rect.height > 0 && (rect.width < 24 || rect.height < 24)) {
      const label = (el.innerText || el.getAttribute('aria-label') || el.tagName).trim().slice(0, 30);
      smallTargets.push(`${el.tagName.toLowerCase()}("${label}" ${Math.round(rect.width)}x${Math.round(rect.height)}px)`);
      if (smallTargets.length >= 5) break;
    }
  }

  return {
    lang,
    hasMain,
    hasViewportMeta,
    innerWidth: window.innerWidth,
    scrollWidth: htmlEl.scrollWidth,
    overflowPx,
    wideNodes,
    unlabeledInputs: unlabeledInputs.slice(0, 8),
    unnamedInteractive: unnamedInteractive.slice(0, 8),
    positiveTabindex: positiveTabindex.slice(0, 8),
    smallTargets,
  };
}
"""


async def run_browser_checks(
    page_records: list[PageAuditRecord],
    fetcher: SafeAsyncFetcher,
    settings: Settings,
) -> tuple[list[Finding], list[str], set[str]]:
    """Run isolated Playwright Chromium checks with SSRF-locked network routing."""
    findings: list[Finding] = []
    limitations: list[str] = []
    checked_urls: set[str] = set()

    eligible_urls: list[str] = []
    for rec in page_records:
        if rec.error is None and (rec.status_code is None or rec.status_code < 400):
            target_url = rec.final_url or rec.url
            if target_url not in eligible_urls:
                eligible_urls.append(target_url)

    if not eligible_urls or settings.max_browser_pages == 0:
        return findings, limitations, checked_urls

    if len(eligible_urls) > settings.max_browser_pages:
        limitations.append(
            f"Browser checks ran on {settings.max_browser_pages} of {len(eligible_urls)} page(s) "
            f"due to MAX_BROWSER_PAGES={settings.max_browser_pages}."
        )
        eligible_urls = eligible_urls[: settings.max_browser_pages]

    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(
                headless=True,
                args=[
                    "--disable-dev-shm-usage",
                    "--no-first-run",
                    "--disable-background-networking",
                ],
            )
            try:
                for page_url in eligible_urls:
                    page_findings, page_notes = await _audit_page_in_browser(
                        browser, page_url, fetcher, settings
                    )
                    findings.extend(page_findings)
                    limitations.extend(page_notes)
                    checked_urls.add(page_url)
            finally:
                await browser.close()
    except Exception as exc:
        limitations.append(f"Browser automation unavailable or failed cleanly: {exc}")

    return findings, limitations, checked_urls


async def _audit_page_in_browser(
    browser: object,
    page_url: str,
    fetcher: SafeAsyncFetcher,
    settings: Settings,
) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    notes: list[str] = []
    blocked_egress: list[str] = []
    console_errors: list[str] = []
    runtime_errors: list[str] = []

    context = await browser.new_context(  # type: ignore[attr-defined]
        viewport={"width": 1440, "height": 900},
        accept_downloads=False,
        ignore_https_errors=False,
        user_agent=settings.user_agent,
    )

    async def handle_route(route: Route) -> None:
        req = route.request
        scheme = urlsplit(req.url).scheme.lower()
        if scheme in ("data", "blob", "about"):
            await route.continue_()
            return
        if scheme not in ("http", "https") or req.method.upper() not in ("GET", "HEAD"):
            blocked_egress.append(f"{req.method} {req.url}")
            await route.abort("blockedbyclient")
            return

        try:
            res = await fetcher.fetch(
                req.url,
                method=req.method.upper(),
                max_redirects=settings.max_redirects,
                read_body=True,
            )
            safe_headers = {
                k: v
                for k, v in res.headers.items()
                if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")
            }
            await route.fulfill(
                status=res.status_code,
                headers=safe_headers,
                body=res.content,
            )
        except (UnsafeURLError, FetchError) as exc:
            blocked_egress.append(f"{req.url} ({exc})")
            await route.abort("blockedbyclient")
        except Exception:
            await route.abort("failed")

    try:
        await context.route_web_socket("**/*", lambda ws: ws.close())
        await context.route("**/*", handle_route)
        page = await context.new_page()

        page.on(
            "console",
            lambda msg: console_errors.append(msg.text[:250])
            if msg.type == "error"
            else None,
        )
        page.on("pageerror", lambda exc: runtime_errors.append(str(exc)[:250]))

        timeout_ms = int(settings.request_timeout_seconds * 1000)
        await page.goto(page_url, wait_until="load", timeout=timeout_ms)
        await page.wait_for_timeout(150)

        # Desktop check (1440x900)
        desktop_metrics = await page.evaluate(_A11Y_AND_LAYOUT_JS)
        if desktop_metrics["overflowPx"] > 2:
            findings.append(
                create_finding(
                    check_key="desktop_horizontal_overflow",
                    category=FindingCategory.RESPONSIVE,
                    severity=Severity.MEDIUM,
                    title="Horizontal overflow detected at desktop viewport (1440x900)",
                    page_url=page_url,
                    evidence=(
                        f"scrollWidth={desktop_metrics['scrollWidth']}px > "
                        f"innerWidth={desktop_metrics['innerWidth']}px; "
                        f"elements: {', '.join(desktop_metrics['wideNodes']) or 'unspecified'}"
                    ),
                    suggested_action="Constrain wide containers or tables with max-width: 100% or responsive overflow handling.",
                )
            )

        # Accessibility checks (FR-12)
        if not desktop_metrics["lang"]:
            findings.append(
                create_finding(
                    check_key="missing_html_lang",
                    category=FindingCategory.ACCESSIBILITY,
                    severity=Severity.MEDIUM,
                    title="<html> element missing non-empty lang attribute",
                    page_url=page_url,
                    evidence="Document root <html> has missing or empty lang attribute.",
                    suggested_action='Set a valid BCP-47 language tag, e.g. <html lang="en">.',
                )
            )
        if not desktop_metrics["hasMain"]:
            findings.append(
                create_finding(
                    check_key="missing_main_landmark",
                    category=FindingCategory.ACCESSIBILITY,
                    severity=Severity.LOW,
                    title="Page missing <main> landmark",
                    page_url=page_url,
                    evidence='No <main> or [role="main"] element detected.',
                    suggested_action="Wrap primary page content in a semantic <main> landmark.",
                )
            )
        if desktop_metrics["unlabeledInputs"]:
            findings.append(
                create_finding(
                    check_key="unlabeled_form_control",
                    category=FindingCategory.ACCESSIBILITY,
                    severity=Severity.HIGH,
                    title="Form control(s) missing accessible label",
                    page_url=page_url,
                    evidence=f"Unlabeled controls: {', '.join(desktop_metrics['unlabeledInputs'])}",
                    suggested_action="Associate a <label for=...> or aria-label/aria-labelledby with each form input.",
                )
            )
        if desktop_metrics["unnamedInteractive"]:
            findings.append(
                create_finding(
                    check_key="interactive_element_missing_name",
                    category=FindingCategory.ACCESSIBILITY,
                    severity=Severity.HIGH,
                    title="Interactive link or button missing accessible name",
                    page_url=page_url,
                    evidence=f"Unnamed interactive elements: {', '.join(desktop_metrics['unnamedInteractive'])}",
                    suggested_action="Provide visible text, aria-label, or non-empty child img alt text.",
                )
            )
        if desktop_metrics["positiveTabindex"]:
            findings.append(
                create_finding(
                    check_key="positive_tabindex",
                    category=FindingCategory.ACCESSIBILITY,
                    severity=Severity.MEDIUM,
                    title="Positive tabindex alters natural keyboard focus order",
                    page_url=page_url,
                    evidence=f"Elements with tabindex > 0: {', '.join(desktop_metrics['positiveTabindex'])}",
                    suggested_action="Remove positive tabindex values and rely on natural DOM order with tabindex=0/-1.",
                )
            )

        # Verify ARIA snapshot builds cleanly (modern Playwright aria_snapshot API)
        try:
            aria_yaml = await page.locator("body").aria_snapshot()
            if not aria_yaml.strip():
                findings.append(
                    create_finding(
                        check_key="empty_accessibility_tree",
                        category=FindingCategory.ACCESSIBILITY,
                        severity=Severity.MEDIUM,
                        title="Rendered body produced empty ARIA snapshot",
                        page_url=page_url,
                        evidence="Playwright aria_snapshot() returned empty accessibility tree.",
                        suggested_action="Ensure visible semantic HTML elements render inside <body>.",
                    )
                )
        except Exception as exc:
            notes.append(f"ARIA snapshot skipped on {page_url}: {exc}")

        # Mobile check (390x844) (FR-11)
        await page.set_viewport_size({"width": 390, "height": 844})
        await page.wait_for_timeout(100)
        mobile_metrics = await page.evaluate(_A11Y_AND_LAYOUT_JS)

        if not mobile_metrics["hasViewportMeta"]:
            findings.append(
                create_finding(
                    check_key="missing_viewport_meta",
                    category=FindingCategory.RESPONSIVE,
                    severity=Severity.MEDIUM,
                    title="Missing <meta name='viewport'> tag",
                    page_url=page_url,
                    evidence='<meta name="viewport"> not found in document head.',
                    suggested_action='Add <meta name="viewport" content="width=device-width, initial-scale=1.0">.',
                )
            )
        if mobile_metrics["overflowPx"] > 2:
            findings.append(
                create_finding(
                    check_key="mobile_horizontal_overflow",
                    category=FindingCategory.RESPONSIVE,
                    severity=Severity.HIGH,
                    title="Horizontal overflow detected at mobile viewport (390x844)",
                    page_url=page_url,
                    evidence=(
                        f"scrollWidth={mobile_metrics['scrollWidth']}px > "
                        f"innerWidth={mobile_metrics['innerWidth']}px; "
                        f"elements: {', '.join(mobile_metrics['wideNodes']) or 'unspecified'}"
                    ),
                    suggested_action="Fix fixed-width layouts or overflowing tables/media at mobile breakpoints.",
                )
            )
        if mobile_metrics["smallTargets"]:
            findings.append(
                create_finding(
                    check_key="small_tap_target_mobile",
                    category=FindingCategory.RESPONSIVE,
                    severity=Severity.LOW,
                    confidence=FindingConfidence.HEURISTIC,
                    title="Small interactive tap targets detected at mobile width",
                    page_url=page_url,
                    evidence=f"Targets < 24x24px: {', '.join(mobile_metrics['smallTargets'])}",
                    suggested_action="Ensure mobile buttons and links meet >=24x24px (ideally 44x44px) touch target sizing.",
                )
            )

        # Console & runtime errors (FR-10)
        if runtime_errors:
            findings.append(
                create_finding(
                    check_key="page_runtime_error",
                    category=FindingCategory.CONSOLE,
                    severity=Severity.HIGH,
                    title="Uncaught JavaScript runtime error(s) observed",
                    page_url=page_url,
                    evidence=" | ".join(runtime_errors[:5]),
                    suggested_action="Inspect browser stack traces and resolve uncaught runtime exceptions.",
                )
            )
        non_policy_console = [
            msg for msg in console_errors if "ERR_BLOCKED_BY_CLIENT" not in msg
        ]
        if non_policy_console:
            findings.append(
                create_finding(
                    check_key="console_error",
                    category=FindingCategory.CONSOLE,
                    severity=Severity.MEDIUM,
                    title="Browser console.error message(s) observed",
                    page_url=page_url,
                    evidence=" | ".join(non_policy_console[:5]),
                    suggested_action="Fix failing scripts, missing runtime assets, or console errors.",
                )
            )

        if blocked_egress:
            findings.append(
                create_finding(
                    check_key="blocked_unsafe_browser_egress",
                    category=FindingCategory.SECURITY,
                    severity=Severity.INFO,
                    title="Unsafe or disallowed browser subresource request(s) blocked",
                    page_url=page_url,
                    evidence=f"Blocked by SSRF/egress guard: {', '.join(blocked_egress[:4])}",
                    suggested_action="Verify whether the page references private/localhost URLs or unsafe schemes.",
                )
            )
    except Exception as exc:
        notes.append(f"Browser check failed cleanly on {page_url}: {exc}")
    finally:
        await context.close()

    return findings, notes
