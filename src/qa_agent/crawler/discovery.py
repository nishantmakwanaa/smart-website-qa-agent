"""Bounded same-origin page discovery combining robots.txt, sitemaps, and BFS crawl."""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

from qa_agent.config import Settings
from qa_agent.crawler.robots import RobotsPolicy, fetch_robots_policy
from qa_agent.crawler.sitemap import discover_sitemap_urls
from qa_agent.security.http_client import (
    HTML_MIME_TYPES,
    FetchError,
    FetchResult,
    SafeAsyncFetcher,
)
from qa_agent.security.url_policy import (
    UnsafeURLError,
    is_same_origin,
    normalize_url,
)

# Extensions that are almost never HTML pages and should not consume crawl budget
_NON_PAGE_EXTENSIONS = frozenset(
    {
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".svg",
        ".ico",
        ".bmp",
        ".avif",
        ".css",
        ".js",
        ".mjs",
        ".map",
        ".json",
        ".xml",
        ".pdf",
        ".zip",
        ".gz",
        ".tar",
        ".mp3",
        ".mp4",
        ".webm",
        ".woff",
        ".woff2",
        ".ttf",
        ".eot",
    }
)


@dataclass
class DiscoveredPage:
    """Fetched page outcome (either HTML content or page-level error)."""

    url: str
    depth: int
    fetch_result: FetchResult | None = None
    error: str | None = None


@dataclass
class DiscoveryResult:
    """All fetched pages plus discovery metadata and limitation notes."""

    canonical_origin_url: str
    pages: list[DiscoveredPage] = field(default_factory=list)
    crawl_truncated: bool = False
    limitations: list[str] = field(default_factory=list)
    robots_disallowed_count: int = 0


def _looks_like_crawlable_page(url: str) -> bool:
    path = urlsplit(url).path
    suffix = PurePosixPath(path).suffix.lower()
    return suffix not in _NON_PAGE_EXTENSIONS


def extract_same_origin_links(
    html_text: str,
    base_url: str,
    origin_url: str,
    *,
    allowed_ports: tuple[int, ...],
) -> list[str]:
    """Extract normalized same-origin page candidate links from HTML."""
    soup = BeautifulSoup(html_text, "lxml")
    results: list[str] = []
    seen: set[str] = set()

    for anchor in soup.find_all("a", href=True):
        raw_href = str(anchor["href"]).strip()
        if not raw_href or raw_href.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
            continue
        joined = urljoin(base_url, raw_href)
        try:
            norm = normalize_url(joined, allowed_ports=allowed_ports)
        except UnsafeURLError:
            continue
        if not is_same_origin(norm, origin_url, allowed_ports=allowed_ports):
            continue
        if not _looks_like_crawlable_page(norm):
            continue
        if norm not in seen:
            seen.add(norm)
            results.append(norm)
    return results


async def _fetch_single_page(
    url: str,
    depth: int,
    fetcher: SafeAsyncFetcher,
    semaphore: asyncio.Semaphore,
) -> DiscoveredPage:
    async with semaphore:
        try:
            res = await fetcher.fetch(
                url,
                allowed_mimes=HTML_MIME_TYPES,
                max_redirects=fetcher.settings.max_redirects,
            )
            return DiscoveredPage(url=res.final_url, depth=depth, fetch_result=res)
        except (UnsafeURLError, FetchError, Exception) as exc:
            return DiscoveredPage(url=url, depth=depth, error=str(exc))


async def fetch_single_target_page(
    submitted_url: str,
    fetcher: SafeAsyncFetcher,
    settings: Settings,
) -> DiscoveryResult:
    """Fetch only the submitted URL in single-page mode without sitemap or sibling crawling."""
    start_norm = normalize_url(submitted_url, allowed_ports=settings.allowed_ports)
    semaphore = asyncio.Semaphore(1)
    page = await _fetch_single_page(start_norm, 0, fetcher, semaphore)
    return DiscoveryResult(
        canonical_origin_url=page.url,
        pages=[page],
        crawl_truncated=False,
        limitations=[
            "Single-page scope active: audited only the submitted URL without sitemap or sibling-page crawling."
        ],
    )


async def discover_and_fetch_site(
    submitted_url: str,
    fetcher: SafeAsyncFetcher,
    settings: Settings,
) -> DiscoveryResult:
    """Run bounded whole-site discovery starting from submitted_url."""
    limitations: list[str] = []
    start_norm = normalize_url(submitted_url, allowed_ports=settings.allowed_ports)

    robots_policy: RobotsPolicy = await fetch_robots_policy(
        start_norm, fetcher, settings.user_agent
    )
    if robots_policy.fetch_note:
        limitations.append(robots_policy.fetch_note)

    if not robots_policy.is_allowed(start_norm):
        limitations.append(f"Crawling disallowed by robots.txt for {start_norm}.")
        return DiscoveryResult(
            canonical_origin_url=start_norm,
            pages=[
                DiscoveredPage(
                    url=start_norm,
                    depth=0,
                    error="Blocked by site robots.txt policy.",
                )
            ],
            limitations=limitations,
            robots_disallowed_count=1,
        )

    semaphore = asyncio.Semaphore(settings.max_concurrency)
    entry_page = await _fetch_single_page(start_norm, 0, fetcher, semaphore)

    canonical_origin = entry_page.url
    if canonical_origin != start_norm and not is_same_origin(
        canonical_origin, start_norm, allowed_ports=settings.allowed_ports
    ):
        # Entry URL redirected to canonical origin (e.g., http -> https or apex -> www)
        robots_policy = await fetch_robots_policy(
            canonical_origin, fetcher, settings.user_agent
        )
        if robots_policy.fetch_note:
            limitations.append(robots_policy.fetch_note)

    pages: list[DiscoveredPage] = [entry_page]
    seen_final_urls: set[str] = {entry_page.url}
    visited: set[str] = {start_norm, canonical_origin}
    queued_set: set[str] = set(visited)
    queue: deque[tuple[str, int]] = deque()
    crawl_truncated = False
    robots_disallowed = 0

    # Seed from entry page links
    if entry_page.fetch_result and entry_page.fetch_result.status_code < 400:
        entry_links = extract_same_origin_links(
            entry_page.fetch_result.text,
            entry_page.url,
            canonical_origin,
            allowed_ports=settings.allowed_ports,
        )
        for link in entry_links:
            if not robots_policy.is_allowed(link):
                robots_disallowed += 1
                continue
            if settings.max_crawl_depth >= 1 and link not in queued_set:
                queued_set.add(link)
                queue.append((link, 1))
            elif settings.max_crawl_depth < 1 and link not in queued_set:
                crawl_truncated = True

    # Seed from sitemap.xml within remaining page budget
    sitemap_urls, sitemap_notes = await discover_sitemap_urls(
        canonical_origin,
        fetcher,
        robots_policy,
        max_urls=settings.max_crawl_pages,
    )
    limitations.extend(sitemap_notes)
    for sm_url in sitemap_urls:
        if sm_url not in queued_set:
            if settings.max_crawl_depth >= 1:
                queued_set.add(sm_url)
                queue.append((sm_url, 1))
            else:
                crawl_truncated = True

    # Bounded BFS crawl
    while queue and len(pages) < settings.max_crawl_pages:
        remaining = settings.max_crawl_pages - len(pages)
        batch: list[tuple[str, int]] = []
        while queue and len(batch) < min(remaining, settings.max_concurrency):
            candidate_url, depth = queue.popleft()
            if candidate_url in visited:
                continue
            visited.add(candidate_url)
            batch.append((candidate_url, depth))

        if not batch:
            continue

        results = await asyncio.gather(
            *[_fetch_single_page(u, d, fetcher, semaphore) for u, d in batch]
        )
        for page in results:
            visited.add(page.url)
            if page.fetch_result is not None and page.url in seen_final_urls:
                continue
            seen_final_urls.add(page.url)
            pages.append(page)
            if page.fetch_result and page.fetch_result.status_code < 400:
                if page.depth < settings.max_crawl_depth:
                    child_links = extract_same_origin_links(
                        page.fetch_result.text,
                        page.url,
                        canonical_origin,
                        allowed_ports=settings.allowed_ports,
                    )
                    for link in child_links:
                        if not robots_policy.is_allowed(link):
                            robots_disallowed += 1
                            continue
                        if link not in visited and link not in queued_set:
                            queued_set.add(link)
                            queue.append((link, page.depth + 1))
                else:
                    # Check if there are deeper links we stopped before following
                    deeper_links = extract_same_origin_links(
                        page.fetch_result.text,
                        page.url,
                        canonical_origin,
                        allowed_ports=settings.allowed_ports,
                    )
                    if any(link not in visited for link in deeper_links):
                        crawl_truncated = True

    if queue:
        crawl_truncated = True

    if crawl_truncated:
        limitations.append(
            f"Crawl bounded by MAX_CRAWL_PAGES={settings.max_crawl_pages} and "
            f"MAX_CRAWL_DEPTH={settings.max_crawl_depth}; additional site pages were not crawled."
        )
    if robots_disallowed:
        limitations.append(
            f"Skipped {robots_disallowed} same-origin URL(s) disallowed by robots.txt."
        )

    return DiscoveryResult(
        canonical_origin_url=canonical_origin,
        pages=pages,
        crawl_truncated=crawl_truncated,
        limitations=limitations,
        robots_disallowed_count=robots_disallowed,
    )
