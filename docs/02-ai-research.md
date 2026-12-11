# 02 — AI research

**Status:** Research plan; replace pending entries with verified research and links.

## Questions to investigate
1. FastAPI vs Flask for a typed API and validation.
2. HTTPX + BeautifulSoup/lxml vs a crawler framework for bounded same-origin crawling.
3. Playwright for browser console, viewport, and accessibility checks.
4. pytest and HTTP mocking for deterministic tests.
5. AI provider API, structured output, privacy, rate limits, and cost.

## Initial recommendation (not yet a verified research result)
A small FastAPI service, HTTPX/BeautifulSoup for controlled fetch and parsing, Playwright for browser-specific checks, Pydantic report contracts, and pytest. Keep AI behind an adapter and deterministic checks independent.

## Research log
| Date | Topic | Official source | Finding / decision | Status |
|---|---|---|---|---|
| TBD | FastAPI | https://fastapi.tiangolo.com/ | Verify API patterns and version compatibility | Pending |
| TBD | HTTPX | https://www.python-httpx.org/ | Verify async client, timeout, redirect behavior | Pending |
| TBD | Beautiful Soup | https://www.crummy.com/software/BeautifulSoup/bs4/doc/ | Verify parsing API | Pending |
| TBD | Playwright Python | https://playwright.dev/python/ | Verify browser events and viewport APIs | Pending |
| TBD | pytest | https://docs.pytest.org/ | Verify fixtures and async strategy | Pending |
| TBD | AI provider | Provider's official API docs | Verify model ID, structured output, privacy and limits | Pending |

## AI usage research questions
- Can the selected provider return strict JSON matching a Pydantic schema?
- What data retention and training controls apply?
- What are rate limits, timeouts, and failure modes?
- Is a local/no-AI fallback available?
- How will prompts defend against prompt injection embedded in crawled pages?

## Rejected approaches (to be completed with evidence)
Do not claim an option was rejected until compared and documented. Potential candidates include unrestricted recursive crawling, AI-only issue detection, and coupling the crawler directly to one provider.
