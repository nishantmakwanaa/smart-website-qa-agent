"""SSRF-hardened async HTTP fetcher with IP pinning, redirect validation, and byte caps."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urljoin

import httpx

from qa_agent.config import Settings
from qa_agent.security.url_policy import (
    DNSResolver,
    ValidatedTarget,
    resolve_and_validate_host,
    validate_and_normalize_url,
)

HTML_MIME_TYPES = frozenset({"text/html", "application/xhtml+xml"})
XML_OR_TEXT_MIME_TYPES = frozenset(
    {"application/xml", "text/xml", "text/plain", "application/rss+xml"}
)
IMAGE_MIME_PREFIX = "image/"


class FetchError(Exception):
    """Base error for safe HTTP fetching failures."""


class PayloadTooLargeError(FetchError):
    """Raised when response compressed wire bytes or decompressed body exceeds limits."""


class UnsupportedContentTypeError(FetchError):
    """Raised when response Content-Type is not allowed for the requested check."""


@dataclass(frozen=True)
class FetchResult:
    """Result of a validated HTTP fetch."""

    requested_url: str
    final_url: str
    status_code: int
    headers: dict[str, str]
    content_type: str
    content: bytes
    redirect_chain: list[str] = field(default_factory=list)
    pinned_ip: str | None = None

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")


def _extract_mime_type(content_type_header: str | None) -> str:
    if not content_type_header:
        return ""
    return content_type_header.split(";", 1)[0].strip().lower()


def _mime_matches(mime: str, allowed_mimes: frozenset[str] | None, allow_image_prefix: bool) -> bool:
    if allowed_mimes is None and not allow_image_prefix:
        return True
    if not mime:
        return False
    if allowed_mimes and mime in allowed_mimes:
        return True
    return bool(allow_image_prefix and mime.startswith(IMAGE_MIME_PREFIX))


def _build_pinned_url(target: ValidatedTarget, pinned_ip: str) -> str:
    ip_formatted = f"[{pinned_ip}]" if ":" in pinned_ip else pinned_ip
    default_port = 80 if target.scheme == "http" else 443
    netloc = ip_formatted if target.port == default_port else f"{ip_formatted}:{target.port}"
    return f"{target.scheme}://{netloc}{target.path_and_query}"


class SafeAsyncFetcher:
    """Bounded async HTTP client enforcing SSRF, DNS-rebinding, redirect, and size controls."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        resolver: DNSResolver | None = None,
    ) -> None:
        self.settings = settings
        self.transport = transport
        self.resolver = resolver
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> SafeAsyncFetcher:
        self._client = httpx.AsyncClient(
            follow_redirects=False,
            timeout=httpx.Timeout(self.settings.request_timeout_seconds),
            headers={"User-Agent": self.settings.user_agent},
            transport=self.transport,
        )
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            raise RuntimeError("SafeAsyncFetcher must be used as an async context manager.")
        return self._client

    def build_hop_request(
        self,
        client: httpx.AsyncClient,
        method: str,
        target: ValidatedTarget,
        pinned_ip: str,
        extra_headers: dict[str, str] | None = None,
    ) -> httpx.Request:
        """Build an HTTPX Request pinning TCP connect to pinned_ip when using real sockets."""
        headers = {"Host": target.host_header}
        if extra_headers:
            headers.update(extra_headers)

        # Real socket mode pins TCP to the validated IP and passes SNI separately for TLS.
        # Injected mock transports (MockTransport/ASGITransport) match against logical hostname.
        if self.transport is None:
            request_url = _build_pinned_url(target, pinned_ip)
            extensions = {"sni_hostname": target.host} if target.scheme == "https" else {}
            return client.build_request(
                method,
                request_url,
                headers=headers,
                extensions=extensions,
            )

        return client.build_request(method, target.normalized_url, headers=headers)

    async def fetch(
        self,
        url: str,
        *,
        method: str = "GET",
        allowed_mimes: frozenset[str] | None = None,
        allow_image_prefix: bool = False,
        max_redirects: int | None = None,
        read_body: bool = True,
        extra_headers: dict[str, str] | None = None,
    ) -> FetchResult:
        """Fetch a URL safely, validating DNS/IPs and redirect targets at every hop."""
        client = self._get_client()
        redirect_limit = self.settings.max_redirects if max_redirects is None else max_redirects

        current_url = url
        redirect_chain: list[str] = []
        visited_urls: set[str] = set()

        for hop in range(redirect_limit + 1):
            target = validate_and_normalize_url(
                current_url,
                allowed_ports=self.settings.allowed_ports,
            )
            if target.normalized_url in visited_urls:
                raise FetchError(f"Redirect loop detected at {target.normalized_url}")
            visited_urls.add(target.normalized_url)

            validated_ips = await resolve_and_validate_host(target, resolver=self.resolver)
            pinned_ip = validated_ips[0]

            request = self.build_hop_request(
                client,
                method,
                target,
                pinned_ip,
                extra_headers=extra_headers,
            )

            async with client.stream(request.method, request.url, headers=request.headers, extensions=request.extensions) as response:  # noqa: E501
                status_code = response.status_code
                resp_headers = {k.lower(): v for k, v in response.headers.items()}

                if status_code in (301, 302, 303, 307, 308) and "location" in resp_headers:
                    if hop >= redirect_limit:
                        raise FetchError(
                            f"Exceeded max redirects ({redirect_limit}) from {url}"
                        )
                    next_url = urljoin(target.normalized_url, resp_headers["location"])
                    # Validate redirect target syntax/scheme immediately before looping
                    validate_and_normalize_url(
                        next_url,
                        allowed_ports=self.settings.allowed_ports,
                    )
                    redirect_chain.append(target.normalized_url)
                    current_url = next_url
                    if status_code == 303 and method != "HEAD":
                        method = "GET"
                    continue

                content_type = _extract_mime_type(resp_headers.get("content-type"))

                if status_code < 400 and not _mime_matches(
                    content_type, allowed_mimes, allow_image_prefix
                ):
                    raise UnsupportedContentTypeError(
                        f"Disallowed Content-Type '{content_type or 'unknown'}' at {target.normalized_url}"
                    )

                content_length_raw = resp_headers.get("content-length")
                if content_length_raw is not None:
                    try:
                        declared_len = int(content_length_raw)
                    except ValueError:
                        declared_len = -1
                    if declared_len > self.settings.max_wire_bytes:
                        raise PayloadTooLargeError(
                            f"Declared Content-Length {declared_len} exceeds limit {self.settings.max_wire_bytes}"
                        )

                body = b""
                if read_body and method.upper() != "HEAD":
                    chunks: list[bytes] = []
                    decompressed_bytes = 0
                    async for chunk in response.aiter_bytes():
                        if response.num_bytes_downloaded > self.settings.max_wire_bytes:
                            raise PayloadTooLargeError(
                                f"Compressed payload exceeded {self.settings.max_wire_bytes} bytes"
                            )
                        decompressed_bytes += len(chunk)
                        if decompressed_bytes > self.settings.max_response_bytes:
                            raise PayloadTooLargeError(
                                f"Decompressed payload exceeded {self.settings.max_response_bytes} bytes"
                            )
                        chunks.append(chunk)
                    body = b"".join(chunks)

                return FetchResult(
                    requested_url=url,
                    final_url=target.normalized_url,
                    status_code=status_code,
                    headers=resp_headers,
                    content_type=content_type,
                    content=body,
                    redirect_chain=redirect_chain,
                    pinned_ip=pinned_ip,
                )

        raise FetchError(f"Exceeded max redirects ({redirect_limit}) from {url}")
