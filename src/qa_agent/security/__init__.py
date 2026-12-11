"""Security primitives: URL policy, SSRF/DNS-rebinding defenses, and hardened HTTP fetching."""

from qa_agent.security.http_client import (
    FetchError,
    FetchResult,
    PayloadTooLargeError,
    SafeAsyncFetcher,
    UnsupportedContentTypeError,
)
from qa_agent.security.url_policy import (
    UnsafeURLError,
    ValidatedTarget,
    is_public_ip,
    is_same_origin,
    normalize_url,
    resolve_and_validate_host,
    validate_and_normalize_url,
)

__all__ = [
    "FetchError",
    "FetchResult",
    "PayloadTooLargeError",
    "SafeAsyncFetcher",
    "UnsafeURLError",
    "UnsupportedContentTypeError",
    "ValidatedTarget",
    "is_public_ip",
    "is_same_origin",
    "normalize_url",
    "resolve_and_validate_host",
    "validate_and_normalize_url",
]
