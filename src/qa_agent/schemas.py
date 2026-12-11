"""Pydantic v2 typed contracts for requests, findings, AI enrichment, and reports."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class FindingConfidence(StrEnum):
    CONFIRMED = "confirmed"
    HEURISTIC = "heuristic"
    AI_SUGGESTION = "ai_suggestion"


class FindingCategory(StrEnum):
    LINKS = "links"
    IMAGES = "images"
    METADATA = "metadata"
    HEADINGS = "headings"
    CONTENT = "content"
    CTA = "cta"
    CONSOLE = "console"
    RESPONSIVE = "responsive"
    ACCESSIBILITY = "accessibility"
    CRAWL = "crawl"
    SECURITY = "security"


class AuditStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class AuditScope(StrEnum):
    SITE = "site"
    PAGE = "page"


class AIStatus(StrEnum):
    DISABLED = "disabled"
    COMPLETED = "completed"
    UNAVAILABLE = "unavailable"
    VALIDATION_FAILED = "validation_failed"


class AuditCreateRequest(BaseModel):
    """Input request for starting a website QA audit (site or single-page scope)."""

    url: str = Field(..., min_length=1, max_length=2048)
    scope: AuditScope = AuditScope.SITE
    run_browser_checks: bool = True
    enable_ai: bool = True

    @field_validator("url")
    @classmethod
    def strip_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("URL must not be empty")
        return cleaned


class CTAItem(BaseModel):
    """Detected call-to-action element and destination."""

    text: str
    tag: str
    destination: str | None = None
    destination_type: Literal["link", "form", "script_or_button", "missing"] = "link"
    is_external: bool = False


class PageAuditRecord(BaseModel):
    """Per-page deterministic summary."""

    url: str
    final_url: str | None = None
    status_code: int | None = None
    title: str | None = None
    meta_description: str | None = None
    h1_count: int = 0
    word_count: int = 0
    links_found: int = 0
    images_found: int = 0
    ctas: list[CTAItem] = Field(default_factory=list)
    browser_checked: bool = False
    error: str | None = None


class Finding(BaseModel):
    """Evidence-backed QA finding emitted by deterministic analyzers."""

    id: str = Field(..., pattern=r"^QA-[A-F0-9]{8}$")
    check_key: str
    category: FindingCategory
    severity: Severity
    confidence: FindingConfidence = FindingConfidence.CONFIRMED
    title: str
    page_url: str
    target_url: str | None = None
    evidence: str
    suggested_action: str
    detected_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class SpellingCandidate(BaseModel):
    """Compact untrusted text snippet extracted for optional AI false-positive triage."""

    finding_id: str
    page_url: str
    flagged_tokens: list[str]
    excerpt: str = Field(..., max_length=300)


class AIFindingAnnotation(BaseModel):
    """AI-generated explanation/priority grounded to an existing deterministic finding ID."""

    finding_id: str
    priority_rank: int = Field(..., ge=1, le=500)
    adjusted_severity: Severity | None = None
    impact_explanation: str = Field(..., min_length=1, max_length=600)
    recommended_fix: str = Field(..., min_length=1, max_length=600)


class AIIssueCluster(BaseModel):
    """AI grouping of related deterministic findings."""

    cluster_title: str = Field(..., min_length=1, max_length=160)
    finding_ids: list[str] = Field(..., min_length=1)
    summary: str = Field(..., min_length=1, max_length=600)


class AISpellingAssessment(BaseModel):
    """AI evaluation of a heuristic spelling/content candidate."""

    finding_id: str
    likely_real_issue: bool
    rationale: str = Field(..., min_length=1, max_length=400)


class AIEnrichmentResult(BaseModel):
    """Strict validated schema returned by an AI provider adapter."""

    executive_summary: str = Field(..., min_length=1, max_length=1500)
    top_priorities: list[str] = Field(default_factory=list, max_length=10)
    annotations: list[AIFindingAnnotation] = Field(default_factory=list)
    clusters: list[AIIssueCluster] = Field(default_factory=list)
    spelling_assessments: list[AISpellingAssessment] = Field(default_factory=list)


class AuditSummary(BaseModel):
    """Aggregated counts across an audit run."""

    pages_discovered: int = 0
    pages_audited: int = 0
    pages_failed: int = 0
    browser_pages_checked: int = 0
    total_findings: int = 0
    by_severity: dict[str, int] = Field(default_factory=dict)
    by_category: dict[str, int] = Field(default_factory=dict)
    crawl_truncated: bool = False


class AuditProgress(BaseModel):
    """Live status snapshot while an audit executes."""

    stage: str = "queued"
    message: str = "Audit queued"
    pages_discovered: int = 0
    pages_processed: int = 0


class AuditReport(BaseModel):
    """Complete structured QA report returned by API and exports."""

    audit_id: str
    submitted_url: str
    normalized_url: str
    scope: AuditScope = AuditScope.SITE
    status: AuditStatus
    started_at: datetime
    completed_at: datetime | None = None
    progress: AuditProgress = Field(default_factory=AuditProgress)
    summary: AuditSummary = Field(default_factory=AuditSummary)
    pages: list[PageAuditRecord] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    ai_status: AIStatus = AIStatus.DISABLED
    ai_provider_label: str | None = None
    ai_error: str | None = None
    ai_enrichment: AIEnrichmentResult | None = None
    error: str | None = None


class AuditCreateResponse(BaseModel):
    """Response returned when submitting a new audit."""

    audit_id: str
    scope: AuditScope = AuditScope.SITE
    status: AuditStatus
    normalized_url: str
