"""Deterministic report assembly, deduplication, and safe JSON/HTML export."""

from qa_agent.reporting.builder import (
    build_summary,
    create_finding,
    deduplicate_findings,
    make_finding_id,
)

__all__ = [
    "build_summary",
    "create_finding",
    "deduplicate_findings",
    "make_finding_id",
]
