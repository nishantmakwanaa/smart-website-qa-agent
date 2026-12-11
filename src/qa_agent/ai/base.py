"""Provider protocol and exceptions for optional AI enrichment."""

from __future__ import annotations

from typing import Protocol

from qa_agent.schemas import AIEnrichmentResult


class AIProviderError(Exception):
    """Raised when an external AI provider call fails or times out."""


class AIValidationError(Exception):
    """Raised when AI output violates the strict schema or finding-ID grounding rules."""


class AIProvider(Protocol):
    """Protocol implemented by concrete LLM provider adapters."""

    @property
    def provider_label(self) -> str: ...

    async def generate_enrichment(
        self,
        system_prompt: str,
        user_payload: str,
    ) -> AIEnrichmentResult: ...
