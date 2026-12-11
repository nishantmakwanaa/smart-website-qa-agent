# 04 — Task list

Effort estimates are planning estimates, not actual elapsed time.  
AI tool verified: Antigravity CLI (`agy.exe 1.5.29`, model `gemini-4-hydrogen-xhigh` / `Gemini 4 Hydrogen (XHigh)`).

| ID | Task | Description | Dependencies | Acceptance criteria / expected output | Est. | AI | Status |
|---|---|---|---|---|---:|---|---|
| T01 | Discovery & assumptions | Inspect repo, map `ASSIGNMENT-SOURCE.md` requirements, log gaps, abuse cases, assumptions, and open questions | None | Updated `docs/01-discovery.md` with requirement matrix & gap notes | 25m | Yes | Verified |
| T02 | Library & AI research | Research official docs for FastAPI, HTTPX, BS4/lxml, defusedxml, Playwright, pytest, pyspellchecker, Gemini/OpenAI APIs | T01 | Updated `docs/02-ai-research.md` with verified URLs, versions, access date | 35m | Yes | Verified |
| T03 | Architecture & project skeleton | Finalize `docs/03-plan.md`, `pyproject.toml`, package layout (`src/qa_agent`), `config.py`, `schemas.py` | T01, T02 | Clean editable install (`pip install -e .[dev]`) and passing schema tests | 25m | Yes | Verified |
| T04 | URL safety policy & safe fetcher | Implement `url_policy.py` (IPv4/IPv6 classification, DNS check) and `http_client.py` (IP pinning via `sni_hostname`, hop-by-hop redirects, byte/MIME caps) | T03 | Unit & security tests pass for schemes, private IPs, redirects, DNS rebinding, zip bombs | 60m | Yes | Verified |
| T05 | Bounded discovery & crawl | Implement `robots.py`, `sitemap.py` (`defusedxml`), and `discovery.py` (bounded same-origin BFS crawl) | T04 | Integration tests verify sitemap XXE block, depth/page bounds, and truncation warning | 50m | Yes | Verified |
| T06 | Deterministic HTML & link checks | Implement `html_checks.py` (title, meta, H1/headings, images, CTAs, cautious spelling/content) and `link_checker.py` | T05 | Tests verify each deterministic check and cautious spelling filtering on HTML fixtures | 60m | Yes | Verified |
| T07 | Report builder, FastAPI & UI | Implement `builder.py`, `exporter.py` (JSON + escaped HTML), `orchestrator.py`, FastAPI routes, and accessible dashboard UI | T06 | End-to-end whole-site audit via API & UI passes integration tests | 60m | Yes | Verified |
| T08 | Browser checks (Playwright) | Implement `browser_checks.py` with SSRF-locked `context.route`, WS abort, console/pageerror, desktop/mobile viewports, DOM+ARIA accessibility | T07 | Browser fixture tests verify console capture, overflow detection, a11y checks, and SSRF egress block | 45m | Yes | Verified |
| T09 | AI enrichment & fallback | Implement `ai/` adapter (Google GenAI & OpenAI-compatible + `NoOp`), payload minimizer, schema + finding-ID validation | T07 | Mocked tests verify valid enrichment, malformed JSON fallback, unknown ID rejection, disabled mode | 45m | Yes | Verified |
| T10 | Testing & debugging case (`DBG-01`) | Run full static + test checks (`ruff`, `pytest`), investigate/document one real defect end-to-end | T04–T09 | Updated `docs/06-testing.md` & `docs/07-execution-log.md` with real command outputs & defect trace | 45m | Yes | Verified |
| T11 | Change request impact analysis | Inspect implemented MVP and write concrete impact analysis, requirements, architecture changes, and test plan for single-page mode | T07, T10 | Reviewed update to `docs/08-change-request.md` before coding `CR-01` | 15m | Yes | Verified |
| T12 | Single-page mode (`CR-01`) | Add `scope: "site" \| "page"` to request schema, UI selector, and orchestrator branch bypassing discovery | T11 | Regression tests prove 0 requests to `sitemap.xml` or sibling pages in `page` mode; site mode passes | 30m | Yes | Verified |
| T13 | Live evidence & final report | Run live demo against approved public URLs, capture desktop/mobile screenshots, WebM recording, sample reports, complete `README.md` & `docs/FINAL-REPORT.md` | T12 | Populated `evidence/`, clean setup verification, completed `docs/FINAL-REPORT.md` | 30m | Yes | Verified |
