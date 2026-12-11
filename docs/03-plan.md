# 03 — Plan

## Proposed architecture
Browser UI → FastAPI endpoints → audit orchestrator → discovery/fetch layer → deterministic analyzers → optional AI enrichment → normalized report.

### Modules
- URL policy: parsing, DNS/IP validation, redirect checks, origin enforcement.
- Discovery: sitemap parsing and bounded crawl queue.
- Fetch: async HTTP with timeouts, byte caps, MIME allowlist, bounded concurrency.
- HTML analyzers: links, images, metadata, headings, CTAs, text heuristics.
- Browser analyzer: console/runtime events, viewport checks, accessible checks where practical.
- AI adapter: schema-constrained evidence-based explanations and prioritization.
- Report: typed schema, JSON export, UI rendering.

## Data flow
1. Validate URL and resolve host safely.
2. Discover a bounded set of same-origin pages.
3. Fetch each page safely; record failures rather than aborting all pages.
4. Parse HTML and run deterministic checks.
5. Optionally run isolated browser checks within the same safe network policy.
6. Deduplicate and normalize findings.
7. Send minimized evidence to AI for optional enrichment.
8. Validate AI response; merge only allowed enrichment fields.
9. Return report with run metadata, pages scanned, findings, and limitations.

## Technology choices (provisional)
Python 3.12+, FastAPI, Pydantic, HTTPX, BeautifulSoup/lxml, Playwright, pytest. Confirm supported versions and browser install steps before pinning. A lightweight frontend can be selected after a quick UI spike; avoid unnecessary database/queue for a bounded prototype.

## Milestones
M0 Discovery/research/docs.
M1 URL policy + safe fetch + discovery.
M2 Deterministic HTML checks and report schema.
M3 API/UI and whole-site end-to-end flow.
M4 Browser console/responsive/accessibility checks.
M5 AI enrichment and failure fallback.
M6 tests, debugging evidence, sample report.
M7 documented single-page change request and implementation.
M8 final evidence and report.

## API sketch (subject to validation)
- POST /api/audits — submit URL and scope.
- GET /api/audits/{audit_id} — retrieve status/result if asynchronous execution is selected.
- GET /api/health — health check.
A synchronous response may be simpler for a strictly bounded MVP; decide after prototype measurement.

## Security design
See AGENTS.md and .agent/workflows/review-security.md. Browser traffic must be constrained too; HTTP-layer validation alone is insufficient.

## Definition of done
Working clean install, usable UI/API, each supported check backed by tests, representative report, no known critical security issue, documented limitations, and evidence from an actual run.
