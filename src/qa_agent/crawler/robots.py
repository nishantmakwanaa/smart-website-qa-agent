"""Safe robots.txt fetching and evaluation."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urljoin
from urllib.robotparser import RobotFileParser

from qa_agent.security.http_client import FetchError, SafeAsyncFetcher
from qa_agent.security.url_policy import UnsafeURLError, validate_and_normalize_url


@dataclass
class RobotsPolicy:
    """Evaluates crawl permissions and sitemap hints from robots.txt."""

    user_agent: str
    parser: RobotFileParser | None = None
    sitemaps: list[str] = field(default_factory=list)
    fetch_note: str | None = None

    def is_allowed(self, url: str) -> bool:
        if self.parser is None:
            return True
        return bool(self.parser.can_fetch(self.user_agent, url))


def parse_robots_txt(content: str, user_agent: str) -> RobotsPolicy:
    """Parse raw robots.txt lines safely without network calls."""
    lines = content.splitlines()
    parser = RobotFileParser()
    parser.parse(lines)

    sitemaps: list[str] = []
    for line in lines:
        stripped = line.split("#", 1)[0].strip()
        if stripped.lower().startswith("sitemap:"):
            candidate = stripped.split(":", 1)[1].strip()
            if candidate and candidate not in sitemaps:
                sitemaps.append(candidate)

    return RobotsPolicy(user_agent=user_agent, parser=parser, sitemaps=sitemaps)


async def fetch_robots_policy(
    base_url: str,
    fetcher: SafeAsyncFetcher,
    user_agent: str,
) -> RobotsPolicy:
    """Fetch /robots.txt for the target origin without failing the audit on 404/network errors."""
    target = validate_and_normalize_url(
        base_url, allowed_ports=fetcher.settings.allowed_ports
    )
    robots_url = urljoin(f"{target.scheme}://{target.host_header}/", "/robots.txt")
    try:
        result = await fetcher.fetch(
            robots_url,
            allowed_mimes=None,
            max_redirects=fetcher.settings.max_redirects,
        )
    except (UnsafeURLError, FetchError, Exception) as exc:
        return RobotsPolicy(
            user_agent=user_agent,
            fetch_note=f"robots.txt fetch skipped ({exc}); proceeding cautiously.",
        )

    if result.status_code == 200:
        return parse_robots_txt(result.text, user_agent)
    if result.status_code in (401, 403):
        parser = RobotFileParser()
        parser.disallow_all = True
        return RobotsPolicy(
            user_agent=user_agent,
            parser=parser,
            fetch_note=f"robots.txt returned HTTP {result.status_code}; crawling disallowed.",
        )
    return RobotsPolicy(
        user_agent=user_agent,
        fetch_note=f"robots.txt returned HTTP {result.status_code}; assuming default allow.",
    )
