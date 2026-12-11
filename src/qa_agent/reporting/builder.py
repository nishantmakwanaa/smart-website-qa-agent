"""Deterministic finding ID generation, normalization, deduplication, and summary counts."""

from __future__ import annotations

import hashlib
from collections import Counter

from qa_agent.schemas import (
    AuditSummary,
    Finding,
    FindingCategory,
    FindingConfidence,
    PageAuditRecord,
    Severity,
)

_SEVERITY_ORDER = {
    Severity.CRITICAL: 0,
    Severity.HIGH: 1,
    Severity.MEDIUM: 2,
    Severity.LOW: 3,
    Severity.INFO: 4,
}


def make_finding_id(check_key: str, page_url: str, discriminator: str = "") -> str:
    """Create a deterministic, reproducible QA-XXXXXXXX identifier from finding identity."""
    raw = f"{check_key}|{page_url}|{discriminator}".encode("utf-8", errors="replace")
    digest = hashlib.sha256(raw).hexdigest()[:8].upper()
    return f"QA-{digest}"


def create_finding(
    *,
    check_key: str,
    category: FindingCategory,
    severity: Severity,
    title: str,
    page_url: str,
    evidence: str,
    suggested_action: str,
    confidence: FindingConfidence = FindingConfidence.CONFIRMED,
    target_url: str | None = None,
    discriminator: str = "",
) -> Finding:
    """Build a Finding with deterministic ID and bounded evidence length."""
    cleaned_evidence = " ".join(evidence.split())
    if len(cleaned_evidence) > 400:
        cleaned_evidence = f"{cleaned_evidence[:397]}..."

    return Finding(
        id=make_finding_id(check_key, page_url, discriminator or (target_url or "")),
        check_key=check_key,
        category=category,
        severity=severity,
        confidence=confidence,
        title=title,
        page_url=page_url,
        target_url=target_url,
        evidence=cleaned_evidence,
        suggested_action=suggested_action,
    )


def deduplicate_findings(findings: list[Finding]) -> list[Finding]:
    """Deduplicate findings by ID and sort predictably by severity, category, and page."""
    by_id: dict[str, Finding] = {}
    for item in findings:
        if item.id not in by_id:
            by_id[item.id] = item
    return sorted(
        by_id.values(),
        key=lambda f: (_SEVERITY_ORDER[f.severity], f.category.value, f.page_url, f.id),
    )


def build_summary(
    pages: list[PageAuditRecord],
    findings: list[Finding],
    *,
    crawl_truncated: bool = False,
) -> AuditSummary:
    """Compute summary counts from audited pages and normalized findings."""
    sev_counts = Counter(f.severity.value for f in findings)
    cat_counts = Counter(f.category.value for f in findings)
    pages_failed = sum(
        1 for p in pages if p.error is not None or (p.status_code is not None and p.status_code >= 400)
    )
    browser_checked = sum(1 for p in pages if p.browser_checked)
    return AuditSummary(
        pages_discovered=len(pages),
        pages_audited=len(pages) - pages_failed,
        pages_failed=pages_failed,
        browser_pages_checked=browser_checked,
        total_findings=len(findings),
        by_severity=dict(sev_counts),
        by_category=dict(cat_counts),
        crawl_truncated=crawl_truncated,
    )
