"""Bounded same-origin discovery: robots.txt, defusedxml sitemaps, and BFS crawl."""

from qa_agent.crawler.discovery import (
    DiscoveredPage,
    DiscoveryResult,
    discover_and_fetch_site,
    fetch_single_target_page,
)
from qa_agent.crawler.robots import RobotsPolicy, fetch_robots_policy
from qa_agent.crawler.sitemap import discover_sitemap_urls, parse_sitemap_xml

__all__ = [
    "DiscoveredPage",
    "DiscoveryResult",
    "RobotsPolicy",
    "discover_and_fetch_site",
    "discover_sitemap_urls",
    "fetch_robots_policy",
    "fetch_single_target_page",
    "parse_sitemap_xml",
]
