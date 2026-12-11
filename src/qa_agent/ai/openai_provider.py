"""OpenAI / OpenAI-compatible structured output adapter."""

from __future__ import annotations

import asyncio

from openai import AsyncOpenAI
from pydantic import ValidationError

from qa_agent.ai.base import AIProviderError, AIValidationError
from qa_agent.config import Settings
from qa_agent.schemas import AIEnrichmentResult


class OpenAIProvider:
    """Adapter calling OpenAI (or compatible base_url) structured outputs."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model = settings.ai_model.strip()
        base_url = settings.ai_base_url.strip() or None
        api_key = settings.ai_api_key.strip() or "local-endpoint"
        self._client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=settings.ai_timeout_seconds,
        )

    @property
    def provider_label(self) -> str:
        return f"openai:{self.model}"

    async def generate_enrichment(
        self,
        system_prompt: str,
        user_payload: str,
    ) -> AIEnrichmentResult:
        try:
            completion = await asyncio.wait_for(
                self._client.beta.chat.completions.parse(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_payload},
                    ],
                    response_format=AIEnrichmentResult,
                    temperature=0.1,
                ),
                timeout=self.settings.ai_timeout_seconds,
            )
        except TimeoutError as exc:
            raise AIProviderError(
                f"OpenAI request timed out after {self.settings.ai_timeout_seconds}s"
            ) from exc
        except Exception as exc:
            raise AIProviderError(f"OpenAI provider call failed: {exc}") from exc

        message = completion.choices[0].message
        if getattr(message, "refusal", None):
            raise AIProviderError(f"Model refused request: {message.refusal}")

        try:
            if getattr(message, "parsed", None) is not None:
                return AIEnrichmentResult.model_validate(message.parsed)
            if message.content:
                return AIEnrichmentResult.model_validate_json(message.content)
            raise AIValidationError("OpenAI response contained no structured content.")
        except ValidationError as exc:
            raise AIValidationError(f"OpenAI response failed schema validation: {exc}") from exc
