"""Google GenAI (`google-genai`) structured output adapter."""

from __future__ import annotations

import asyncio

from google import genai
from google.genai import types
from pydantic import ValidationError

from qa_agent.ai.base import AIProviderError, AIValidationError
from qa_agent.config import Settings
from qa_agent.schemas import AIEnrichmentResult


class GeminiAIProvider:
    """Adapter calling Gemini Developer API via official `google-genai` SDK."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.model = settings.ai_model.strip()
        self._client = genai.Client(api_key=settings.ai_api_key.strip())

    @property
    def provider_label(self) -> str:
        return f"gemini:{self.model}"

    async def generate_enrichment(
        self,
        system_prompt: str,
        user_payload: str,
    ) -> AIEnrichmentResult:
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=self.model,
                    contents=user_payload,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        response_mime_type="application/json",
                        response_schema=AIEnrichmentResult,
                        temperature=0.1,
                    ),
                ),
                timeout=self.settings.ai_timeout_seconds,
            )
        except TimeoutError as exc:
            raise AIProviderError(
                f"Gemini request timed out after {self.settings.ai_timeout_seconds}s"
            ) from exc
        except Exception as exc:
            raise AIProviderError(f"Gemini provider call failed: {exc}") from exc

        try:
            if getattr(response, "parsed", None) is not None:
                return AIEnrichmentResult.model_validate(response.parsed)
            raw_text = getattr(response, "text", None)
            if not raw_text:
                raise AIValidationError("Gemini returned empty structured response.")
            return AIEnrichmentResult.model_validate_json(raw_text)
        except ValidationError as exc:
            raise AIValidationError(f"Gemini response failed schema validation: {exc}") from exc
