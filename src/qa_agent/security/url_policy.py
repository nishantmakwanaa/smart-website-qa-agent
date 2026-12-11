"""URL normalization, origin comparison, IPv4/IPv6 classification, and DNS SSRF policy."""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
DNSResolver = Callable[[str, int], Awaitable[list[str]]]

_BLOCKED_HOSTNAMES = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "ip6-localhost",
        "ip6-loopback",
        "metadata.google.internal",
        "metadata",
    }
)

_BLOCKED_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".arpa",
    ".home.arpa",
)

# Explicit non-routable / special-purpose networks in addition to ip.is_global
_EXTRA_BLOCKED_V4 = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),  # CGNAT
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),  # Link-local & cloud metadata
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("240.0.0.0/4"),
)

_EXTRA_BLOCKED_V6 = (
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("::ffff:0:0/96"),
    ipaddress.ip_network("64:ff9b::/96"),
    ipaddress.ip_network("100::/64"),
    ipaddress.ip_network("2001::/32"),  # Teredo
    ipaddress.ip_network("2001:db8::/32"),
    ipaddress.ip_network("2002::/16"),  # 6to4
    ipaddress.ip_network("fc00::/7"),  # ULA (includes fd00:ec2::254 AWS metadata)
    ipaddress.ip_network("fe80::/10"),  # Link-local
    ipaddress.ip_network("ff00::/8"),  # Multicast
)

_NUMERIC_OR_HEX_LABEL_RE = re.compile(r"^(0x[0-9a-f]+|[0-9]+)$", re.IGNORECASE)


class UnsafeURLError(Exception):
    """Raised when a URL fails syntactic, scheme, port, or SSRF policy validation."""


@dataclass(frozen=True)
class ValidatedTarget:
    """Normalized URL paired with its canonical origin attributes."""

    normalized_url: str
    scheme: str
    host: str
    port: int
    path_and_query: str
    host_header: str
    is_ip_literal: bool

    @property
    def origin(self) -> tuple[str, str, int]:
        return (self.scheme, self.host, self.port)


def is_public_ip(raw_ip: str | IPAddress) -> bool:
    """Return True iff the IP address (including any embedded IPv4) is globally routable."""
    try:
        ip = ipaddress.ip_address(raw_ip) if isinstance(raw_ip, str) else raw_ip
    except ValueError:
        return False

    # Unwrap IPv4-mapped / 6to4 / Teredo IPv6 addresses so embedded private IPv4 cannot bypass checks
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return is_public_ip(ip.ipv4_mapped)
        if ip.sixtofour is not None and not is_public_ip(ip.sixtofour):
            return False
        if ip.teredo is not None:
            client_v4, server_v4 = ip.teredo
            if not is_public_ip(client_v4) or not is_public_ip(server_v4):
                return False

    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    ):
        return False

    if isinstance(ip, ipaddress.IPv4Address):
        return not any(ip in net for net in _EXTRA_BLOCKED_V4)
    return not any(ip in net for net in _EXTRA_BLOCKED_V6)


def _is_obfuscated_ip_host(host: str) -> bool:
    """Reject integer, hex, octal, or shorthand IPv4 literals (e.g. 2130706433, 127.1)."""
    try:
        ipaddress.ip_address(host)
        return False  # Standard dotted-quad IPv4 or valid IPv6 handled via is_public_ip
    except ValueError:
        pass

    labels = host.split(".")
    # Only treat as obfuscated IP if EVERY label is numeric/hex (avoid blocking 01.example.com)
    return bool(labels) and all(_NUMERIC_OR_HEX_LABEL_RE.match(label) for label in labels)


def _format_host_for_url(host: str) -> str:
    if ":" in host and not host.startswith("["):
        return f"[{host}]"
    return host


def validate_and_normalize_url(
    raw_url: str,
    *,
    allowed_ports: tuple[int, ...] = (80, 443),
) -> ValidatedTarget:
    """Validate URL syntax, scheme, credentials, host, and port; return canonical target."""
    if not isinstance(raw_url, str):
        raise UnsafeURLError("URL must be a string.")

    cleaned = raw_url.strip()
    if not cleaned:
        raise UnsafeURLError("URL must not be empty.")
    if any(ch.isspace() or ord(ch) < 32 for ch in cleaned):
        raise UnsafeURLError("URL contains invalid whitespace or control characters.")

    try:
        parts = urlsplit(cleaned)
    except ValueError as exc:
        raise UnsafeURLError(f"Malformed URL: {exc}") from exc

    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        raise UnsafeURLError(f"Unsupported URL scheme '{parts.scheme}'; only http/https allowed.")

    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise UnsafeURLError("Embedded credentials in URLs are not permitted.")

    raw_host = parts.hostname
    if not raw_host:
        raise UnsafeURLError("URL is missing a valid hostname.")

    try:
        ascii_host = raw_host.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise UnsafeURLError(f"Invalid internationalized hostname: {exc}") from exc

    if not ascii_host:
        raise UnsafeURLError("URL hostname cannot be empty.")

    if ascii_host in _BLOCKED_HOSTNAMES or any(
        ascii_host.endswith(suffix) for suffix in _BLOCKED_SUFFIXES
    ):
        raise UnsafeURLError(f"Blocked internal/local hostname '{ascii_host}'.")

    if _is_obfuscated_ip_host(ascii_host):
        raise UnsafeURLError(
            f"Obfuscated numeric/hex/octal IP hostnames are rejected: {ascii_host}"
        )

    is_ip_literal = False
    try:
        ip_obj: IPAddress | None = ipaddress.ip_address(ascii_host)
    except ValueError:
        ip_obj = None

    if ip_obj is not None:
        is_ip_literal = True
        if not is_public_ip(ip_obj):
            raise UnsafeURLError(f"Blocked non-public IP literal '{ascii_host}'.")
        ascii_host = str(ip_obj)

    try:
        explicit_port = parts.port
    except ValueError as exc:
        raise UnsafeURLError(f"Invalid port in URL: {exc}") from exc

    default_port = 80 if scheme == "http" else 443
    port = explicit_port if explicit_port is not None else default_port
    if port not in allowed_ports:
        raise UnsafeURLError(f"Port {port} is outside allowed ports {allowed_ports}.")

    formatted_host = _format_host_for_url(ascii_host)
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        netloc = formatted_host
    else:
        netloc = f"{formatted_host}:{port}"

    path = parts.path or "/"
    if not path.startswith("/"):
        path = f"/{path}"

    normalized = urlunsplit((scheme, netloc, path, parts.query, ""))
    path_and_query = f"{path}?{parts.query}" if parts.query else path

    return ValidatedTarget(
        normalized_url=normalized,
        scheme=scheme,
        host=ascii_host,
        port=port,
        path_and_query=path_and_query,
        host_header=netloc,
        is_ip_literal=is_ip_literal,
    )


def normalize_url(raw_url: str, *, allowed_ports: tuple[int, ...] = (80, 443)) -> str:
    """Validate and return canonical normalized URL without fragment."""
    return validate_and_normalize_url(raw_url, allowed_ports=allowed_ports).normalized_url


def is_same_origin(
    url_a: str,
    url_b: str,
    *,
    allowed_ports: tuple[int, ...] = (80, 443),
) -> bool:
    """Return True if both URLs share the exact normalized (scheme, host, port) origin."""
    try:
        target_a = validate_and_normalize_url(url_a, allowed_ports=allowed_ports)
        target_b = validate_and_normalize_url(url_b, allowed_ports=allowed_ports)
    except UnsafeURLError:
        return False
    return target_a.origin == target_b.origin


async def default_dns_resolver(host: str, port: int) -> list[str]:
    """Resolve host via system getaddrinfo on the running event loop."""
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses: list[str] = []
    for _family, _type, _proto, _canonname, sockaddr in infos:
        ip_str = str(sockaddr[0]).split("%", 1)[0]
        if ip_str not in addresses:
            addresses.append(ip_str)
    return addresses


async def resolve_and_validate_host(
    target: ValidatedTarget,
    *,
    resolver: DNSResolver | None = None,
) -> list[str]:
    """Resolve DNS for target and assert EVERY returned IP is globally routable."""
    if target.is_ip_literal:
        if not is_public_ip(target.host):
            raise UnsafeURLError(f"Blocked non-public IP literal '{target.host}'.")
        return [target.host]

    resolve_fn = resolver or default_dns_resolver
    try:
        resolved_ips = await resolve_fn(target.host, target.port)
    except OSError as exc:
        raise UnsafeURLError(f"DNS resolution failed for '{target.host}': {exc}") from exc

    if not resolved_ips:
        raise UnsafeURLError(f"DNS resolution returned no addresses for '{target.host}'.")

    validated_ips: list[str] = []
    for raw_ip in resolved_ips:
        clean_ip = raw_ip.split("%", 1)[0]
        if not is_public_ip(clean_ip):
            raise UnsafeURLError(
                f"Host '{target.host}' resolved to blocked non-public IP '{clean_ip}'."
            )
        canonical_ip = str(ipaddress.ip_address(clean_ip))
        if canonical_ip not in validated_ips:
            validated_ips.append(canonical_ip)

    # Prefer IPv4 first when available for broad host compatibility, while keeping all validated
    ipv4s = [ip for ip in validated_ips if "." in ip]
    ipv6s = [ip for ip in validated_ips if ":" in ip]
    return ipv4s + ipv6s
