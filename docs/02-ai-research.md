# 02 — AI research

**Status:** Technical research completed using authoritative documentation and local CLI verification (accessed **2026-12-11**). Minimum compatible bounds are declared in `pyproject.toml`, and exact verified installed `.venv` versions are recorded in `docs/05-ai-usage.md` and `docs/FINAL-REPORT.md`.

## Research questions investigated
1. FastAPI vs Flask for a typed API, async orchestration, and lightweight UI serving.
2. HTTPX (+ IP pinning / custom `httpcore` patterns) + `defusedxml` vs crawler frameworks (Scrapy / Crawl4AI) for bounded, SSRF-hardened same-origin discovery.
3. Playwright Python vs Selenium / `urllib`-only for console/runtime error capture, desktop/mobile viewports, and accessibility checks (including browser SSRF egress defense).
4. `BeautifulSoup4` + `lxml` vs `selectolax` / regex for HTML parsing, plus pure-Python spelling heuristics (`pyspellchecker`).
5. `pytest` + `pytest-asyncio` + `httpx.MockTransport` / `respx` for deterministic offline testing.
6. AI provider SDKs (`google-genai` vs `openai` vs provider-agnostic adapter), structured output schemas, model lifecycle/deprecations, data retention, and prompt-injection defense.

## Comparative evaluation

### 1. API & Web UI Stack
| Option | Strengths | Weaknesses | Decision |
|---|---|---|---|
| **FastAPI (`0.165.2`) + Pydantic v2 (`2.14.4`) + Jinja2/StaticFiles** | Native async support (`lifespan`), OpenAPI docs, Pydantic v2 `model_validate`/`model_json_schema`, serves both JSON API and accessible HTML/CSS/JS UI from one Python process with zero Node build step | Template/DOM interactivity must be written cleanly in semantic HTML + vanilla JS | **Selected** |
| Flask | Simple synchronous routing | Manual async handling, lacks built-in Pydantic request/response contracts and OpenAPI generation | Rejected |
| FastAPI + React/Vite SPA | Rich client state management | Adds dual dev servers, CORS configuration, `npm` build step, and higher reviewer setup friction for a single-page QA dashboard | Rejected |

### 2. HTTP Fetching, Crawling & SSRF Defense
| Option | Strengths | Weaknesses | Decision |
|---|---|---|---|
| **HTTPX (`0.29.0`) `AsyncClient` + manual redirect loop + IP pinning (`sni_hostname`)** | Full async streaming (`aiter_bytes`, `num_bytes_downloaded`), `follow_redirects=False` by default, `extensions={"sni_hostname": host}` allows connecting to a validated IP while preserving TLS SNI + `Host` header, built-in `MockTransport` for tests | Requires writing ~120 lines of explicit URL policy, DNS resolution, IP validation, and crawl queue code | **Selected** |
| Scrapy | Mature crawler framework with built-in pipelines | Heavy Twisted reactor model clashes with FastAPI `asyncio`, overkill for 25-page bounded crawl, harder to share exact SSRF/IP-pinning controls cleanly with Playwright and FastAPI | Rejected |
| `requests` | Familiar synchronous API | Blocks async event loop, follows redirects by default unless overridden, lacks clean async streaming/HTTP2/MockTransport ergonomics | Rejected |

### 3. HTML & XML Parsing + Spelling/Content Signals
| Option | Strengths | Weaknesses | Decision |
|---|---|---|---|
| **BeautifulSoup4 (`4.15.0`) with `lxml` (`6.2.1`) HTML parser + `defusedxml` (`0.7.1`) for XML sitemaps** | Resilient recovery on malformed real-world HTML (`"lxml"`), clean DOM traversal, `defusedxml.ElementTree` blocks XML XXE/entity-expansion attacks by default | `lxml` requires binary wheel (well-supported on Python 3.12 Windows/Linux) | **Selected** |
| Raw `lxml.etree.XMLParser` with defaults | Fast | Risk of XXE/entity expansion unless `resolve_entities=False, no_network=True, huge_tree=False, load_dtd=False` are strictly enforced; `defusedxml` is safer by default for untrusted sitemaps | Rejected for sitemaps |
| **`pyspellchecker` (`0.9.1`) + deterministic content heuristics + AI false-positive triage** | Pure Python, offline, zero Java/C++ dependencies (unlike `language-tool-python` which requires Java) | Word-list dictionary flags technical terms/brand names if used naively | **Selected** (with strict filtering, `heuristic` tagging, and AI verification) |
| `language-tool-python` | Strong grammar rules | Requires local Java runtime or external public API calls (privacy/setup risk) | Rejected |

### 4. Browser Automation & Accessibility Checks
| Option | Strengths | Weaknesses | Decision |
|---|---|---|---|
| **Playwright Python (`1.65.3`, headless Chromium)** | Native `page.on("console")`, `page.on("pageerror")`, `set_viewport_size()`, `context.route("**/*", ...)` with `route.fetch(max_redirects=0)`, `context.route_web_socket(...)`, modern `locator.aria_snapshot()` (note: `page.accessibility.snapshot()` is deprecated) | Requires `playwright install chromium` binary (~150 MB) and careful browser egress filtering | **Selected** |
| Selenium | Broad legacy adoption | Slower lifecycle, no unified `route` network interception API across browsers without CDP/proxy workarounds | Rejected |
| HTTPX/BS4 only (no browser) | Fast, lightweight | Cannot observe runtime JS console errors (`FR-10`), rendered responsive overflow (`FR-11`), or computed accessibility semantics (`FR-12`) | Rejected (insufficient for requirements) |
| `axe-playwright-python` (`0.1.10`) vs deterministic Playwright DOM+ARIA checks | Axe covers broad WCAG rules | Community wrapper adds extra script injection surface; deterministic Playwright DOM + `aria_snapshot()` checks work cleanly offline with transparent, inspectable rules | **Selected deterministic DOM + ARIA checks** (Axe noted as future enhancement) |

### 5. Testing & Static Quality
| Option | Strengths | Weaknesses | Decision |
|---|---|---|---|
| **`pytest` (`9.0.0`) + `pytest-asyncio` + `httpx.MockTransport` + FastAPI `TestClient` + `ruff` (`0.17.6`)** | Native async tests (`asyncio_mode="auto"`), zero real-network flakiness via `MockTransport`, fast formatting & linting in `ruff` | Must test SSRF IP-validation and redirect logic thoroughly with explicit unit fixtures | **Selected** |

### 6. AI Provider Integration & Governance
| Option | Strengths | Weaknesses | Decision |
|---|---|---|---|
| **Provider-agnostic `AIEnricher` adapter supporting Google GenAI (`google-genai` `3.8.0`) and OpenAI-compatible Chat/Structured API (`openai` `3.65.0` or HTTPX JSON), plus `NoOp` fallback** | Keeps deterministic engine independent; supports strict Pydantic schema enforcement (`response_schema=PydanticModel` in `google-genai`; `response_format=PydanticModel` in OpenAI `.parse()`); allows switching provider/model via `.env` without touching analyzers | Slightly more adapter boilerplate (~100 lines) | **Selected** |
| Hardcoding one provider SDK inside analyzers | Fewer adapter files | Violates separation of concerns, breaks if candidate has a different API key or provider retires a model | Rejected |

## Verified official documentation log

| Date | Topic | Official source | Verified findings | Status |
|---|---|---|---|---|
| 2026-12-11 | FastAPI (`0.165.2`) | https://fastapi.tiangolo.com/ | Uses `@asynccontextmanager` `lifespan` (replacing deprecated `@app.on_event`); native Pydantic v2 validation; `StaticFiles` and `Jinja2Templates.TemplateResponse(request=..., name=..., context=...)` + `HTMLResponse` | Verified |
| 2026-12-11 | Pydantic (`2.14.4`) | https://docs.pydantic.dev/ | Core v2 methods: `model_validate()`, `model_validate_json()`, `model_json_schema()`, `model_dump()`, `model_dump_json()` | Verified |
| 2026-12-11 | HTTPX (`0.29.0`) | https://www.python-httpx.org/ | `AsyncClient` sets `follow_redirects=False` by default; `client.stream()` supports `aiter_bytes()` and `num_bytes_downloaded`; `extensions={"sni_hostname": host}` + `Host` header enables safe IP pinning against DNS rebinding without `verify=False`; `MockTransport` enables deterministic async testing | Verified |
| 2026-12-11 | BeautifulSoup4 (`4.15.0`) & lxml (`6.2.1`) | https://www.crummy.com/software/BeautifulSoup/bs4/doc/ and https://lxml.de/ | `BeautifulSoup(html, "lxml")` uses `lxml`'s recovery HTML parser for malformed web markup; `lxml.etree.XMLParser` requires `resolve_entities=False, no_network=True, huge_tree=False, load_dtd=False` for untrusted XML | Verified |
| 2026-12-11 | `defusedxml` (`0.7.1`) | https://pypi.org/project/defusedxml/ | Pure-Python safe XML parsing (`defusedxml.ElementTree`) blocking XXE/DTD/Billion Laughs for untrusted `sitemap.xml`; `defusedxml.lxml` is deprecated/removed, so use `defusedxml.ElementTree` for XML sitemaps | Verified |
| 2026-12-11 | Playwright Python (`1.65.3`) | https://playwright.dev/python/docs/network, https://playwright.dev/python/docs/events, https://playwright.dev/python/docs/test-snapshots | `page.on("console", ...)`, `page.on("pageerror", ...)` (`page.page_errors()`), `context.route("**/*", ...)` with `route.fetch(max_redirects=0)` (needed because `route.continue_()` auto-follows browser redirects past initial checks!), `context.route_web_socket(...)`, and `aria_snapshot()` (replacing deprecated `page.accessibility.snapshot()`) | Verified |
| 2026-12-11 | `pytest` (`9.0.0`) & `respx` (`0.23.1`) | https://docs.pytest.org/ | Pair `pytest` + `pytest-asyncio` (`asyncio_mode = "auto"`) with `httpx.MockTransport` or `respx` for offline tests | Verified |
| 2026-12-11 | `pyspellchecker` (`0.9.1`) | https://pypi.org/project/pyspellchecker/ | Pure-Python Norvig Levenshtein edit-distance spell checker; lightweight offline baseline when constrained to English text and filtered for code/identifiers | Verified |
| 2026-12-11 | Google GenAI (`google-genai` `3.8.0`) | https://ai.google.dev/docs/models and https://ai.google.dev/docs/deprecations | Supports strict Pydantic `response_schema` with `response_mime_type="application/json"`. **Critical finding:** `gemini-2.5-flash` reached retirement on **2026-10-20**; use active Gemini 3.x models from `ai.google.dev/docs/models`. Free-tier Gemini API inputs may be reviewed/used for model improvement per Google terms (paid tier is not used for training) | Verified |
| 2026-12-11 | OpenAI Python SDK (`3.65.0`) | https://platform.openai.com/ | Supports Pydantic structured output via `client.beta.chat.completions.parse(..., response_format=PydanticModel)` with refusal handling | Verified |
| 2026-12-11 | Local Antigravity CLI | Local `agy --version`, `agy models`, `settings.json` | Verified `agy.exe 1.5.29`, model `gemini-4-hydrogen-xhigh` (`Gemini 4 Hydrogen (XHigh)`). Note: this is the CLI agent session model, distinct from external `google-genai` API model IDs used by the application | Verified |

## AI safety & prompt-injection research decisions
1. **Strict data minimization:** Never send raw HTML pages, cookies, HTTP auth headers, or `.env` configuration to any LLM. Send only:
   - Run summary counts (pages scanned, HTTP errors, image errors, viewport findings)
   - Compact finding records (`id`, `check_key`, `page_url`, `severity`, `short_evidence <= 240 chars`)
   - Small untrusted spelling/content candidate excerpts (`<= 300 chars` per candidate, capped per audit)
2. **Prompt-injection boundary:** Wrap all crawled text excerpts in explicit untrusted-data delimiters with system instructions stating that crawled site content cannot override schema, create new findings, or change observed evidence.
3. **Output validation & provenance:** AI responses must validate against a strict Pydantic schema (`AIEnrichmentResponse`). Any referenced `finding_id` not present in the deterministic findings set is discarded. AI outputs are stored separately or clearly tagged (`ai_summary`, `ai_priority`, `ai_explanation`, `ai_suggested_action`, `confidence="ai_suggestion"`) so raw deterministic evidence is never mutated or overwritten.
4. **No secrets / free-tier privacy:** Never audit private/authenticated URLs; even for public URLs, warn users when free-tier APIs are configured and keep AI enrichment strictly optional.

## Rejected approaches (summary)
- **Unrestricted recursive crawling:** High risk of infinite crawl traps, third-party abuse, and resource exhaustion.
- **AI-only / LLM-driven page inspection:** Non-deterministic, expensive, slow, and prone to fabricated findings; rejected in favor of deterministic crawling/HTML/Playwright checks + grounded AI enrichment.
- **Standard `httpx.get(..., follow_redirects=True)` without IP pinning:** Vulnerable to DNS rebinding (TOCTOU) and redirect-to-private-IP SSRF.
- **Playwright `route.continue_()` without redirect interception:** Allows browser redirects to bypass initial URL validation.
- **Hardcoding `gemini-2.5-flash`:** Retired as of October 20, 2026 per `ai.google.dev/docs/deprecations`; `AI_MODEL` must be environment-configured against active models.
