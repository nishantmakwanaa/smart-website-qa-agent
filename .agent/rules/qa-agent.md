# Smart Website QA Agent rule

All application changes must comply with AGENTS.md. In particular:
- Only crawl public URLs within explicitly permitted scope.
- Enforce strict SSRF protections on every request and redirect.
- Bound crawl depth, page count, concurrency, response bytes, and execution time.
- Normalize URLs carefully; preserve meaningful query parameters while removing fragments.
- Distinguish network failure from HTTP error and browser/runtime error.
- Record evidence (URL, check, observed value, timestamp) for every finding.
- Keep severity rationale consistent and documented.
- Make reports machine-readable and human-readable.
- AI recommendations must refer to finding IDs and evidence; never let model output create a finding without deterministic or manually verified evidence.
- Single-page mode must not accidentally discover or crawl sibling pages.
