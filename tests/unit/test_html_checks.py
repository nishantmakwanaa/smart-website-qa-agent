"""Unit tests for deterministic HTML checks, CTAs, headings, metadata, and spelling (T06)."""

from __future__ import annotations

from qa_agent.analyzers.html_checks import analyze_html_page, analyze_site_metadata_duplicates
from qa_agent.crawler.discovery import DiscoveredPage
from qa_agent.schemas import FindingConfidence, PageAuditRecord
from qa_agent.security.http_client import FetchResult


def _make_page(url: str, html: str, *, status: int = 200) -> DiscoveredPage:
    return DiscoveredPage(
        url=url,
        depth=0,
        fetch_result=FetchResult(
            requested_url=url,
            final_url=url,
            status_code=status,
            headers={"content-type": "text/html"},
            content_type="text/html",
            content=html.encode("utf-8"),
        ),
    )


def test_detects_missing_metadata_headings_broken_img_and_bad_cta() -> None:
    html = """
    <html lang="en">
      <head></head>
      <body>
        <h2>Subheading before H1</h2>
        <img alt="no source" />
        <img src="/logo.png" />
        <a href="#" class="btn-primary">Get Started</a>
        <a href="/about">About Us</a>
        <form action="/subscribe" method="post">
          <button type="submit">Subscribe</button>
        </form>
        <p>Lorem ipsum dolor sit amet, this this has a teh typo inside the the paragraph.</p>
        <code>const undefinedVar = xyzabcfake;</code>
      </body>
    </html>
    """
    analysis = analyze_html_page(_make_page("https://example.com/", html))
    keys = {f.check_key for f in analysis.findings}

    assert "missing_title" in keys
    assert "missing_meta_description" in keys
    assert "missing_h1" in keys
    assert "image_missing_src" in keys
    assert "image_missing_alt" in keys
    assert "cta_without_destination" in keys
    assert "lorem_ipsum" in keys
    assert "repeated_word_typo" in keys
    assert "potential_spelling_issue" in keys

    # Spelling findings must be marked heuristic and exclude <code> blocks
    spelling_findings = [f for f in analysis.findings if f.check_key == "potential_spelling_issue"]
    assert spelling_findings[0].confidence == FindingConfidence.HEURISTIC
    assert "xyzabcfake" not in spelling_findings[0].evidence

    # CTA destinations detected for form and link
    ctas = analysis.page_record.ctas
    assert any(c.text == "Subscribe" and c.destination == "POST https://example.com/subscribe" for c in ctas)
    assert any(c.text == "Get Started" and c.destination_type == "missing" for c in ctas)

    # Image and link resources extracted
    targets = {r.target_url for r in analysis.resources}
    assert "https://example.com/logo.png" in targets
    assert "https://example.com/about" in targets


def test_skips_english_spellcheck_on_non_english_page() -> None:
    html = """
    <html lang="fr">
      <head>
        <title>Bienvenue sur notre plateforme web</title>
        <meta name="description" content="Ceci est une description suffisamment longue pour passer la verification.">
      </head>
      <body>
        <h1>Bonjour tout le monde</h1>
        <p>Voici une page entierement redigee en francais avec plusieurs phrases completes pour tester le comportement.</p>
      </body>
    </html>
    """
    analysis = analyze_html_page(_make_page("https://example.com/fr", html))
    keys = {f.check_key for f in analysis.findings}
    assert "potential_spelling_issue" not in keys


def test_detects_duplicate_titles_and_skipped_heading_levels() -> None:
    html1 = (
        '<html lang="en"><head><title>Shared Site Title</title>'
        '<meta name="description" content="Shared meta description that is long enough for standard verification check.">'
        "</head><body><h1>Main</h1><h3>Skipped</h3><p>" + ("word " * 35) + "</p></body></html>"
    )
    a1 = analyze_html_page(_make_page("https://example.com/p1", html1))
    assert any(f.check_key == "skipped_heading_level" for f in a1.findings)

    rec1 = a1.page_record
    rec2 = PageAuditRecord(
        url="https://example.com/p2",
        final_url="https://example.com/p2",
        status_code=200,
        title="Shared Site Title",
        meta_description=rec1.meta_description,
    )
    dup_findings = analyze_site_metadata_duplicates([rec1, rec2])
    dup_keys = {f.check_key for f in dup_findings}
    assert "duplicate_title" in dup_keys
    assert "duplicate_meta_description" in dup_keys


def test_does_not_flag_repeated_words_across_separate_list_items() -> None:
    html = (
        '<html lang="en"><head><title>Catalog Categories Page</title>'
        '<meta name="description" content="Catalog page meta description with plenty of length for checks.">'
        "</head><body><h1>Categories</h1>"
        "<ul><li>Fiction</li><li>Fiction</li><li>Travel</li></ul>"
        "<p>" + ("reading books online safely " * 10) + "</p></body></html>"
    )
    analysis = analyze_html_page(_make_page("https://example.com/cats", html))
    assert not any(f.check_key == "repeated_word_typo" for f in analysis.findings)
