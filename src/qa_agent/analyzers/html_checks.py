"""Deterministic HTML analyzers: metadata, headings, images, CTAs, links, and cautious spelling."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from spellchecker import SpellChecker

from qa_agent.crawler.discovery import DiscoveredPage
from qa_agent.reporting.builder import create_finding
from qa_agent.schemas import (
    CTAItem,
    Finding,
    FindingCategory,
    FindingConfidence,
    PageAuditRecord,
    Severity,
    SpellingCandidate,
)
from qa_agent.security.url_policy import is_same_origin

_CTA_TEXT_PATTERNS = (
    "get started",
    "sign up",
    "signup",
    "register",
    "subscribe",
    "contact",
    "book",
    "buy",
    "order",
    "request",
    "demo",
    "trial",
    "download",
    "join",
    "learn more",
    "start",
    "apply",
    "submit",
)
_CTA_CLASS_HINTS = ("cta", "btn", "button", "action", "primary")
_PLACEHOLDER_PATTERNS: list[tuple[str, re.Pattern[str], Severity, FindingConfidence]] = [
    (
        "lorem_ipsum",
        re.compile(r"\blorem\s+ipsum\b", re.IGNORECASE),
        Severity.MEDIUM,
        FindingConfidence.CONFIRMED,
    ),
    (
        "unresolved_template_marker",
        re.compile(r"(\{\{[^{}]{1,40}\}\}|\bunder construction\b|\bcoming soon\b)", re.IGNORECASE),
        Severity.MEDIUM,
        FindingConfidence.HEURISTIC,
    ),
    (
        "todo_marker",
        re.compile(r"\b(TODO|FIXME|TBD)\b"),
        Severity.LOW,
        FindingConfidence.HEURISTIC,
    ),
]
_REPEATED_WORD_RE = re.compile(r"\b([a-z]{2,15})[ \t]+\1\b", re.IGNORECASE)
_LOWERCASE_WORD_RE = re.compile(r"\b[a-z]{4,24}\b")

# Common modern web/tech/brand terms to avoid naive dictionary noise
_TECH_ALLOWLIST = frozenset(
    {
        "analytics",
        "api",
        "apis",
        "app",
        "apps",
        "async",
        "auth",
        "autoplay",
        "backend",
        "blog",
        "blogs",
        "browsers",
        "changelog",
        "chatbot",
        "checkbox",
        "cli",
        "config",
        "cookie",
        "cookies",
        "crawler",
        "crawling",
        "cybersecurity",
        "dashboard",
        "dashboards",
        "dataset",
        "datasets",
        "debugging",
        "dropdown",
        "ecommerce",
        "ecosystem",
        "emails",
        "endpoints",
        "favicon",
        "footer",
        "frontend",
        "fullstack",
        "github",
        "graphql",
        "headless",
        "homepage",
        "hostname",
        "html",
        "http",
        "https",
        "iframe",
        "inline",
        "integrations",
        "javascript",
        "json",
        "linkedin",
        "localhost",
        "login",
        "logout",
        "markup",
        "metadata",
        "microservice",
        "microservices",
        "middleware",
        "modal",
        "navbar",
        "newsletter",
        "oauth",
        "offline",
        "onboarding",
        "online",
        "openapi",
        "paginated",
        "pagination",
        "payload",
        "payloads",
        "pdf",
        "pdfs",
        "permalink",
        "placeholder",
        "playwright",
        "plugin",
        "plugins",
        "popover",
        "pricing",
        "readme",
        "realtime",
        "redirect",
        "redirects",
        "repo",
        "repos",
        "responsive",
        "roadmap",
        "robots",
        "runtime",
        "saas",
        "scalable",
        "screenshot",
        "screenshots",
        "scroll",
        "seo",
        "signup",
        "sitemap",
        "sitemaps",
        "subpage",
        "subpages",
        "tech",
        "tooltip",
        "ui",
        "unauthenticated",
        "url",
        "urls",
        "username",
        "ux",
        "validator",
        "viewport",
        "viewports",
        "web",
        "webhook",
        "webhooks",
        "website",
        "websites",
        "workflow",
        "workflows",
        "yaml",
    }
)


@lru_cache(maxsize=1)
def _get_spellchecker() -> SpellChecker:
    spell = SpellChecker(language="en")
    spell.word_frequency.load_words(list(_TECH_ALLOWLIST))
    return spell


@dataclass(frozen=True)
class ExtractedResourceRef:
    """Link or image destination extracted from a page for reachability checking."""

    page_url: str
    target_url: str
    resource_type: Literal["link", "image"]
    anchor_text: str = ""


@dataclass
class HTMLPageAnalysis:
    """Deterministic analysis output for one crawled HTML page."""

    page_record: PageAuditRecord
    findings: list[Finding] = field(default_factory=list)
    resources: list[ExtractedResourceRef] = field(default_factory=list)
    spelling_candidates: list[SpellingCandidate] = field(default_factory=list)


def _clean_text(node: Tag | None) -> str:
    if node is None:
        return ""
    return " ".join(node.get_text(" ", strip=True).split())


def _is_cta_element(tag: Tag, text: str) -> bool:
    if tag.name == "button":
        return True
    if tag.name == "input" and str(tag.get("type", "")).lower() in ("submit", "button"):
        return True
    if tag.name == "a":
        role = str(tag.get("role", "")).lower()
        if role == "button":
            return True
        classes = " ".join(tag.get("class") or []).lower()
        elem_id = str(tag.get("id", "")).lower()
        if any(hint in classes or hint in elem_id for hint in _CTA_CLASS_HINTS):
            return True
        lowered = text.lower()
        if any(phrase in lowered for phrase in _CTA_TEXT_PATTERNS):
            return True
    return False


def _detect_ctas(soup: BeautifulSoup, page_url: str) -> tuple[list[CTAItem], list[Finding]]:
    ctas: list[CTAItem] = []
    findings: list[Finding] = []
    seen_keys: set[tuple[str, str, str | None]] = set()

    for tag in soup.find_all(["a", "button", "input"]):
        if tag.name == "input":
            label = str(tag.get("value") or tag.get("aria-label") or "").strip()
        else:
            label = _clean_text(tag) or str(tag.get("aria-label") or "").strip()
            if not label:
                img = tag.find("img")
                if img is not None:
                    label = str(img.get("alt") or "").strip()

        if not _is_cta_element(tag, label):
            continue

        destination: str | None = None
        dest_type: Literal["link", "form", "script_or_button", "missing"] = "missing"
        is_external = False

        if tag.name == "a":
            href = str(tag.get("href") or "").strip()
            if not href or href == "#" or href.lower().startswith("javascript:"):
                dest_type = "missing"
                findings.append(
                    create_finding(
                        check_key="cta_without_destination",
                        category=FindingCategory.CTA,
                        severity=Severity.MEDIUM,
                        title="CTA link has missing or non-navigable destination",
                        page_url=page_url,
                        evidence=f"CTA '{label or '[unlabeled]'}' has href='{href or ''}'",
                        suggested_action="Point the CTA link to a real destination URL or use a semantic <button>.",
                        discriminator=f"{label}|{href}",
                    )
                )
            else:
                destination = urljoin(page_url, href)
                dest_type = "link"
                if destination.startswith(("http://", "https://")):
                    is_external = not is_same_origin(destination, page_url)
        else:
            btn_type = str(tag.get("type") or "submit").lower()
            form = tag.find_parent("form")
            if form is not None:
                action = str(form.get("action") or "").strip()
                method = str(form.get("method") or "GET").upper()
                resolved_action = urljoin(page_url, action) if action else page_url
                destination = f"{method} {resolved_action}"
                dest_type = "form"
            elif btn_type == "button" or tag.get("onclick") or tag.get("data-action"):
                dest_type = "script_or_button"
                destination = "client-side script handler"
            else:
                dest_type = "missing"
                findings.append(
                    create_finding(
                        check_key="cta_without_destination",
                        category=FindingCategory.CTA,
                        severity=Severity.LOW,
                        title="Button CTA has no associated form or detectable handler",
                        page_url=page_url,
                        evidence=f"<{tag.name}> CTA '{label or '[unlabeled]'}' lacks form or action.",
                        suggested_action="Associate submit buttons with a <form> or verify interactive behavior.",
                        discriminator=f"btn|{label}",
                    )
                )

        if not label:
            findings.append(
                create_finding(
                    check_key="cta_missing_label",
                    category=FindingCategory.CTA,
                    severity=Severity.MEDIUM,
                    title="CTA element has no visible or accessible text label",
                    page_url=page_url,
                    evidence=f"<{tag.name}> CTA destination='{destination or 'none'}' has empty label.",
                    suggested_action="Add clear visible text or aria-label to the CTA element.",
                    discriminator=f"empty_cta|{tag.name}|{destination}",
                )
            )

        dedup_key = (tag.name, label, destination)
        if dedup_key not in seen_keys and len(ctas) < 25:
            seen_keys.add(dedup_key)
            ctas.append(
                CTAItem(
                    text=label or "[unlabeled]",
                    tag=tag.name,
                    destination=destination,
                    destination_type=dest_type,
                    is_external=is_external,
                )
            )

    return ctas, findings


def _check_headings(soup: BeautifulSoup, page_url: str) -> tuple[int, list[Finding]]:
    findings: list[Finding] = []
    headings = soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])
    h1_tags = [h for h in headings if h.name == "h1"]
    h1_count = len(h1_tags)

    if h1_count == 0:
        findings.append(
            create_finding(
                check_key="missing_h1",
                category=FindingCategory.HEADINGS,
                severity=Severity.HIGH,
                title="Page is missing an H1 heading",
                page_url=page_url,
                evidence="Found 0 <h1> elements on page.",
                suggested_action="Add one clear <h1> heading describing the primary topic of the page.",
            )
        )
    elif h1_count > 1:
        sample = ", ".join(_clean_text(h)[:40] for h in h1_tags[:3])
        findings.append(
            create_finding(
                check_key="multiple_h1",
                category=FindingCategory.HEADINGS,
                severity=Severity.MEDIUM,
                title="Page has multiple H1 headings",
                page_url=page_url,
                evidence=f"Found {h1_count} <h1> elements ({sample}).",
                suggested_action="Keep a single primary <h1> per page and demote secondary headings to <h2>.",
            )
        )

    prev_level: int | None = None
    for idx, heading in enumerate(headings):
        level = int(heading.name[1])
        text = _clean_text(heading)
        if not text:
            img = heading.find("img")
            if img is None or not str(img.get("alt") or "").strip():
                findings.append(
                    create_finding(
                        check_key="empty_heading",
                        category=FindingCategory.HEADINGS,
                        severity=Severity.LOW,
                        title=f"Empty <{heading.name}> heading",
                        page_url=page_url,
                        evidence=f"Heading #{idx + 1} (<{heading.name}>) contains no text.",
                        suggested_action="Remove empty heading tags or provide meaningful heading text.",
                        discriminator=f"{heading.name}|{idx}",
                    )
                )
        if prev_level is not None and level - prev_level > 1:
            findings.append(
                create_finding(
                    check_key="skipped_heading_level",
                    category=FindingCategory.HEADINGS,
                    severity=Severity.LOW,
                    title="Heading hierarchy skips a level",
                    page_url=page_url,
                    evidence=f"Heading jumped from H{prev_level} to H{level} ('{text[:60]}').",
                    suggested_action=f"Use <h{prev_level + 1}> instead of <h{level}> to preserve semantic order.",
                    discriminator=f"{prev_level}->{level}|{idx}",
                )
            )
        prev_level = level

    return h1_count, findings


def _check_content_and_spelling(
    soup: BeautifulSoup,
    page_url: str,
) -> tuple[int, list[Finding], list[SpellingCandidate]]:
    findings: list[Finding] = []
    candidates: list[SpellingCandidate] = []

    html_tag = soup.find("html")
    lang_attr = str(html_tag.get("lang") or "").strip().lower() if html_tag else ""
    is_english_or_unspecified = not lang_attr or lang_attr.startswith("en")

    # Work on a cloned text extraction without non-prose containers
    text_root = soup.body if soup.body is not None else soup
    stripped_soup = BeautifulSoup(str(text_root), "lxml")
    for non_prose in stripped_soup.find_all(
        ["script", "style", "noscript", "template", "svg", "code", "pre", "kbd", "samp"]
    ):
        non_prose.decompose()

    raw_text_lines = stripped_soup.get_text("\n", strip=True)
    visible_text = " ".join(raw_text_lines.split())
    words = re.findall(r"\b\w+\b", visible_text)
    word_count = len(words)

    if word_count < 30:
        findings.append(
            create_finding(
                check_key="thin_page_content",
                category=FindingCategory.CONTENT,
                severity=Severity.LOW,
                confidence=FindingConfidence.HEURISTIC,
                title="Page has very little visible text content",
                page_url=page_url,
                evidence=f"Extracted {word_count} visible words after excluding scripts/styles.",
                suggested_action="Verify whether the page is incomplete or relies entirely on client-side JS rendering.",
            )
        )

    for key, pattern, sev, conf in _PLACEHOLDER_PATTERNS:
        match = pattern.search(visible_text)
        if match:
            start = max(0, match.start() - 40)
            end = min(len(visible_text), match.end() + 40)
            excerpt = visible_text[start:end]
            findings.append(
                create_finding(
                    check_key=key,
                    category=FindingCategory.CONTENT,
                    severity=sev,
                    confidence=conf,
                    title="Placeholder or unfinished text detected",
                    page_url=page_url,
                    evidence=f"Matched '{match.group(0)}' in excerpt: '{excerpt}'",
                    suggested_action="Replace placeholder or template tokens with production copy.",
                    discriminator=match.group(0).lower(),
                )
            )

    rep_match = _REPEATED_WORD_RE.search(raw_text_lines)
    if rep_match:
        findings.append(
            create_finding(
                check_key="repeated_word_typo",
                category=FindingCategory.CONTENT,
                severity=Severity.LOW,
                confidence=FindingConfidence.CONFIRMED,
                title="Repeated consecutive word detected",
                page_url=page_url,
                evidence=f"Found repeated word '{rep_match.group(0)}'.",
                suggested_action="Remove the duplicate word.",
                discriminator=rep_match.group(0).lower(),
            )
        )

    if is_english_or_unspecified and word_count >= 15:
        spell = _get_spellchecker()
        # Only inspect lowercase tokens from plain prose sentences (skip capitalized proper nouns)
        raw_tokens = re.findall(r"\b[A-Za-z0-9_-]+\b", visible_text)
        lowercase_candidates = [
            tok
            for tok in raw_tokens
            if _LOWERCASE_WORD_RE.fullmatch(tok) and tok not in _TECH_ALLOWLIST
        ]
        # Limit scanned words to keep large pages fast and avoid spam
        unknown = spell.unknown(lowercase_candidates[:1500])
        flagged_tokens: list[str] = []
        for tok in lowercase_candidates:
            if tok in unknown and tok not in flagged_tokens:
                correction = spell.correction(tok)
                if correction and correction != tok:
                    flagged_tokens.append(tok)
                if len(flagged_tokens) >= 5:
                    break

        if flagged_tokens:
            first_tok = flagged_tokens[0]
            idx = visible_text.lower().find(first_tok)
            start = max(0, idx - 60)
            end = min(len(visible_text), idx + 180)
            excerpt = visible_text[start:end][:300]
            suggestions = ", ".join(
                f"{t} -> {spell.correction(t)}" for t in flagged_tokens
            )
            finding = create_finding(
                check_key="potential_spelling_issue",
                category=FindingCategory.CONTENT,
                severity=Severity.LOW,
                confidence=FindingConfidence.HEURISTIC,
                title="Potential spelling issues detected (heuristic)",
                page_url=page_url,
                evidence=f"Flagged lowercase tokens: {suggestions}. Excerpt: '{excerpt}'",
                suggested_action="Review flagged words manually; technical or brand terms may be false positives.",
                discriminator="|".join(flagged_tokens),
            )
            findings.append(finding)
            candidates.append(
                SpellingCandidate(
                    finding_id=finding.id,
                    page_url=page_url,
                    flagged_tokens=flagged_tokens,
                    excerpt=excerpt,
                )
            )

    return word_count, findings, candidates


def analyze_html_page(page: DiscoveredPage) -> HTMLPageAnalysis:
    """Run all deterministic HTML checks on a single fetched page."""
    findings: list[Finding] = []
    resources: list[ExtractedResourceRef] = []

    if page.error is not None or page.fetch_result is None:
        findings.append(
            create_finding(
                check_key="page_fetch_failed",
                category=FindingCategory.LINKS,
                severity=Severity.HIGH,
                title="Page could not be fetched",
                page_url=page.url,
                evidence=page.error or "No HTTP response returned.",
                suggested_action="Verify server availability, DNS, TLS certificate, and response size limits.",
            )
        )
        return HTMLPageAnalysis(
            page_record=PageAuditRecord(url=page.url, error=page.error or "Fetch failed"),
            findings=findings,
        )

    res = page.fetch_result
    page_url = res.final_url

    if res.status_code >= 400:
        sev = Severity.HIGH if res.status_code >= 500 or page.depth == 0 else Severity.MEDIUM
        findings.append(
            create_finding(
                check_key="page_http_error",
                category=FindingCategory.LINKS,
                severity=sev,
                title=f"Page returned HTTP {res.status_code}",
                page_url=page_url,
                evidence=f"GET {page_url} returned status {res.status_code}.",
                suggested_action="Fix the broken route, server error, or remove links pointing to this URL.",
                discriminator=str(res.status_code),
            )
        )
        return HTMLPageAnalysis(
            page_record=PageAuditRecord(
                url=page.url,
                final_url=res.final_url,
                status_code=res.status_code,
                error=f"HTTP {res.status_code}",
            ),
            findings=findings,
        )

    soup = BeautifulSoup(res.text, "lxml")

    # Title check (FR-06)
    title_tag = soup.find("title")
    title_text = _clean_text(title_tag)
    if not title_text:
        findings.append(
            create_finding(
                check_key="missing_title",
                category=FindingCategory.METADATA,
                severity=Severity.HIGH,
                title="Missing or empty <title> element",
                page_url=page_url,
                evidence="<title> tag is absent or empty.",
                suggested_action="Add a concise, unique <title> element (recommended 15-60 characters).",
            )
        )
    elif len(title_text) < 10 or len(title_text) > 65:
        findings.append(
            create_finding(
                check_key="suboptimal_title_length",
                category=FindingCategory.METADATA,
                severity=Severity.LOW,
                title="Page <title> length outside typical range",
                page_url=page_url,
                evidence=f"<title> length is {len(title_text)} chars: '{title_text[:80]}'",
                suggested_action="Aim for a clear title between 10 and 65 characters.",
                discriminator=str(len(title_text)),
            )
        )

    # Meta description check (FR-06)
    meta_desc_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.IGNORECASE)})
    meta_desc = str(meta_desc_tag.get("content") or "").strip() if meta_desc_tag else ""
    if not meta_desc:
        findings.append(
            create_finding(
                check_key="missing_meta_description",
                category=FindingCategory.METADATA,
                severity=Severity.MEDIUM,
                title="Missing or empty meta description",
                page_url=page_url,
                evidence='<meta name="description"> is absent or has empty content.',
                suggested_action="Add a concise meta description (50-160 characters) summarizing the page.",
            )
        )
    elif len(meta_desc) < 50 or len(meta_desc) > 160:
        findings.append(
            create_finding(
                check_key="suboptimal_meta_description_length",
                category=FindingCategory.METADATA,
                severity=Severity.LOW,
                title="Meta description length outside typical range",
                page_url=page_url,
                evidence=f"Meta description length is {len(meta_desc)} chars.",
                suggested_action="Adjust meta description length to roughly 50-160 characters.",
                discriminator=str(len(meta_desc)),
            )
        )

    # Headings check (FR-07)
    h1_count, heading_findings = _check_headings(soup, page_url)
    findings.extend(heading_findings)

    # Images extraction & attribute checks (FR-05)
    img_tags = soup.find_all("img")
    for idx, img in enumerate(img_tags):
        raw_src = str(img.get("src") or img.get("data-src") or "").strip()
        srcset = str(img.get("srcset") or "").strip()
        if not raw_src and not srcset:
            findings.append(
                create_finding(
                    check_key="image_missing_src",
                    category=FindingCategory.IMAGES,
                    severity=Severity.HIGH,
                    title="<img> element has no src or srcset",
                    page_url=page_url,
                    evidence=f"Image #{idx + 1} has empty src/data-src/srcset.",
                    suggested_action="Provide a valid image URL in src or remove the broken <img> element.",
                    discriminator=str(idx),
                )
            )
        elif raw_src and not raw_src.lower().startswith("data:"):
            resolved_img = urljoin(page_url, raw_src)
            if resolved_img.startswith(("http://", "https://")):
                resources.append(
                    ExtractedResourceRef(
                        page_url=page_url,
                        target_url=resolved_img,
                        resource_type="image",
                    )
                )

        if not img.has_attr("alt"):
            findings.append(
                create_finding(
                    check_key="image_missing_alt",
                    category=FindingCategory.ACCESSIBILITY,
                    severity=Severity.MEDIUM,
                    title="<img> element missing alt attribute",
                    page_url=page_url,
                    target_url=urljoin(page_url, raw_src) if raw_src else None,
                    evidence=f"<img> src='{raw_src or '[none]'}' omits the alt attribute.",
                    suggested_action='Add descriptive alt text, or alt="" if the image is purely decorative.',
                    discriminator=f"alt|{raw_src or idx}",
                )
            )

    # Links extraction (FR-04)
    anchors = soup.find_all("a", href=True)
    for anchor in anchors:
        raw_href = str(anchor["href"]).strip()
        if not raw_href or raw_href.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
            continue
        resolved = urljoin(page_url, raw_href)
        if resolved.startswith(("http://", "https://")):
            resources.append(
                ExtractedResourceRef(
                    page_url=page_url,
                    target_url=resolved,
                    resource_type="link",
                    anchor_text=_clean_text(anchor)[:60],
                )
            )

    # CTA detection (FR-09)
    ctas, cta_findings = _detect_ctas(soup, page_url)
    findings.extend(cta_findings)

    # Content & cautious spelling signals (FR-08)
    word_count, content_findings, spelling_candidates = _check_content_and_spelling(soup, page_url)
    findings.extend(content_findings)

    record = PageAuditRecord(
        url=page.url,
        final_url=res.final_url,
        status_code=res.status_code,
        title=title_text or None,
        meta_description=meta_desc or None,
        h1_count=h1_count,
        word_count=word_count,
        links_found=len(anchors),
        images_found=len(img_tags),
        ctas=ctas,
    )
    return HTMLPageAnalysis(
        page_record=record,
        findings=findings,
        resources=resources,
        spelling_candidates=spelling_candidates,
    )


def analyze_site_metadata_duplicates(records: list[PageAuditRecord]) -> list[Finding]:
    """Emit site-wide findings when multiple audited pages share identical title/meta description."""
    findings: list[Finding] = []
    title_map: dict[str, list[str]] = {}
    meta_map: dict[str, list[str]] = {}

    for rec in records:
        if rec.status_code and rec.status_code >= 400:
            continue
        if rec.title:
            title_map.setdefault(rec.title, []).append(rec.final_url or rec.url)
        if rec.meta_description:
            meta_map.setdefault(rec.meta_description, []).append(rec.final_url or rec.url)

    for title_val, urls in title_map.items():
        if len(urls) > 1:
            findings.append(
                create_finding(
                    check_key="duplicate_title",
                    category=FindingCategory.METADATA,
                    severity=Severity.MEDIUM,
                    title="Duplicate <title> across multiple pages",
                    page_url=urls[0],
                    evidence=f"Title '{title_val[:60]}' is shared by {len(urls)} pages: {', '.join(urls[:4])}",
                    suggested_action="Write a distinct <title> for each unique page.",
                    discriminator=title_val[:40],
                )
            )

    for meta_val, urls in meta_map.items():
        if len(urls) > 1:
            findings.append(
                create_finding(
                    check_key="duplicate_meta_description",
                    category=FindingCategory.METADATA,
                    severity=Severity.LOW,
                    title="Duplicate meta description across multiple pages",
                    page_url=urls[0],
                    evidence=f"Meta description '{meta_val[:60]}' is shared by {len(urls)} pages.",
                    suggested_action="Provide page-specific meta descriptions.",
                    discriminator=meta_val[:40],
                )
            )

    return findings
