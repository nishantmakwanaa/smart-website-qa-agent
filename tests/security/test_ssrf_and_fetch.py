"""Comprehensive SSRF, DNS-rebinding, redirect, decompression-bomb, and URL policy tests (T04)."""

from __future__ import annotations

import gzip
import socket

import httpx
import pytest

from qa_agent.config import Settings
from qa_agent.security import (
    PayloadTooLargeError,
    SafeAsyncFetcher,
    UnsafeURLError,
    UnsupportedContentTypeError,
    is_public_ip,
    is_same_origin,
    normalize_url,
    resolve_and_validate_host,
    validate_and_normalize_url,
)
from qa_agent.security.http_client import HTML_MIME_TYPES


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "   ",
        "ftp://example.com/file",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "https://user:pass@example.com/",
        "https://admin@example.com/",
        "http://localhost/admin",
        "http://localhost./admin",
        "http://sub.localhost/test",
        "http://printer.local/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://127.0.0.1/",
        "http://127.0.0.1:8080/",
        "http://[::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://[::ffff:169.254.169.254]/latest/meta-data/",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/",
        "http://172.16.5.4/",
        "http://192.168.1.1/",
        "http://100.64.0.1/",
        "http://[fd00:ec2::254]/latest/meta-data/",
        "http://[fe80::1]/",
        "http://2130706433/",
        "http://0x7f000001/",
        "http://0177.0.0.1/",
        "http://127.1/",
        "https://example.com:8443/path",
        "https://example.com/\nheader-injection",
    ],
)
def test_rejects_unsafe_or_malformed_urls(bad_url: str) -> None:
    with pytest.raises(UnsafeURLError):
        validate_and_normalize_url(bad_url)


def test_normalizes_valid_public_urls_preserving_query_and_dropping_fragment() -> None:
    assert (
        normalize_url("HTTPS://Example.COM:443/docs?page=2&sort=asc#section")
        == "https://example.com/docs?page=2&sort=asc"
    )
    assert normalize_url("http://example.com:80") == "http://example.com/"
    assert normalize_url("https://01.example.com/path") == "https://01.example.com/path"
    assert is_same_origin("https://example.com/a", "https://example.com:443/b?x=1") is True
    assert is_same_origin("https://example.com/a", "http://example.com/a") is False
    assert is_same_origin("https://example.com/a", "https://www.example.com/a") is False


def test_is_public_ip_edge_cases() -> None:
    assert is_public_ip("93.184.216.34") is True
    assert is_public_ip("2606:2800:220:1:248:1893:25c8:1946") is True
    assert is_public_ip("127.0.0.1") is False
    assert is_public_ip("169.254.169.254") is False
    assert is_public_ip("::ffff:10.0.0.1") is False
    assert is_public_ip("2002:7f00:0001::") is False  # 6to4 embedding 127.0.0.1


async def test_dns_validation_rejects_mixed_public_and_private_records() -> None:
    target = validate_and_normalize_url("https://rebind.example.com/")

    async def mixed_resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34", "127.0.0.1"]

    with pytest.raises(UnsafeURLError, match="non-public IP"):
        await resolve_and_validate_host(target, resolver=mixed_resolver)


async def test_dns_failure_raises_unsafe_url_error() -> None:
    target = validate_and_normalize_url("https://missing.example.com/")

    async def failing_resolver(_host: str, _port: int) -> list[str]:
        raise socket.gaierror("Name or service not known")

    with pytest.raises(UnsafeURLError, match="DNS resolution failed"):
        await resolve_and_validate_host(target, resolver=failing_resolver)


async def test_real_network_request_pins_ip_and_sets_sni_hostname(
    test_settings: Settings,
) -> None:
    fetcher = SafeAsyncFetcher(test_settings)
    async with httpx.AsyncClient() as client:
        target = validate_and_normalize_url("https://example.com/hello?a=1")
        req = fetcher.build_hop_request(client, "GET", target, "93.184.216.34")
        assert str(req.url) == "https://93.184.216.34/hello?a=1"
        assert req.headers["Host"] == "example.com"
        assert req.extensions["sni_hostname"] == "example.com"


async def test_blocks_redirect_to_private_ip_and_metadata(test_settings: Settings) -> None:
    async def resolver(host: str, _port: int) -> list[str]:
        if host == "public.example.com":
            return ["93.184.216.34"]
        if host == "internal-alias.example.com":
            return ["169.254.169.254"]
        return ["93.184.216.34"]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/to-loopback":
            return httpx.Response(302, headers={"Location": "http://127.0.0.1/admin"})
        if request.url.path == "/to-rebound":
            return httpx.Response(302, headers={"Location": "https://internal-alias.example.com/"})
        return httpx.Response(200, text="ok", headers={"Content-Type": "text/html"})

    transport = httpx.MockTransport(handler)
    async with SafeAsyncFetcher(test_settings, transport=transport, resolver=resolver) as fetcher:
        with pytest.raises(UnsafeURLError):
            await fetcher.fetch("https://public.example.com/to-loopback")

        with pytest.raises(UnsafeURLError, match="non-public IP"):
            await fetcher.fetch("https://public.example.com/to-rebound")


async def test_blocks_dns_rebinding_across_redirect(test_settings: Settings) -> None:
    lookups = 0

    async def rebinding_resolver(_host: str, _port: int) -> list[str]:
        nonlocal lookups
        lookups += 1
        # First lookup returns public IP; second lookup (redirect hop) rebinds to loopback
        return ["93.184.216.34"] if lookups == 1 else ["127.0.0.1"]

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "https://rebind.example.com/step2"})

    transport = httpx.MockTransport(handler)
    async with SafeAsyncFetcher(
        test_settings, transport=transport, resolver=rebinding_resolver
    ) as fetcher:
        with pytest.raises(UnsafeURLError, match="127.0.0.1"):
            await fetcher.fetch("https://rebind.example.com/step1")


async def test_blocks_decompression_bomb_and_disallowed_mime(test_settings: Settings) -> None:
    async def resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34"]

    small_settings = test_settings.model_copy(
        update={"max_response_bytes": 10_000, "max_wire_bytes": 100_000}
    )
    # 50 KB of zeros gzips down to <1 KB on the wire, testing decompressed bomb check
    huge_compressed = gzip.compress(b"A" * 50_000)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/bomb":
            return httpx.Response(
                200,
                content=huge_compressed,
                headers={"Content-Type": "text/html", "Content-Encoding": "gzip"},
            )
        if request.url.path == "/binary":
            return httpx.Response(
                200,
                content=b"\x00\x01\x02",
                headers={"Content-Type": "application/octet-stream"},
            )
        return httpx.Response(200, text="<p>ok</p>", headers={"Content-Type": "text/html"})

    transport = httpx.MockTransport(handler)
    async with SafeAsyncFetcher(small_settings, transport=transport, resolver=resolver) as fetcher:
        with pytest.raises(PayloadTooLargeError, match="Decompressed payload"):
            await fetcher.fetch("https://example.com/bomb", allowed_mimes=HTML_MIME_TYPES)

        with pytest.raises(UnsupportedContentTypeError):
            await fetcher.fetch("https://example.com/binary", allowed_mimes=HTML_MIME_TYPES)
