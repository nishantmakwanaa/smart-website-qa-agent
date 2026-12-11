"""Unit tests for config and typed schemas (T03)."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from qa_agent.config import Settings
from qa_agent.schemas import (
    AIStatus,
    AuditCreateRequest,
    AuditReport,
    AuditStatus,
    Finding,
    FindingCategory,
    FindingConfidence,
    Severity,
)


def test_settings_ai_configured_flag() -> None:
    s_empty = Settings(_env_file=None, ai_provider="", ai_model="", ai_api_key="")
    assert s_empty.ai_configured is False

    s_gemini = Settings(
        _env_file=None,
        ai_provider="gemini",
        ai_model="gemini-3-flash",
        ai_api_key="dummy-key",
    )
    assert s_gemini.ai_configured is True

    s_openai_local = Settings(
        _env_file=None,
        ai_provider="openai",
        ai_model="llama3.2",
        ai_base_url="http://localhost:11434/v1",
        ai_api_key="",
    )
    assert s_openai_local.ai_configured is True


def test_audit_create_request_strips_and_rejects_blank() -> None:
    req = AuditCreateRequest(url="  https://example.com  ")
    assert req.url == "https://example.com"

    with pytest.raises(ValidationError):
        AuditCreateRequest(url="   ")


def test_finding_id_pattern_and_report_roundtrip() -> None:
    finding = Finding(
        id="QA-1A2B3C4D",
        check_key="missing_title",
        category=FindingCategory.METADATA,
        severity=Severity.HIGH,
        confidence=FindingConfidence.CONFIRMED,
        title="Missing page title",
        page_url="https://example.com/",
        evidence="<title> element missing",
        suggested_action="Add a descriptive <title> element.",
    )
    report = AuditReport(
        audit_id="audit-123",
        submitted_url="https://example.com",
        normalized_url="https://example.com/",
        status=AuditStatus.COMPLETED,
        started_at=datetime.now(UTC),
        findings=[finding],
        ai_status=AIStatus.DISABLED,
    )
    dumped = report.model_dump_json()
    restored = AuditReport.model_validate_json(dumped)
    assert restored.findings[0].id == "QA-1A2B3C4D"
    assert restored.ai_status == AIStatus.DISABLED

    with pytest.raises(ValidationError):
        Finding(
            id="bad-id",
            check_key="missing_title",
            category=FindingCategory.METADATA,
            severity=Severity.HIGH,
            title="Bad ID",
            page_url="https://example.com/",
            evidence="none",
            suggested_action="fix",
        )
