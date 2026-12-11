# Smart Website QA Agent

AI-assisted website quality auditing prototype for the SPREADME DIGITAL AI Software Engineer practical.

> **Status:** Project scaffold and assessment workflow. Implementation, test results, screenshots, and recordings must be produced and verified during execution. Do not present planned or illustrative evidence as completed work.

## Objective
Accept a website URL and produce an actionable QA report covering URL discovery, broken links/images, metadata, headings, content signals, CTAs, browser errors where practical, responsive behavior, and accessibility. The initial milestone audits a whole site; the mandatory change request adds single-page auditing after the initial version.

## Assessment workflow
1. Read [the assignment](docs/assignment/QA-Spreadme-AI-Software-Engineer-Practical-Assignment.pdf) and [discovery](docs/01-discovery.md).
2. Follow [the implementation plan](docs/03-plan.md) and [task list](docs/04-task-list.md).
3. Use [AGENTS.md](AGENTS.md), [Gemini instructions](GEMINI.md), and [the master prompt](prompts/MASTER-PROMPT.md) with the configured Antigravity CLI.
4. Record real decisions and prompts in [AI usage](docs/05-ai-usage.md) and [execution log](docs/07-execution-log.md).
5. Build and validate the initial whole-site workflow.
6. Before implementing single-page mode, complete [change-request impact analysis](docs/08-change-request.md).
7. Run tests, capture genuine evidence, and complete [the final report](docs/FINAL-REPORT.md).

## Repository map
- `docs/`: discovery, research, planning, tasks, testing, execution, change request, final report.
- `prompts/`: master prompt and reusable task prompts.
- `.agent/`: project rules and workflow instructions.
- `evidence/`: real screenshots, short demo recording, sample report exports, and evidence index.
- `src/`, `tests/`: application and automated tests (to be created during implementation).

## Engineering guardrails
- Treat URLs and crawled pages as untrusted input. Prevent SSRF: block loopback, private, link-local, reserved, and metadata-service IPs; re-check DNS after redirects; limit redirects, response sizes, content types, concurrency, and crawl depth.
- Stay within the submitted origin by default; do not crawl authentication walls or submit forms.
- Use timeouts and bounded retries. Do not let one failing page abort the entire audit.
- Keep deterministic checks separate from AI interpretation. AI recommendations must cite observed evidence and must not invent findings.
- Do not send full page contents or secrets to an AI provider. Minimize and redact inputs.
- Do not commit API keys, cookies, credentials, private URLs, or personal data. Keep `.env` local.
- Never fabricate test results, screenshots, videos, metrics, AI prompts, or debugging stories. Mark pending work as pending.
- Document actual model/provider, version, configuration, and tool usage as observed; do not claim an unverified model capability.

## Proposed initial stack
Use Python + FastAPI for the API, Playwright for browser-based checks, HTTPX/BeautifulSoup for bounded discovery and HTML inspection, Pydantic for schemas, and pytest for tests. Keep the AI provider behind a small adapter so provider/model changes do not affect deterministic auditing. Confirm library compatibility and exact provider availability during research before locking decisions.

## Quick start
Implementation commands will be added after the stack and source structure are verified. See [03-plan.md](docs/03-plan.md).

## Evidence
See [evidence/README.md](evidence/README.md). Only add real artifacts captured from a running build.
