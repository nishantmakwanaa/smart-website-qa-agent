# 08 — Mandatory change request: single-page audit

**Status:** Impact analysis completed against the whole-site MVP, and `CR-01` single-page mode is implemented and regression-tested (`2026-12-11`).

## Change request
After completing the initial whole-site QA prototype, add support for running QA against a **SINGLE PAGE** (`scope="page"`) instead of crawling the entire website (`scope="site"`).

## Impact analysis (mapped to actual MVP modules)
1. **API & Request Schemas (`src/qa_agent/schemas.py`):**
   - Add `AuditScope(StrEnum)` with `SITE = "site"` (default, preserving backward compatibility) and `PAGE = "page"`.
   - Add `scope: AuditScope = AuditScope.SITE` to `AuditCreateRequest`, `AuditCreateResponse`, and `AuditReport`.
2. **Orchestrator (`src/qa_agent/orchestrator.py`):**
   - Branch immediately before `discover_and_fetch_site(...)`:
     - When `request.scope == AuditScope.SITE`: run existing `discover_and_fetch_site(...)`.
     - When `request.scope == AuditScope.PAGE`: call a dedicated single-page fetch helper `fetch_single_target_page(request.url, fetcher, settings)` (`crawler/discovery.py`) that fetches **only** the submitted URL via `SafeAsyncFetcher` (preserving SSRF/redirect/MIME/byte caps while making zero requests to `/sitemap.xml`, `/robots.txt`, or sibling HTML pages).
   - Downstream HTML checks (`analyze_html_page`), single-page link/image reachability check (`check_resource_references`), Playwright browser check (`run_browser_checks` on that 1 page), report summary, and optional AI enrichment all reuse the exact same pipeline unchanged.
   - Note: `analyze_site_metadata_duplicates` naturally emits 0 cross-page duplicates when `len(page_records) == 1`.
   - In `check_resource_references`: single-page mode still verifies broken `<a href>` links and `<img src>` images referenced *on* that single page (HEAD / bounded header probe) without crawling HTML from sibling pages!
3. **Crawler / Discovery (`src/qa_agent/crawler/discovery.py`):**
   - Add `fetch_single_target_page(submitted_url, fetcher, settings) -> DiscoveryResult` returning a 1-item `DiscoveryResult` (`crawl_truncated=False`) without invoking `discover_sitemap_urls`, `fetch_robots_policy`, or `extract_same_origin_links`.
4. **UI & Exports (`src/qa_agent/templates/index.html`, `static/app.js`, `reporting/exporter.py`):**
   - Add an accessible scope selector (`Whole website` vs `Single page only`) with clear helper text explaining that single-page mode audits only the submitted URL and does not crawl sibling pages or sitemaps.
   - Display `Scope: site | page` in the UI report metadata header, progress messages, and self-contained HTML export (`export_report_html`), and in minimized AI telemetry (`build_minimized_payload`).
5. **Security & Compatibility:**
   - All `url_policy`, DNS pinning, redirect validation, byte/MIME caps, and Playwright `context.route` egress locks apply identically in both `site` and `page` scopes.
   - Default `scope=AuditScope.SITE` preserves existing API and test compatibility.

## Updated requirements
- **CR-FR-01:** User can select `site` or `page` scope via UI and `POST /api/audits`.
- **CR-FR-02:** In `page` mode, only the submitted URL is fetched as an audited page.
- **CR-FR-03:** Report schema, UI, and HTML/JSON exports clearly label `scope` (`site` vs `page`) and `normalized_url`.
- **CR-FR-04:** In `page` mode, zero HTTP requests are made to `/sitemap.xml`, `/robots.txt`, or sibling `<a href>` HTML pages during discovery.
- **CR-FR-05:** All 57 existing whole-site MVP tests continue to pass without regression.

## Updated tasks
- **CR-T01:** Add `AuditScope` enum and `scope` field to `schemas.py` + `build_minimized_payload`.
- **CR-T02:** Add `fetch_single_target_page` in `crawler/discovery.py` and branch cleanly in `orchestrator.py`.
- **CR-T03:** Add accessible scope radio/select control in `templates/index.html` + JS submission + report/export labels.
- **CR-T04:** Add orchestrator, API, and UI regression tests proving 0 sitemap/sibling crawl requests in `page` mode while link/image detection on that page still works.
- **CR-T05:** Update `docs/04-task-list.md`, `docs/06-testing.md`, and `docs/07-execution-log.md` after verification.

## Architecture changes
No new service or storage layer is needed. Add an explicit `AuditScope` branch in `AuditOrchestrator.execute` before the discovery component; keep `SafeAsyncFetcher`, deterministic analyzers, Playwright browser checks, AI enrichment, and report exporters shared.

## Implementation approach
1. Add `AuditScope` (`"site" | "page"`) to `schemas.py`.
2. Add `fetch_single_target_page()` in `crawler/discovery.py` (uses `SafeAsyncFetcher.fetch` directly on `submitted_url` only).
3. Branch on `request.scope` inside `AuditOrchestrator.execute()` and include `scope` in AI prompt context + HTML/UI metadata.
4. Update `templates/index.html` and `static/app.js` with an accessible scope selector (`fieldset`/`legend` radio group or `<select>`).
5. Add dedicated regression tests in `tests/integration/test_single_page_mode.py` tracking every `httpx.Request` path hitting `MockTransport` and asserting `sitemap.xml`, `robots.txt`, and sibling paths were NEVER requested (except if explicitly tested for link-checker behavior, or verifying `page_records` count == 1 and `pages_discovered == 1` and zero sibling HTML page crawls!).
   - *Design check:* Note that `check_resource_references()` still probes `<a href>` targets on the page via `HEAD`/`GET(..., read_body=False)` to satisfy *"Page mode still detects links as findings without crawling their destinations."* We can verify both: (a) 0 requests to `/sitemap.xml` or `/robots.txt`, (b) `pages_discovered == 1`, (c) links *from* sibling pages (2-hop) are never touched, and (d) `check_resource_references` flags broken `<a href>` on the target page via `HEAD` without crawling it as a page!
6. Run `ruff` + full `pytest` suite and verify all tests pass.

## Tests to add
- `test_single_page_mode_audits_exactly_one_page_and_skips_sitemap_and_siblings`:
  - Page `/` links to `/about` and `/broken-link`; `/about` links to `/deep`; `/sitemap.xml` lists `/secret-page`.
  - Verify `report["scope"] == "page"`, `pages_discovered == 1`, `/sitemap.xml` requested `0` times, `/robots.txt` requested `0` times, `/deep` requested `0` times, `/secret-page` requested `0` times, `/about` receives at most a `HEAD` reachability probe (never crawled/parsed into `report["pages"]`), and `/broken-link` is reported as a `broken_link` finding.
- `test_single_page_mode_rejects_ssrf_targets`
- `test_site_mode_remains_default_and_crawls_bounded_pages`
