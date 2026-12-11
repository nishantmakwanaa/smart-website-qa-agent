# 08 — Mandatory change request: single-page audit

**Status:** Planned analysis; finalize after the whole-site MVP is implemented and tested. Do not implement before this analysis is reviewed.

## Change request
Add support for running QA against one supplied page instead of the entire website.

## Impact analysis
- API input needs an explicit scope enum (for example `site` or `page`).
- UI needs an unambiguous scope selector and clear explanation of behavior.
- Orchestrator must branch before discovery: page mode queues only the normalized submitted URL.
- Existing analyzers should be reusable against one fetched document.
- Report metadata must identify scope and requested URL.
- Page mode must not request sitemap.xml, parse sibling links into a crawl queue, or follow discovered links.
- Security, limits, and browser egress restrictions remain identical.
- Existing whole-site behavior must remain unchanged.

## Updated requirements
- CR-FR-01: User can select single-page scope.
- CR-FR-02: Only the supplied page is fetched and analyzed.
- CR-FR-03: Report clearly labels single-page scope.
- CR-FR-04: No sibling URL or sitemap fetch is made in page mode.
- CR-FR-05: Whole-site mode regression tests continue to pass.

## Updated tasks
- CR-T01: Add scope field and validation to request schema.
- CR-T02: Add page-mode orchestration path bypassing discovery.
- CR-T03: Add UI scope selector and explanatory text.
- CR-T04: Add API, orchestrator, and regression tests proving no crawl expansion.
- CR-T05: Update README, API docs, and sample report.

## Architecture changes
No new service is required. Add a scope decision in the orchestrator before the discovery component; keep the fetch/analyzer/report pipeline shared.

## Implementation approach
1. Confirm whole-site MVP and baseline tests are complete.
2. Review this impact analysis and update it based on actual architecture.
3. Add explicit scope enum with safe default.
4. Route page mode directly to a one-item page list.
5. Ensure browser analyzer navigates only to the submitted page.
6. Add network-call assertions proving sitemap and sibling links are untouched.
7. Run all existing tests and update docs.

## Tests to add/update
- Page mode audits exactly one requested URL.
- Page mode does not fetch sitemap.xml.
- Page mode does not request linked sibling pages.
- Page mode still detects links as findings without crawling their destinations.
- Invalid/private URL protections apply in both scopes.
- Site mode continues bounded discovery.
