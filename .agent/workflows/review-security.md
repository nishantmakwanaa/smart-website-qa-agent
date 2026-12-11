# Security review workflow

Review every URL ingestion and fetch path:
- Scheme allowlist (HTTP/HTTPS only); reject credentials in URLs.
- Resolve DNS and reject loopback, private, link-local, multicast, reserved, and cloud metadata addresses for IPv4 and IPv6.
- Revalidate every redirect target and resolved address; defend against DNS rebinding by pinning/validating the connection destination where the HTTP stack permits.
- Do not trust Host headers, proxies, user-supplied IP literals, or DNS answers.
- Apply strict redirect, timeout, response-byte, decompressed-byte, MIME, page-count, depth, and concurrency limits.
- Avoid fetching non-web protocols, local files, internal admin panels, or metadata endpoints.
- Keep browser automation sandboxed; block private network destinations at browser/network layer too.
- Sanitize rendered text and escape report output.
- Do not execute crawled scripts outside an isolated browser context.
- Verify no credentials or full sensitive page bodies are sent to AI.
Record each review and unresolved risk in docs/06-testing.md.
