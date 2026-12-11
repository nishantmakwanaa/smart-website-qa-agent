# Smart Website QA Agent

AI-assisted, SSRF-hardened website quality auditing prototype built for the **SPREADME DIGITAL AI Software Engineer practical**.

> **Status:** Implemented and tested locally (whole-site MVP, real debugging investigation, mandatory `CR-01` single-page mode, automated unit/security/integration/browser tests, and live evidence captured under `evidence/`).

## Objective
Accept a public `http://` or `https://` URL and produce a structured, evidence-backed QA report covering:
- URL validation, SSRF/DNS-rebinding/redirect protection, `robots.txt` awareness, `defusedxml` sitemap parsing, and bounded same-origin crawling (`site` scope) or strict single-page auditing (`page` scope via `CR-01`).
- Broken links and inaccessible URLs (`HEAD` + bounded `GET` verification).
- Broken or missing images (`src`/`srcset` and `alt` checks).
- `<title>` and `<meta name="description">` checks (including cross-page duplicates).
- `<h1>` count and heading hierarchy (`h1`–`h6` skipped levels/empty headings).
- Cautious spelling and unfinished/placeholder content signals (marked `heuristic`).
- CTA elements (`<button>`, `<input type="submit">`, `<a>` CTAs) and detectable destinations.
- Isolated Playwright Chromium console/runtime error capture, desktop (`1440x900`) & mobile (`390x844`) responsive checks, and deterministic DOM/ARIA accessibility checks.
- Optional schema-validated, evidence-grounded AI classification, prioritization, spelling triage, and executive summary (`google-genai` or OpenAI-compatible endpoint) with automatic fallback to deterministic output.

## Repository map
- `src/qa_agent/`: application code (`security/`, `crawler/`, `analyzers/`, `ai/`, `reporting/`, `orchestrator.py`, `api/`, `templates/`, `static/`).
- `tests/`: automated tests (`unit/`, `security/`, `integration/`, `browser/`).
- `docs/`: [01-discovery.md](docs/01-discovery.md), [02-ai-research.md](docs/02-ai-research.md), [03-plan.md](docs/03-plan.md), [04-task-list.md](docs/04-task-list.md), [05-ai-usage.md](docs/05-ai-usage.md), [06-testing.md](docs/06-testing.md), [07-execution-log.md](docs/07-execution-log.md), [08-change-request.md](docs/08-change-request.md), [FINAL-REPORT.md](docs/FINAL-REPORT.md), and [ASSIGNMENT-SOURCE.md](docs/assignment/ASSIGNMENT-SOURCE.md).
- `prompts/` & `.agent/`: engineering prompts, guardrails, and review workflows.
- `evidence/`: genuine desktop/mobile screenshots, WebM UI recording, sample JSON/HTML reports, and [evidence/README.md](evidence/README.md).

## Quick start (clean Python 3.12+ setup)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install application + dev test tools
pip install --upgrade pip
pip install -e ".[dev]"

# 3. Install headless Chromium for browser checks
python -m playwright install chromium

# 4. Optional: configure environment bounds or AI key locally (never commit .env)
Copy-Item .env.example .env
```

### Run the application
```powershell
.\.venv\Scripts\python.exe -m uvicorn qa_agent.main:app --host 127.0.0.1 --port 8000
```
Open `http://127.0.0.1:8000` in a browser.

### Run static checks and automated tests
```powershell
.\.venv\Scripts\ruff.exe check src tests
.\.venv\Scripts\pytest.exe -v
```

## API overview
- `GET /` — Accessible web dashboard.
- `GET /api/health` — Service readiness, configured bounds, and AI status (`enabled`/`disabled`, no secrets exposed).
- `POST /api/audits` (optional `?wait=true`) — Submit `{ "url": "https://example.com", "scope": "site" | "page", "run_browser_checks": true, "enable_ai": true }`.
- `GET /api/audits/{audit_id}` — Poll live stage progress or fetch completed `AuditReport`.
- `GET /api/audits/{audit_id}/export?format=json|html` — Download JSON or HTML-escaped standalone QA report.

## Optional AI configuration (`.env`)
No external AI API key is configured in this submission; all live runs therefore execute in deterministic mode (`ai_status: "disabled"`), while AI provider adapters, payload minimization, schema validation, and failure fallbacks are verified via mocked tests. To enable optional AI enrichment locally, copy `.env.example` to `.env`:
- **Google Gemini (`google-genai`):** set `AI_PROVIDER=gemini`, `AI_MODEL=<active-model-id>`, `AI_API_KEY=<your-key>`. *(Note: `gemini-2.5-flash` was retired on 2026-10-20; consult `https://ai.google.dev/docs/models` for active model IDs.)*
- **OpenAI / OpenAI-compatible:** set `AI_PROVIDER=openai`, `AI_MODEL=<model>`, `AI_API_KEY=<key>` (and optional `AI_BASE_URL` for compatible endpoints).

## Security & scope guardrails
- Only public `http`/`https` origins without embedded credentials are accepted.
- Every HTTP hop resolves DNS once, blocks loopback/private/link-local/multicast/reserved/CGNAT/cloud-metadata IPs (IPv4 & IPv6), and pins the validated IP via `Host` + TLS `sni_hostname` (`follow_redirects=False`).
- Playwright contexts block WebSockets and route HTTP/HTTPS subresources through the same SSRF-hardened fetcher.
- Compressed & decompressed payload byte caps, MIME allowlists, `defusedxml` sitemap parsing, and UI/export HTML escaping prevent resource exhaustion, XXE, and XSS.
- Crawled text sent to AI is minimized and delimited as untrusted data; AI outputs are schema-validated and rejected if referencing unknown finding IDs.
