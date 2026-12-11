# 06 — Testing

**Status:** All planned automated tests (`QA-T01`–`QA-T13`) and live smoke runs verified on **2026-12-11** (`60 passed in 6.01s`, `ruff check` 0 errors).

## Strategy
- **Unit tests:** URL normalization, IPv4/IPv6 classification, origin matching, deterministic finding IDs, Pydantic schema validation, HTML/content/spelling analyzers (including block-boundary repeated-word check), AI payload minimization and grounding validation.
- **Security tests:** Loopback/private/link-local/multicast/reserved/CGNAT/metadata IPs (IPv4, IPv6, IPv4-mapped IPv6, 6to4, integer/hex/octal/shorthand IP literals), embedded credentials, non-HTTP(S) schemes, redirect-to-blocked-IP, simulated DNS rebinding (TOCTOU IP swap), gzip decompression bombs, unsupported MIME types, XML XXE sitemaps, concurrent redirect deduplication, HTML report XSS escaping, browser SSRF egress & subresource redirect blocking.
- **Integration tests:** Mocked HTTP transport (`httpx.MockTransport`), sitemap + robots parsing, partial page failures, FastAPI `/api/health`, `/api/audits` (sync + async polling), `/api/audits/{id}`, `/export`, full whole-site flow with Playwright + mocked AI, and `CR-01` single-page non-expansion regression tests.
- **Browser tests:** Headless Chromium (`160.0.8195.19`) via `context.route` intercept, console/pageerror capture, desktop (`1440x900`) & mobile (`390x844`) horizontal overflow detection, accessibility checks (`html[lang]`, `<main>`, unlabeled inputs, unnamed interactive elements, `tabindex > 0`, `aria_snapshot()`).
- **AI tests:** Valid structured enrichment response, unknown `finding_id` stripping & pure-hallucination rejection, malformed schema fallback, provider error fallback, disabled-AI mode.
- **Change-request tests (`CR-01`):** Single-page mode makes 0 requests to `sitemap.xml`, `robots.txt`, sitemap entries, or sibling pages (`GET` crawl) while auditing the supplied page under identical SSRF bounds.
- **Live manual/automated smoke:** Launched `uvicorn qa_agent.main:app`, audited public targets `https://books.toscrape.com/` (`site` scope, bounded to 5 pages) and `https://example.com/` (`page` scope), inspected UI screenshots and exported reports.

## Test matrix

| ID | Scenario | Expected result | Result |
|---|---|---|---|
| QA-T01 | Invalid URL / unsupported scheme / credentials | Rejected with clear 422 validation error | Verified (2026-12-11, `test_ssrf_and_fetch.py`, `test_api_and_export.py`) |
| QA-T02 | Loopback / private / metadata / alternate IP literal | Blocked before network socket connection | Verified (2026-12-11, `test_ssrf_and_fetch.py`) |
| QA-T03 | Redirect to blocked IP (HTTP & browser layer) | Blocked at redirect hop before follow-up request | Verified (2026-12-11, `test_ssrf_and_fetch.py`, `test_browser_checks.py`) |
| QA-T04 | DNS rebinding simulation & IP pinning | Pinned connection uses validated IP + `sni_hostname`; rebind rejected | Verified (2026-12-11, `test_ssrf_and_fetch.py`) |
| QA-T05 | Oversized / decompression bomb response | Stream aborted at decompressed byte cap | Verified (2026-12-11, `test_ssrf_and_fetch.py`) |
| QA-T06 | Malicious XXE `sitemap.xml` | Rejected safely by `defusedxml` without crash | Verified (2026-12-11, `test_discovery.py`) |
| QA-T07 | Sitemap + bounded same-origin crawl + limit cap | Bounded pages discovered; `crawl_truncated` warning emitted | Verified (2026-12-11, `test_discovery.py`) |
| QA-T08 | Broken links, broken images, missing title/meta/H1, CTAs | Evidence-backed findings emitted with deterministic IDs | Verified (2026-12-11, `test_html_checks.py`, `test_link_checker.py`) |
| QA-T09 | Cautious spelling/content heuristics | Flags clear typos/placeholders while ignoring code/non-English/adjacent tags; tagged `heuristic` | Verified (2026-12-11, `test_html_checks.py`) |
| QA-T10 | Malformed / empty / partially failing pages + XSS escaping | Graceful partial result; HTML exports escape `<script>` | Verified (2026-12-11, `test_api_and_export.py`) |
| QA-T11 | Browser console errors, responsive overflow, a11y checks | Viewport & DOM/console findings include observed evidence | Verified (2026-12-11, `test_browser_checks.py`) |
| QA-T12 | AI unavailable / invalid JSON / unknown finding ID | Deterministic report preserved; invalid AI claims discarded | Verified (2026-12-11, `test_ai_enrichment.py`) |
| QA-T13 | Single-page mode (`CR-01`) | Only submitted page audited; 0 sitemap/robots/sibling crawl requests | Verified (2026-12-11, `test_single_page_mode.py`) |

## Actual run results
- **Automated static + test suite (2026-12-11, after all Phase 4 fixes & final code edits):**
  - `.\.venv\Scripts\ruff.exe check src tests` -> `All checks passed!` (exit `0`)
  - `.\.venv\Scripts\pytest.exe -v` -> `60 passed in 6.91s` (exit `0`; mocked HTTP/DNS fixtures + real headless Chromium `160.0.8195.19`)
- **Live end-to-end QA against running `uvicorn qa_agent.main:app` on `127.0.0.1:8000` (default runtime config, 2026-12-11):**
  - API & SSRF negative checks: `GET /api/health` (`200`), 7 SSRF/scheme/credential/obfuscated-IP payloads (`422`), blank UI submit validation, UI SSRF rejection banner, and unreachable `.invalid` domain graceful `page_fetch_failed` result.
  - Whole-site audit (`scope="site"`, default `MAX_CRAWL_PAGES=25`, `MAX_CRAWL_DEPTH=2`, `MAX_BROWSER_PAGES=5`) on `https://books.toscrape.com/` (`902ce5a87326`): `pages_discovered: 25`, `pages_audited: 25`, `browser_pages_checked: 5`, `total_findings: 66` (`31` medium, `35` low), `crawl_truncated: true`, `ai_status: "disabled"`, JSON/HTML exports valid, interactive severity/category/search filters verified (`66` -> `31` / `25` / `5` -> `66`).
  - Single-page audit (`scope="page"`) on `https://example.com/` (`f38bba3ba7cd`): `pages_discovered: 1`, `pages_audited: 1`, `browser_pages_checked: 1`, `total_findings: 5` (`1` high, `1` medium, `3` low), `crawl_truncated: false`, `ai_status: "disabled"`.
  - Desktop (`1440x900`) & Mobile (`390x844`) UI checks: `page_overflow=0px`, keyboard `Tab` navigation to `.skip-link`, `submit_btn` height `44px`, `0` UI console errors, `0` page errors, `0` static asset errors, and `0` `/favicon.ico` 404s in server logs after Phase 4 fixes.
- **Live bounded evidence capture (`127.0.0.1:8765`, `MAX_CRAWL_PAGES=5`, `MAX_CRAWL_DEPTH=1`, `MAX_BROWSER_PAGES=2`, 2026-12-11):**
  - Whole-site `https://books.toscrape.com/` (`8829bee05563`): `5` pages discovered & audited, `2` browser-checked, `17` findings (`8` medium, `9` low), `ai_status: "disabled"`.
  - Single-page `https://example.com/` (`eb38e9eae712`): `1` page discovered & audited, `1` browser-checked, `5` findings, `ai_status: "disabled"`.
- **Explicit AI disclosure:** No live external AI API key was configured in `.env`; therefore all live application runs used deterministic mode (`ai_status: "disabled"`). Live external LLM calls were not demonstrated; AI adapters (`gemini_provider.py`, `openai_provider.py`), payload minimization, grounding checks, and fallbacks were verified via mocked providers in `tests/unit/test_ai_enrichment.py` and `tests/integration/test_api_and_export.py`.
