# Evidence directory

Store only genuine artifacts captured from the running application:
- `screenshots/`: desktop (`1440x900`) and mobile (`390x844`) screenshots, with target URL and timestamp noted.
- `recordings/`: short real screen recording demonstrating URL entry, scan, findings, and report.
- `reports/`: actual generated JSON/HTML sample reports with sensitive details redacted.

Do not use generated mockups or fabricated data as proof of implementation. Keep file sizes reasonable and never capture secrets, tokens, cookies, or private user data.

## Captured artifacts index (2026-12-11)

Captured live against `uvicorn qa_agent.main:app` (`127.0.0.1:8765`) driving headless Chromium (`Playwright 1.66.0` / Chromium `160.0.8195.19`) with bounded demo limits (`MAX_CRAWL_PAGES=5`, `MAX_CRAWL_DEPTH=1`, `MAX_BROWSER_PAGES=2`, `MAX_LINK_CHECKS_PER_AUDIT=25`, deterministic mode `ai_status: "disabled"` because no external AI API key is configured):

| Artifact | Type | Target URL & Scope | Details |
|---|---|---|---|
| `screenshots/desktop-site-audit.png` | PNG (`386,980` bytes) | `https://books.toscrape.com/` (`site`) | `1440x900` full-page capture (`8829bee05563`): 5 pages discovered & audited, 2 browser-checked, 17 deterministic findings |
| `screenshots/mobile-site-audit.png` | PNG (`210,656` bytes) | `https://books.toscrape.com/` (`site`) | `390x844` mobile responsive UI capture of audit `8829bee05563` |
| `screenshots/desktop-single-page-audit.png` | PNG (`176,068` bytes) | `https://example.com/` (`page`, `CR-01`) | `1440x900` capture (`eb38e9eae712`): 1 page discovered & audited, 1 browser-checked, 5 findings |
| `recordings/qa-agent-live-demo.webm` | WebM (`2,539,300` bytes) | `https://books.toscrape.com/` & `https://example.com/` | Real browser recording of URL entry, scope selection, live progress polling, findings review, and scope switch |
| `reports/sample-report-site.json` | JSON (`18,101` bytes) | `https://books.toscrape.com/` (`site`) | Downloaded directly from `/api/audits/8829bee05563/export?format=json` |
| `reports/sample-report-site.html` | HTML (`13,621` bytes) | `https://books.toscrape.com/` (`site`) | Downloaded directly from `/api/audits/8829bee05563/export?format=html` |
| `reports/sample-report-single-page.json` | JSON (`4,143` bytes) | `https://example.com/` (`page`) | Downloaded directly from `/api/audits/eb38e9eae712/export?format=json` |
