"""Safe XML sitemap parsing using defusedxml to defend against XXE and XML bombs."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urljoin

from defusedxml import DefusedXmlException
from defusedxml import ElementTree as DefusedET

from qa_agent.crawler.robots import RobotsPolicy
from qa_agent.security.http_client import XML_OR_TEXT_MIME_TYPES, FetchError, SafeAsyncFetcher
from qa_agent.security.url_policy import (
    UnsafeURLError,
    is_same_origin,
    normalize_url,
    validate_and_normalize_url,
)


@dataclass(frozen=True)
class SitemapParseResult:
    """Parsed URLs and nested sitemap index URLs."""

    page_urls: list[str]
    child_sitemaps: list[str]


def _local_tag_name(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[1].lower()
    return tag.lower()


def parse_sitemap_xml(xml_text: str) -> SitemapParseResult:
    """Parse sitemap or sitemapindex XML using defusedxml without DTD/entity resolution."""
    root = DefusedET.fromstring(xml_text)
    root_name = _local_tag_name(root.tag)

    page_urls: list[str] = []
    child_sitemaps: list[str] = []

    if root_name == "urlset":
        for child in root:
            if _local_tag_name(child.tag) == "url":
                for sub in child:
                    if _local_tag_name(sub.tag) == "loc" and sub.text:
                        loc = sub.text.strip()
                        if loc:
                            page_urls.append(loc)
    elif root_name == "sitemapindex":
        for child in root:
            if _local_tag_name(child.tag) == "sitemap":
                for sub in child:
                    if _local_tag_name(sub.tag) == "loc" and sub.text:
                        loc = sub.text.strip()
                        if loc:
                            child_sitemaps.append(loc)

    return SitemapParseResult(page_urls=page_urls, child_sitemaps=child_sitemaps)


async def discover_sitemap_urls(
    origin_url: str,
    fetcher: SafeAsyncFetcher,
    robots_policy: RobotsPolicy,
    *,
    max_urls: int,
    max_sub_sitemaps: int = 5,
) -> tuple[list[str], list[str]]:
    """Fetch sitemaps safely and return bounded same-origin URLs + warning/limitation notes."""
    notes: list[str] = []
    target = validate_and_normalize_url(
        origin_url, allowed_ports=fetcher.settings.allowed_ports
    )
    default_sitemap = urljoin(f"{target.scheme}://{target.host_header}/", "/sitemap.xml")

    candidate_sitemaps: list[str] = []
    for sm in [*robots_policy.sitemaps, default_sitemap]:
        try:
            sm_norm = normalize_url(sm, allowed_ports=fetcher.settings.allowed_ports)
        except UnsafeURLError:
            continue
        if (
            is_same_origin(sm_norm, origin_url, allowed_ports=fetcher.settings.allowed_ports)
            and sm_norm not in candidate_sitemaps
        ):
            candidate_sitemaps.append(sm_norm)

    discovered: list[str] = []
    seen_sitemaps: set[str] = set()
    queue = list(candidate_sitemaps)

    while queue and len(seen_sitemaps) < max_sub_sitemaps and len(discovered) < max_urls:
        sm_url = queue.pop(0)
        if sm_url in seen_sitemaps:
            continue
        seen_sitemaps.add(sm_url)

        try:
            res = await fetcher.fetch(
                sm_url,
                allowed_mimes=XML_OR_TEXT_MIME_TYPES,
                max_redirects=fetcher.settings.max_redirects,
            )
        except (UnsafeURLError, FetchError, Exception) as exc:
            notes.append(f"Sitemap fetch skipped for {sm_url}: {exc}")
            continue

        if res.status_code != 200:
            continue

        try:
            parsed = parse_sitemap_xml(res.text)
        except DefusedXmlException as exc:
            notes.append(f"Unsafe XML blocked in sitemap {sm_url}: {exc}")
            continue
        except Exception as exc:
            notes.append(f"Invalid XML in sitemap {sm_url}: {exc}")
            continue

        for child_sm in parsed.child_sitemaps:
            try:
                child_norm = normalize_url(child_sm, allowed_ports=fetcher.settings.allowed_ports)
            except UnsafeURLError:
                continue
            if (
                is_same_origin(child_norm, origin_url, allowed_ports=fetcher.settings.allowed_ports)
                and child_norm not in seen_sitemaps
                and child_norm not in queue
            ):
                queue.append(child_norm)

        for raw_page_url in parsed.page_urls:
            if len(discovered) >= max_urls:
                break
            try:
                norm_page = normalize_url(
                    raw_page_url, allowed_ports=fetcher.settings.allowed_ports
                )
            except UnsafeURLError:
                continue
            if not is_same_origin(
                norm_page, origin_url, allowed_ports=fetcher.settings.allowed_ports
            ):
                continue
            if not robots_policy.is_allowed(norm_page):
                continue
            if norm_page not in discovered:
                discovered.append(norm_page)

    return discovered, notes
