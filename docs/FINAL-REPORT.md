# Final report — Smart Website QA Agent

**Status:** Complete and locally verified (`2026-12-11`, `60 passed in 6.91s`, live default-config E2E QA `E2E_QA_PASS`, and live evidence captured under `evidence/`).

## 1. Executive summary
Smart Website QA Agent is an SSRF-hardened, Python 3.12 + FastAPI + Playwright website quality auditing application built for the SPREADME DIGITAL AI-Native Engineering practical. A user submits a public `http://` or `https://` URL via the web dashboard or REST API, selects either bounded whole-site mode (`site`) or single-page mode (`page`, added via the mandatory change request), monitors live audit progress, inspects deterministic evidence-backed findings alongside optional schema-validated AI prioritization, and downloads JSON or HTML-escaped reports.

All core quality checks (`FR-01`–`FR-13`), security controls (`SEC-01`–`SEC-08`), real defect investigation (`DBG-01`), and mandatory single-page change request (`CR-01`) are implemented and verified with automated tests (`60 passed`, `ruff` clean) and real runs against public sandbox websites (`https://books.toscrape.com/` and `https://example.com/`).

## 2. Product scope
- **Whole-site mode (`scope="site"`, initial MVP):** Validates public URL, inspects `/robots.txt`, parses `/sitemap.xml` safely via `defusedxml`, runs bounded same-origin BFS crawling (`MAX_CRAWL_PAGES=25`, `MAX_CRAWL_DEPTH=2` default), checks HTML quality & link/image reachability, runs isolated Playwright browser checks on up to `MAX_BROWSER_PAGES=5` pages, and optionally enriches findings via AI.
- **Single-page mode (`scope="page"`, `CR-01`):** Bypasses discovery entirely—zero requests to `/robots.txt`, `/sitemap.xml`, or sibling HTML page crawls—auditing only the exact supplied URL while still detecting broken links/images/CTAs on that page and enforcing identical SSRF protections.
- **Supported checks:** URL/scheme/IP safety, broken links and inaccessible URLs, broken/missing images (`src` & `alt`), `<title>` and `<meta name="description">` (including cross-page duplicates), `<h1>` usage and heading hierarchy, cautious spelling/content signals (`heuristic`), CTA elements and detectable destinations, browser console/runtime JS errors, desktop (`1440x900`) and mobile (`390x844`) responsive overflow & tap-target checks, and deterministic DOM/ARIA accessibility checks.
- **Explicit out-of-scope boundaries:** Authenticated/private portals, CAPTCHA solving, form submissions/mutations, load testing, pixel-diff visual testing, and persistent multi-tenant databases.

## 3. Architecture
```text
Browser UI (Jinja2 + CSS + vanilla textContent JS)
   │  POST /api/audits, GET /api/audits/{id}, GET /api/audits/{id}/export
   ▼
FastAPI (`src/qa_agent/api/`) ──► AuditJobManager & AuditOrchestrator (`orchestrator.py`)
   ├── Security (`security/url_policy.py`, `security/http_client.py`)
   │     Explicit DNS resolution, IPv4/IPv6/metadata blocklist, IP-pinned TLS (`sni_hostname`),
   │     hop-by-hop redirect validation, compressed & decompressed payload caps, MIME allowlists
   ├── Discovery (`crawler/robots.py`, `crawler/sitemap.py`, `crawler/discovery.py`)
   │     `site` mode: robots.txt + defusedxml sitemap + bounded BFS | `page` mode: target URL only
   ├── Deterministic Analyzers (`analyzers/html_checks.py`, `link_checker.py`, `browser_checks.py`)
   │     BS4+lxml HTML checks, HEAD/GET link probes, isolated Playwright Chromium with SSRF route lock
   ├── Reporting (`reporting/builder.py`, `reporting/exporter.py`)
   │     Deterministic `QA-XXXXXXXX` finding IDs, JSON & `html.escape`-hardened HTML exports
   └── AI Enrichment (`ai/enricher.py`, `ai/gemini_provider.py`, `ai/openai_provider.py`)
         Minimized telemetry, untrusted-data framing, Pydantic schema + finding-ID grounding, fallback
```

## 4. Technology decisions
Verified versions installed in `.venv` (`Python 3.12.10`):
- **FastAPI `0.167.0` + Pydantic `2.14.4` + Jinja2 `3.1.6`:** Single-process async API, typed schemas, native OpenAPI docs, and accessible HTML/CSS/JS UI without dual Node/CORS complexity.
- **HTTPX `0.29.0`:** Async streaming (`aiter_bytes`, `num_bytes_downloaded`), default `follow_redirects=False` for hop-by-hop SSRF revalidation, `extensions={"sni_hostname": host}` for DNS-rebinding-resistant IP pinning, and `MockTransport` for deterministic testing.
- **BeautifulSoup4 `4.15.0` + `lxml 6.2.1` + `defusedxml 0.7.1`:** Resilient recovery parsing for malformed real-world HTML alongside XXE/entity-expansion-safe XML parsing for sitemaps.
- **Playwright `1.66.0` (Chromium `160.0.8195.19`):** Captures console/runtime JS exceptions, desktop/mobile viewport layouts, `aria_snapshot()` accessibility trees, and blocks private network egress via `context.route("**/*", ...)` + `context.route_web_socket`.
- **`pyspellchecker 0.9.1`:** Pure-Python English spell check restricted to lowercase prose tokens (excluding `<code>`, `<pre>`, acronyms, capitalized proper nouns, and non-English pages) and tagged `heuristic`.
- **`google-genai 3.9.0` & `openai 3.66.0`:** Optional structured-output adapters selected via `.env`, decoupled from deterministic auditing. *(Research noted `gemini-2.5-flash` was retired 2026-10-20 per `ai.google.dev/docs/deprecations`, so `AI_MODEL` is strictly environment-configured.)*

## 5. AI utilization
- **CLI coding assistant verified:** Antigravity CLI `agy.exe 1.5.29`, model `Gemini 4 Hydrogen (XHigh)` (`gemini-4-hydrogen-xhigh`) confirmed via `agy models` and `~/.gemini/antigravity-cli/settings.json`.
- **Role in development:** Used across discovery, official docs research, modular code generation, test scaffolding, debugging trace analysis, and documentation—with all outputs reviewed, tested, and corrected directly (see [docs/05-ai-usage.md](05-ai-usage.md)).
- **Notable AI-introduced bugs caught:**
  1. Initial `UnsafeURLError(ValueError)` was raised inside `try: ipaddress.ip_address(...) except ValueError: pass`, causing silent SSRF bypass on IP literals until caught by our security test suite (`DBG-01`).
  2. Initial `stripped_soup.get_text(" ", strip=True)` merged adjacent `<li>` tags into false `repeated_word_typo` warnings (`'Fiction Fiction'`) on `books.toscrape.com`, caught during live screenshot/report inspection.
- **Runtime AI privacy & fallback:** Never transmits cookies, secrets, or full raw HTML pages; wraps short excerpts in explicit untrusted-data delimiters; validates strict `AIEnrichmentResult` schema and discards fabricated/unknown `finding_id` claims; defaults cleanly to `ai_status: "disabled"` when no key is configured.

## 6. Validation and testing
- **Linter:** `.\.venv\Scripts\ruff.exe check src tests` -> `All checks passed!` (0 errors).
- **Automated suite (`.\.venv\Scripts\pytest.exe -v`):** **60 passed in 6.91s**, covering URL policy & SSRF literals (IPv4/IPv6/hex/octal/integer/CGNAT/metadata), DNS rebinding & redirect-to-private-IP blocking, gzip decompression bombs, XXE sitemaps, bounded crawl & truncation, HTML/CTA/spelling analyzers, link/image probing, FastAPI sync/async routes, HTML XSS escaping, Playwright console/viewport/a11y + browser egress blocking, AI grounding/fallbacks, and `CR-01` single-page non-expansion.
- **Live default-config E2E QA (`uvicorn qa_agent.main:app` on `127.0.0.1:8000`):** Verified `https://books.toscrape.com/` (`site` scope, 25 pages discovered/audited, 5 browser-checked, 66 findings, `crawl_truncated: true`, `ai_status: "disabled"`), `https://example.com/` (`page` scope, 1 page discovered/audited, 1 browser-checked, 5 findings), 7 SSRF API `422` rejections, unreachable `.invalid` domain handling, UI filters, JSON/HTML exports, `1440x900` & `390x844` responsive layouts (`0px` page overflow), keyboard `Tab` focus, and zero UI console/asset/`/favicon.ico` errors.
- **Live bounded evidence capture (`127.0.0.1:8765`, `MAX_CRAWL_PAGES=5`, `MAX_BROWSER_PAGES=2`):** Verified `https://books.toscrape.com/` (`8829bee05563`: 5 pages, 17 findings) and `https://example.com/` (`eb38e9eae712`: 1 page, 5 findings) saved under `evidence/`. See [docs/06-testing.md](06-testing.md).

## 7. Debugging case (`DBG-01`)
- **Reproduction:** Running `pytest` on M1/M2 failed 12 SSRF/link tests (`http://127.0.0.1/`, `http://[::1]/`, `http://169.254.169.254/...`, `http://10.0.0.1/`, etc. did not raise `UnsafeURLError`).
- **Hypothesis & investigation:** Checked `is_public_ip` unit tests (passed), then inspected `validate_and_normalize_url()` in `src/qa_agent/security/url_policy.py`.
- **Root cause:** `UnsafeURLError` subclassed `ValueError` and was raised inside the `try/except ValueError` block handling `ipaddress.ip_address()` non-IP hostname parsing, silently swallowing every IP-literal rejection.
- **Fix & verification:** Changed `UnsafeURLError` to inherit from `Exception` and scoped `try/except ValueError` strictly to `ipaddress.ip_address()`. Re-running `pytest` immediately turned all 12 failed SSRF cases green.

## 8. Mandatory change request (`CR-01`)
Documented impact analysis in [docs/08-change-request.md](08-change-request.md) prior to implementation. Added `AuditScope` (`site` | `page`), `fetch_single_target_page()`, orchestrator branching bypassing `robots.txt`/`sitemap.xml`/BFS crawl, accessible UI scope selector, and regression tests in `tests/integration/test_single_page_mode.py` proving `page` mode makes zero sitemap/robots/sibling HTML crawl requests while preserving all SSRF checks and single-page link/image/CTA reporting.

## 9. Evidence
Real artifacts captured from the live running server under `evidence/` (see [evidence/README.md](../evidence/README.md)):
- Desktop whole-site screenshot: `evidence/screenshots/desktop-site-audit.png`
- Mobile (`390x844`) responsive screenshot: `evidence/screenshots/mobile-site-audit.png`
- Desktop single-page (`CR-01`) screenshot: `evidence/screenshots/desktop-single-page-audit.png`
- Live UI WebM recording: `evidence/recordings/qa-agent-live-demo.webm`
- Sample exported reports: `evidence/reports/sample-report-site.json`, `evidence/reports/sample-report-site.html`, `evidence/reports/sample-report-single-page.json`

## 10. Limitations and risks
- **Live external AI enrichment not demonstrated:** No external AI API key is configured in local `.env`; all live runs therefore executed in deterministic mode (`ai_status: "disabled"`). `gemini_provider.py` and `openai_provider.py`, payload minimization, schema validation, and fallbacks are verified via mocked `AIProvider` suites (`tests/unit/test_ai_enrichment.py`, `tests/integration/test_api_and_export.py`), not live external LLM calls.
- **Bot protection / JS-heavy SPAs:** WAFs/CAPTCHAs returning 403/429 are reported honestly as limitations/heuristic warnings rather than bypassed; static HTML analyzers inspect initial HTML while Playwright captures runtime DOM/console errors up to `MAX_BROWSER_PAGES`.
- **In-memory job store:** Audits live in bounded process memory (`max_stored_audits=20`) and clear on server restart.
- **Playwright `route.fulfill` overhead:** Routing every browser subresource through `SafeAsyncFetcher` closes SSRF redirect vectors cleanly at the cost of slightly higher latency per browser-checked page.

## 11. Future improvements
1. Run an optional live smoke check against an active `AI_PROVIDER=gemini` or `openai` key when configured in `.env`.
2. Add optional SQLite persistence if multi-session audit history is required.
3. Integrate local bundled `axe-core` rules alongside deterministic DOM/ARIA checks for deeper WCAG contrast and ARIA pattern coverage.
4. Support scheduled diffs or CI CLI mode (`qa-agent audit --url ... --scope page --fail-on high`).

## 12. Reproduction
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -e ".[dev]"
python -m playwright install chromium

# Static & automated checks
.\.venv\Scripts\ruff.exe check src tests
.\.venv\Scripts\pytest.exe -v

# Start local web UI + API
.\.venv\Scripts\python.exe -m uvicorn qa_agent.main:app --host 127.0.0.1 --port 8000
```

## 13. Candidate reflection
Breaking the practical into strict Discovery -> Research -> Plan -> Whole-site MVP -> Debugging -> Change Request -> Evidence prevented premature complexity and made every requirement verifiable. The two biggest lessons were (1) security exceptions like `UnsafeURLError` should never share base classes with parser flow-control exceptions (`ValueError`), and (2) real live runs against public sites (`books.toscrape.com`, `example.com`) surface edge cases—such as block-element spacing triggering false repeated-word warnings and narrow mobile table column wrapping—that isolated unit fixtures alone can miss.
