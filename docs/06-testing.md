# 06 — Testing

**Status:** Test plan; results pending implementation.

## Strategy
- Unit tests: URL parsing, IP classification, origin matching, normalization, report schema, each analyzer.
- Security tests: private/loopback/link-local IPv4 and IPv6, alternate encodings, redirects to blocked targets, DNS changes, credentials in URL, oversized bodies, unsupported MIME, crawl loops.
- Integration tests: mocked HTTP responses, sitemap parsing, partial page failures, API validation, report generation.
- Browser tests: console error capture, viewport dimensions, inaccessible controls/alt text where practical.
- AI tests: valid response, malformed JSON, timeout, provider error, unknown finding IDs, unsupported claims, no-AI fallback.
- Change-request tests: single-page mode must make no sibling-page or sitemap crawl requests.
- Manual smoke: launch app, audit a controlled local fixture only through an explicitly safe test harness, inspect report and exports.

## Test matrix
| ID | Scenario | Expected result | Result |
|---|---|---|---|
| QA-T01 | Invalid URL / unsupported scheme | Rejected with clear validation error | Pending |
| QA-T02 | Loopback/private target | Blocked before fetch | Pending |
| QA-T03 | Redirect to blocked IP | Blocked at redirect boundary | Pending |
| QA-T04 | Sitemap + same-origin crawl | Bounded pages discovered | Pending |
| QA-T05 | Broken link/image fixture | Evidence-backed finding | Pending |
| QA-T06 | Missing title/meta/H1 fixture | Findings emitted | Pending |
| QA-T07 | Malformed/empty HTML | Graceful partial result | Pending |
| QA-T08 | AI provider unavailable | Deterministic report still returned | Pending |
| QA-T09 | AI references unknown finding | Enrichment rejected | Pending |
| QA-T10 | Responsive viewport checks | Results include viewport evidence | Pending |
| QA-T11 | Single-page mode | Only submitted page audited | Pending |
| QA-T12 | Crawl limit reached | Explicit partial-scan warning | Pending |

## Actual run results
No tests have been run yet. Record exact command, date, pass/fail counts, and relevant output after implementation. Never replace pending with pass without execution.
