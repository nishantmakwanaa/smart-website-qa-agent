# 04 — Task list

Effort estimates are planning estimates, not actual elapsed time. AI tool: Antigravity CLI as configured; record exact model/config per session.

| ID | Task | Dependencies | Acceptance criteria / output | Estimate | AI |
|---|---|---|---|---:|---|
| T01 | Discovery and assumptions | None | Requirements mapped; risks and scope documented | 25m | Yes |
| T02 | Library/provider research | T01 | Official sources and decisions recorded | 35m | Yes |
| T03 | Architecture and project skeleton | T01,T02 | Reproducible structure and API contracts | 25m | Yes |
| T04 | URL safety policy | T03 | Reject unsafe schemes/addresses/redirects; tests | 60m | Yes |
| T05 | Bounded discovery and fetch | T04 | Sitemap/crawl within origin and hard limits | 50m | Yes |
| T06 | Deterministic HTML checks | T05 | Links, images, metadata, headings, CTA, text signals | 60m | Yes |
| T07 | Report schema and API/UI | T06 | End-to-end whole-site report | 60m | Yes |
| T08 | Browser checks | T07 | Console, selected viewports, accessibility checks | 45m | Yes |
| T09 | AI evidence enrichment | T07 | Validated output, evidence references, fallback | 45m | Yes |
| T10 | Test and debugging exercise | T04-T09 | Test results and real defect record | 45m | Yes |
| T11 | Change request analysis | T07,T10 | Impact, requirements, task and test updates written before code | 15m | Yes |
| T12 | Single-page mode | T11 | Exactly one page audited; regression test prevents expansion | 30m | Yes |
| T13 | Evidence and final report | T12 | Actual screenshots/video/sample report; final documentation | 30m | Yes |

## Status tracking
Update each task status (Not started / In progress / Verified / Deferred) and link commits/tests. Do not mark verified without evidence.
