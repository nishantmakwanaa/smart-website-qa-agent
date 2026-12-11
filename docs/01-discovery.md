# 01 — Discovery

**Status:** Initial discovery draft; validate assumptions during implementation.

## Problem
A QA engineer needs a repeatable way to inspect a public website and receive actionable, evidence-backed quality findings without manually checking every page.

## Primary user and journey
A developer/QA engineer enters a public URL, selects an audit scope, starts an audit, sees progress, and reviews/filter/exports findings. Initial milestone: whole-site audit. Mandatory later change: single-page audit.

## Requirements mapped to assignment
| ID | Requirement | Source |
|---|---|---|
| FR-01 | Validate submitted website URL | Assignment §3, p.1 |
| FR-02 | Discover URLs via sitemap and/or controlled crawl | §3, p.1 |
| FR-03 | Analyze full website | §3, p.1 |
| FR-04 | Detect broken links and inaccessible URLs | §3, p.2 |
| FR-05 | Detect broken/missing images | §3, p.2 |
| FR-06 | Inspect title and meta description | §3, p.2 |
| FR-07 | Inspect H1 and heading structure | §3, p.2 |
| FR-08 | Flag obvious spelling/content issues | §3, p.2 |
| FR-09 | Detect CTAs and destinations where feasible | §3, p.2 |
| FR-10 | Capture console/runtime errors where practical | §3, p.2 |
| FR-11 | Check selected responsive viewports | §3, p.2 |
| FR-12 | Perform basic accessibility checks | §3, p.2 |
| FR-13 | Report issue, severity, page, evidence, suggested action | §3, p.2 |
| AI-01 | AI classifies/summarizes content issues, recommends and prioritizes based on evidence | §4, p.2 |
| CR-01 | Add single-page audit after initial version and document impact first | §9, p.4 |
| DBG-01 | Record a real defect investigation end-to-end | §10, p.4 |

## Assumptions to validate
- Only public HTTP/HTTPS websites are in scope.
- Default crawling is limited to the submitted origin.
- A bounded crawl (page/depth/time limits) is acceptable for a practical prototype.
- The report is generated synchronously for a small bounded run; background jobs may be added only if needed.
- Browser checks are best-effort because sites may block automation or require authentication.
- No authentication, form submission, checkout, or destructive interaction is permitted.

## Non-functional requirements
Security-first URL fetching; predictable resource limits; clear partial-failure handling; usable keyboard-accessible UI; reproducible local setup; typed report schema; deterministic fallback without AI; useful tests; transparent limitations.

## Risks
SSRF and DNS rebinding; redirect abuse; crawl traps/calendar URLs; rate limiting; flaky third-party websites; false-positive spelling checks; browser resource use; AI hallucination; API key exposure; cross-origin scope expansion.

## Out of scope for MVP
Authenticated/private sites, full SEO ranking, load/stress testing, visual pixel-diff across browsers, form submission, remediation auto-apply, exhaustive language proofreading, continuous monitoring.

## Open questions
- Which AI provider/API credentials and model are available for this assessment?
- Which target website should be used for the demonstration?
- Is deployment expected, or is a reproducible local demo sufficient?
- Which viewport sizes and page cap should be selected?

## Acceptance criteria
Each FR has a test or explicitly documented limitation. Invalid/private URLs are rejected safely. Whole-site crawl stays within configured bounds and origin. Every reported issue has page and evidence. AI output is schema-validated and evidence-grounded; disabling AI leaves a useful report. Setup works from a clean environment. Single-page mode is implemented only after change-request analysis and never expands to sibling pages.
