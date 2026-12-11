# 03 — Architecture and Implementation Plan

**Status:** Approved by candidate and executed through M8 (2026-12-11). API contract reflects MVP plus `CR-01` (`scope: "site" | "page"`).

## High-level architecture
```text
Browser UI (HTML/CSS/JS)
   │  POST /api/audits, GET /api/audits/{id}, GET /api/audits/{id}/export
   ▼
FastAPI Service (`src/qa_agent/api/`)
   │
   ▼
AuditOrchestrator & In-Memory JobManager (`orchestrator.py`)
   ├──► 1. URL Policy & Hardened Fetcher (`security/url_policy.py`, `security/http_client.py`)
   │         • Scheme/credential/port check, explicit DNS resolution, IPv4/IPv6 blocklist
   │         • IP-pinned TLS (`sni_hostname` + `Host`), hop-by-hop redirect validation
   │         • Streaming compressed + decompressed byte caps, MIME allowlist
   ├──► 2. Discovery (`crawler/robots.py`, `crawler/sitemap.py`, `crawler/discovery.py`)
   │         • `robots.txt` rules, `defusedxml` sitemap parser, bounded same-origin BFS
   ├──► 3. Deterministic HTML & Link Analyzers (`analyzers/html_checks.py`, `link_checker.py`)
   │         • Title, meta description, H1/headings, images, CTAs, broken links, content/spelling heuristics
   ├──► 4. Browser Analyzer (`analyzers/browser_checks.py`)
   │         • Isolated headless Chromium (`Playwright`), SSRF-locked `context.route`, WS blocked
   │         • Console/pageerror capture, desktop (`1440x900`) & mobile (`390x844`) responsive checks, DOM+ARIA accessibility
   ├──► 5. Report Builder (`reporting/builder.py`, `reporting/exporter.py`)
   │         • Deterministic finding IDs (`QA-XXXXXXXX`), severity/confidence tagging, JSON + escaped HTML export
   └──► 6. Optional AI Enrichment (`ai/enricher.py`, `ai/gemini_provider.py`, `ai/openai_provider.py`)
             • Minimized payload + untrusted-data delimiters + strict Pydantic validation
             • Finding-ID grounding guard; automatic fallback to deterministic report if disabled/unavailable
```

## Concrete repository layout
```text
pyproject.toml
.env.example
src/qa_agent/
├── __init__.py
├── config.py
├── schemas.py
├── security/
│   ├── __init__.py
│   ├── url_policy.py
│   └── http_client.py
├── crawler/
│   ├── __init__.py
│   ├── robots.py
│   ├── sitemap.py
│   └── discovery.py
├── analyzers/
│   ├── __init__.py
│   ├── html_checks.py
│   ├── link_checker.py
│   └── browser_checks.py
├── ai/
│   ├── __init__.py
│   ├── base.py
│   ├── gemini_provider.py
│   ├── openai_provider.py
│   └── enricher.py
├── reporting/
│   ├── __init__.py
│   ├── builder.py
│   └── exporter.py
├── orchestrator.py
├── api/
│   ├── __init__.py
│   ├── app.py
│   └── routes.py
├── templates/
│   └── index.html
└── static/
    ├── styles.css
    └── app.js
tests/
├── conftest.py
├── unit/
├── security/
├── integration/
└── browser/
```

## Core data flow (Whole-site MVP)
1. **Submission & validation (`FR-01`, `SEC-01`–`SEC-03`):** User submits a URL via UI or `POST /api/audits`. `url_policy.validate_and_normalize_url()` enforces `http`/`https`, rejects embedded credentials (`user:pass@`), normalizes trailing/fragment components while preserving meaningful query strings, resolves DNS via `socket.getaddrinfo`, and blocks loopback, private, link-local, multicast, reserved, unspecified, CGNAT, and cloud metadata IPs.
2. **Job execution (`NFR-01`, `NFR-02`):** `AuditJobManager` registers a bounded in-memory audit record (retaining max 20 recent audits) and runs `AuditOrchestrator` asynchronously so the UI can poll live stage progress via `GET /api/audits/{audit_id}` (and tests/API clients can also await completion cleanly).
3. **Bounded discovery (`FR-02`, `FR-03`, `SEC-05`–`SEC-07`):**
   - Fetch `/robots.txt` safely (optional; missing `robots.txt` allows crawling; unparseable/5xx is recorded as limitation).
   - Fetch `/sitemap.xml` (and sitemap referenced in `robots.txt`) using `defusedxml.ElementTree` to avoid XXE/entity expansion. Filter strictly to same origin and respect `robots.txt` disallow rules.
   - Run bounded BFS crawl starting from the normalized submitted URL up to `MAX_CRAWL_DEPTH=2` and `MAX_CRAWL_PAGES=25`, canonicalizing URLs to prevent fragment/infinite-trap duplicates. If the limit is reached, record `crawl_truncated=True` with explicit warning.
4. **Deterministic HTML & link checks (`FR-04`–`FR-09`):**
   - Each fetched HTML document (`text/html` / `application/xhtml+xml`, within `MAX_RESPONSE_BYTES=2_000_000` compressed and decompressed) is parsed once via `BeautifulSoup(html, "lxml")`.
   - Analyzers check: `<title>` presence/length, `<meta name="description">` presence/length, `<h1>` count and skipped heading levels (`h1`->`h3`), `<img>` missing `src` or broken image URLs, CTA elements (`<button>`, `a[role=button]`, primary CTA links/buttons) and their detectable `href`/form/action destinations, and cautious English spelling/content quality signals (`pyspellchecker` + placeholder/broken-template patterns, tagged `confidence="heuristic"`).
   - `link_checker.py` verifies unique internal & external links and image `src` URLs (capped per audit, bounded concurrency, `HEAD` with ranged `GET` fallback) through `SafeAsyncFetcher` so every check enforces SSRF/redirect rules.
5. **Isolated browser checks (`FR-10`–`FR-12`, `SEC-04`):**
   - For up to `MAX_BROWSER_PAGES=5` representative pages (always including the submitted entry URL), headless Chromium opens isolated `BrowserContext`s with `route_web_socket` aborted and `context.route("**/*", ...)` filtering all network egress through our SSRF policy.
   - Captures `console` (`error`/`warning`) and `pageerror` uncaught exceptions.
   - Evaluates desktop (`1440x900`) and mobile (`390x844`) viewports for horizontal overflow (`documentElement.scrollWidth > window.innerWidth`), missing `<meta name="viewport">`, and off-screen/zero-dimension clipped controls.
   - Runs deterministic DOM + `aria_snapshot()` accessibility checks: missing `html[lang]`, missing `alt` attributes, unlabeled form inputs, buttons/links without accessible names, missing `<main>` landmark, and `tabindex > 0`.
6. **Report normalization & deterministic IDs (`FR-13`):**
   - Every finding gets a stable deterministic ID (`QA-<8-HEX>`), `check_key`, `category`, `severity` (`critical` | `high` | `medium` | `low` | `info`), `confidence` (`confirmed` | `heuristic`), `page_url`, `evidence` (observed snippet/status/selector/viewport), and `suggested_action`.
7. **Optional AI enrichment (`AI-01`–`AI-06`, `SEC-08`):**
   - If `AI_PROVIDER` and `AI_API_KEY` are configured, `AIEnricher` constructs a minimized payload (summary stats, compact findings list, and short untrusted content snippets <=300 chars wrapped as untrusted data).
   - Provider adapter calls `google-genai` or OpenAI-compatible structured output returning `AIEnrichmentResponse`.
   - Grounding validator discards any AI item referencing an unknown `finding_id` and merges non-destructive enrichments (`summary`, `priority_order`, `issue_clusters`, `spelling_triage`, `finding_annotations`) while preserving all raw deterministic evidence untouched. On missing key, timeout, API error, or invalid JSON, `ai_status` is recorded (`disabled` / `unavailable` / `validation_failed`) and the complete deterministic report is returned.
8. **Exports & UI (`NFR-02`):**
   - Web UI displays run progress, summary cards, severity/category/page filters, finding evidence drawers, AI summary (clearly labeled separately from deterministic findings), and limitations.
   - `GET /api/audits/{id}/export?format=json|html` exports machine-readable JSON or a self-contained HTML report with all untrusted strings HTML-escaped.

## API contract sketch (MVP)
- `GET /` — Accessible web dashboard (`HTMLResponse`).
- `GET /api/health` — Returns service health, Python/Playwright readiness, and whether AI enrichment is configured (`enabled`/`disabled`, never exposing keys).
- `POST /api/audits` — Validates `{ "url": "...", "run_browser_checks": true, "enable_ai": true }` -> returns `{ "audit_id": "...", "status": "queued" }` (`202 Accepted`), or supports `?wait=true` for synchronous test/CLI use. *(Note: `scope` parameter is deferred to `CR-01` in M7 after MVP + impact analysis are verified.)*
- `GET /api/audits/{audit_id}` — Returns current status, progress stage/counts, and full `AuditReport` once completed.
- `GET /api/audits/{audit_id}/export?format=json|html` — Downloads report artifact.

## Security architecture
- **Two-layer SSRF boundary:** Both HTTPX (`SafeAsyncFetcher`) and Playwright (`context.route` + `route_web_socket`) enforce the exact same `url_policy` validator.
- **No DNS rebinding TOCTOU:** `SafeAsyncFetcher` resolves DNS once per hop, validates all returned IPs, connects directly to the pinned IP, and supplies `Host` + `extensions={"sni_hostname": host}` with `follow_redirects=False`.
- **Decompression-bomb & Slowloris defense:** Check `Content-Length` before streaming, stream chunks via `aiter_bytes()`, bound both wire bytes (`num_bytes_downloaded`) and decompressed bytes, and enforce per-request timeouts (`10s`) plus per-audit total wall-clock budget (`120s`).
- **XML & XSS defense:** Parse `sitemap.xml` with `defusedxml.ElementTree`; escape all untrusted scraped values in Jinja2/DOM rendering (`textContent`, never `innerHTML`) and HTML exports (`html.escape`).

## Milestones
- **M0 — Discovery, Research & Planning (Current):** Validate requirements, record gaps, complete `01-discovery.md`–`04-task-list.md` and `05-ai-usage.md`/`07-execution-log.md`.
- **M1 — Project Skeleton, URL Policy, Safe Fetch & Discovery:** `pyproject.toml`, config, `url_policy`, `SafeAsyncFetcher`, `robots.py`, `sitemap.py`, `discovery.py` + unit/security tests.
- **M2 — Deterministic HTML Checks, Link Checker & Report Schema:** `schemas.py`, `html_checks.py`, `link_checker.py`, `builder.py` + unit/integration tests.
- **M3 — FastAPI Backend, Web UI & Whole-Site Flow:** `orchestrator.py`, `api/`, `templates/index.html`, `static/`, `exporter.py` + API integration tests.
- **M4 — Playwright Browser Checks:** `browser_checks.py` (SSRF route lock, console/pageerror, desktop/mobile viewports, DOM+ARIA accessibility) + browser tests.
- **M5 — AI Enrichment Adapter & Grounding Fallback:** `ai/` providers + payload minimizer + schema/ID validation + mocked AI tests.
- **M6 — Testing Hardening & Real Debugging Investigation (`DBG-01`):** Run full check suite (`ruff`, `pytest`), verify real/controlled defect lifecycle, document in `06-testing.md` and `07-execution-log.md`.
- **M7 — Mandatory Change Request (`CR-01`):** Update `docs/08-change-request.md` against actual codebase, implement `scope: "site" | "page"`, UI selector, and non-expansion regression tests.
- **M8 — Live Evidence, Sample Report & Final Report:** Run reproducible clean-env checks, capture real desktop/mobile screenshots, recording (if supported), and sample report under `evidence/`, complete `README.md` and `docs/FINAL-REPORT.md`.

## Definition of Done
1. Clean reproducible install and passing `ruff` + `pytest` suite.
2. Whole-site and single-page modes working end-to-end with verified non-expansion tests for `page` mode.
3. SSRF, redirect, DNS rebinding, zip-bomb, XXE, and browser egress defenses covered by passing security tests.
4. Genuine debugging investigation, sample QA report, desktop/mobile screenshots, and documentation completely accurate with zero fabricated metrics.
