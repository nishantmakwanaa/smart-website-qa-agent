# 07 — Execution log

Append chronological entries. Record actual actions only.

## 2026-12-11 — Repository preparation
- Created initial repository documentation scaffold through the connected GitHub integration.
- Added project overview, agent guidance, Gemini/Antigravity guidance, workflows, master prompt, discovery/research/review prompts, and initial assessment documents.
- Application source code, test suite, screenshots, demo recording, and sample report have not yet been created or verified.
- Assignment source: candidate-provided SPREADME DIGITAL practical PDF (5 pages). Requirements mapped in docs/01-discovery.md.

## 2026-12-11 16:50 — T01 / T02: Discovery, Official Docs Research, CLI Verification & Planning
- Goal: Complete Discovery, Gap Analysis, Architecture Research, and Detailed Implementation Plan before writing any application code.
- Files changed: `docs/01-discovery.md`, `docs/02-ai-research.md`, `docs/03-plan.md`, `docs/04-task-list.md`, `docs/05-ai-usage.md`, `docs/06-testing.md`, `docs/07-execution-log.md`.
- AI tool/model/config (exact observed values): `agy.exe 1.5.29`, active model `Gemini 4 Hydrogen (XHigh)` (`gemini-4-hydrogen-xhigh`) confirmed in `agy models` and `~/.gemini/antigravity-cli/settings.json`.
- Prompt summary: Inspect repo and docs, execute Discovery phase without coding, verify CLI model/config, validate requirements, identify gaps, research architecture, and produce a detailed plan.
- Candidate review and decisions: Candidate approved the plan (`"ok bro approved start creating"`).
- Commands run: `Get-ChildItem`, `git status`, `git log --reverse --oneline`, `python --version`, `agy --version`, `agy models`.
- Test output: N/A (Discovery phase).

## 2026-12-11 17:15 — T03–T10: Whole-Site MVP Implementation & Real Defect Investigation (`DBG-01`)
- Goal: Build, test, and verify the whole-site MVP (`M1`–`M6`) prior to `CR-01` change-request work, and record one real debugging investigation.
- Files changed: `pyproject.toml`, `src/qa_agent/**`, `tests/**`, `docs/05-ai-usage.md`, `docs/06-testing.md`, `docs/07-execution-log.md`.
- AI tool/model/config (exact observed values): `agy.exe 1.5.29`, `Gemini 4 Hydrogen (XHigh)` (`gemini-4-hydrogen-xhigh`).
- Commands run:
  - `python -m venv .venv; .\.venv\Scripts\python.exe -m pip install -e ".[dev]"` -> exit 0
  - `.\.venv\Scripts\python.exe -m playwright install chromium` -> exit 0 (`Chromium launched: 160.0.8195.19`)
  - `.\.venv\Scripts\ruff.exe check src tests` -> `All checks passed!`
  - `.\.venv\Scripts\pytest.exe -v` -> `57 passed in 5.61s`
- Real Debugging Investigation (`DBG-01`):
  - **Reproduction:** Running `.\.venv\Scripts\pytest.exe -v` during M1/M2 failed 12 tests (`test_rejects_unsafe_or_malformed_urls` for `127.0.0.1`, `[::1]`, `[::ffff:127.0.0.1]`, `169.254.169.254`, `10.0.0.1`, `172.16.5.4`, `192.168.1.1`, `100.64.0.1`, `[fd00:ec2::254]`, `[fe80::1]`, plus `test_detects_broken_links_images_and_bot_blocked_externals`). Every IP-literal SSRF URL silently passed `validate_and_normalize_url()`.
  - **Initial hypothesis:** Either `is_public_ip()` misclassified bracketed IPv6 strings or `urlsplit().hostname` failed on IPv6 literals.
  - **AI assistance & investigation:** Inspected `src/qa_agent/security/url_policy.py`. `test_is_public_ip_edge_cases` passed, proving `is_public_ip()` itself was correct. Reading `validate_and_normalize_url()` revealed `class UnsafeURLError(ValueError)` raised inside `try: ip_obj = ipaddress.ip_address(ascii_host); ... if not is_public_ip(ip_obj): raise UnsafeURLError(...) except ValueError: pass`.
  - **Root cause:** Because `UnsafeURLError` inherited from `ValueError`, `except ValueError: pass` (intended only for non-IP hostnames failing `ipaddress.ip_address()`) caught and swallowed `UnsafeURLError` for every blocked IP literal.
  - **Fix:** Changed `UnsafeURLError` base class to `Exception` and narrowed `try/except ValueError` strictly to `ipaddress.ip_address(ascii_host)` parsing before calling `is_public_ip()`.
  - **Verification:** Re-ran `.\.venv\Scripts\ruff.exe check src tests` and `.\.venv\Scripts\pytest.exe -v`; all 12 previously failing SSRF tests passed immediately (`57 passed in 5.61s`).

## 2026-12-11 17:38 — T11–T13: Mandatory Change Request (`CR-01`), Evidence Capture & Final Verification
- Goal: Complete `docs/08-change-request.md` impact analysis before coding, implement `scope: "site" | "page"` (`CR-01`), capture genuine UI screenshots/video/sample reports, fix any issues observed during visual inspection, and complete `README.md` & `docs/FINAL-REPORT.md`.
- Files changed: `docs/08-change-request.md`, `src/qa_agent/schemas.py`, `src/qa_agent/crawler/__init__.py`, `src/qa_agent/crawler/discovery.py`, `src/qa_agent/orchestrator.py`, `src/qa_agent/api/routes.py`, `src/qa_agent/ai/enricher.py`, `src/qa_agent/reporting/exporter.py`, `src/qa_agent/templates/index.html`, `src/qa_agent/static/app.js`, `src/qa_agent/static/styles.css`, `src/qa_agent/analyzers/html_checks.py`, `tests/integration/test_single_page_mode.py`, `tests/unit/test_html_checks.py`, `README.md`, `evidence/**`, `docs/04-task-list.md`, `docs/05-ai-usage.md`, `docs/06-testing.md`, `docs/07-execution-log.md`, `docs/FINAL-REPORT.md`.
- Commands run:
  - `.\.venv\Scripts\ruff.exe check src tests` -> `All checks passed!`
  - `.\.venv\Scripts\pytest.exe -v` -> `60 passed in 6.01s`
  - Live evidence capture via `uvicorn qa_agent.main:app --host 127.0.0.1 --port 8765` + Playwright Chromium against `https://books.toscrape.com/` (`site` scope) and `https://example.com/` (`page` scope) -> `EVIDENCE_CAPTURE_OK` (`Duration: 34s` including checks).
- Debugging/observations during visual & live inspection:
  - Visual review of initial `mobile-site-audit.png` and `desktop-site-audit.png` revealed table columns squeezing mid-word (`ME/DIU/M`, `acce/ssibil/ity`) and `books.toscrape.com` triggering `repeated_word_typo` (`'Fiction Fiction'`) across separate `<li>` elements joined by `" "`.
  - Fixed CSS `min-width: 780px` + `white-space: nowrap` on ID/Severity/Category columns in `styles.css` & `exporter.py`, and switched `html_checks.py` repeated-word extraction to `get_text("\n", strip=True)` with `[ \t]+` matching so only intra-element repeated words trigger. Re-ran `ruff`, `pytest` (`60 passed`), and re-captured final evidence artifacts.
- Remaining work: None for local assessment submission; candidate reviews and commits finalized changes.

## 2026-12-11 17:45 — Final E2E Live QA, Phase 4 Fixes, Evidence Refresh & GitHub Submission Prep
- Goal: Launch the actual documented FastAPI server (`127.0.0.1:8000`), verify all interactive UI/API/security/responsive flows end-to-end with default settings, fix any issues observed, re-run automated checks, capture final evidence, and audit all docs before commit/push.
- Findings & fixes during live QA:
  1. `git status --ignored` / `src/` listing revealed `src/smart_website_qa_agent.egg-info/` was not excluded by `.gitignore`; added `*.egg-info/` to `.gitignore`.
  2. Server access logs (`uvicorn`) showed `GET /favicon.ico -> 404 Not Found` on browser load; added inline SVG `<link rel="icon">` in `src/qa_agent/templates/index.html` and asserted it in `tests/integration/test_api_and_export.py`.
  3. Mobile table inspection (`390x844`) showed `Issue & Page` still narrowed cleanly inside horizontal scroll; added `min-width: 920px` on `table` and `min-width: 210px` on text columns in `src/qa_agent/static/styles.css`.
- Commands run & verified after fixes:
  - Live `uvicorn qa_agent.main:app --host 127.0.0.1 --port 8000` + Playwright E2E QA script (`E2E_QA_PASS` in 49s): verified `books.toscrape.com` (`site` scope, 25 pages, 5 browser-checked, 66 findings), `example.com` (`page` scope, 1 page, 5 findings), 7 SSRF API `422` rejections, unreachable `.invalid` domain handling, UI filters, JSON/HTML exports, `1440x900` & `390x844` overflow `0px`, keyboard `Tab` nav, `0` UI console/page/asset errors, and `0` `/favicon.ico` 404s.
  - `.\.venv\Scripts\ruff.exe check src tests` -> `All checks passed!` (exit `0`).
  - `.\.venv\Scripts\pytest.exe -v` -> `60 passed in 6.91s` (exit `0`).
  - Live bounded evidence capture (`capture_evidence.py`, `127.0.0.1:8765`) refreshed all screenshots, WebM recording, and sample reports (`EVIDENCE_CAPTURE_OK`).
- Explicit disclosure: No live external AI API key is configured in `.env`; live runs used deterministic mode (`ai_status: "disabled"`), while AI adapters were tested via mocks.
