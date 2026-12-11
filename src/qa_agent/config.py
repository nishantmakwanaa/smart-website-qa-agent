"""Application configuration loaded safely from environment variables or local .env."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime bounds and optional AI provider settings."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # AI provider settings (all optional; deterministic checks always run without AI)
    ai_provider: str = Field(default="", description="Provider key: gemini | openai | ''")
    ai_model: str = Field(default="", description="Model identifier for configured provider")
    ai_api_key: str = Field(default="", description="API key loaded from local environment")
    ai_base_url: str = Field(default="", description="Optional OpenAI-compatible base URL")
    ai_timeout_seconds: float = Field(default=20.0, ge=1.0, le=60.0)
    ai_max_findings_context: int = Field(default=30, ge=1, le=100)
    ai_max_spelling_candidates: int = Field(default=20, ge=0, le=50)

    # Crawl and security bounds
    max_crawl_pages: int = Field(default=25, ge=1, le=100)
    max_crawl_depth: int = Field(default=2, ge=0, le=5)
    request_timeout_seconds: float = Field(default=10.0, ge=1.0, le=30.0)
    max_response_bytes: int = Field(default=2_000_000, ge=10_000, le=10_000_000)
    max_wire_bytes: int = Field(default=4_000_000, ge=10_000, le=20_000_000)
    max_redirects: int = Field(default=5, ge=0, le=10)
    max_concurrency: int = Field(default=4, ge=1, le=10)
    max_link_checks_per_audit: int = Field(default=80, ge=0, le=300)
    max_browser_pages: int = Field(default=5, ge=0, le=15)
    audit_timeout_seconds: float = Field(default=120.0, ge=10.0, le=300.0)
    max_stored_audits: int = Field(default=20, ge=1, le=100)
    allowed_ports: tuple[int, ...] = (80, 443)
    user_agent: str = "SmartWebsiteQAAgent/0.1 (+https://localhost/qa-agent)"

    @property
    def ai_configured(self) -> bool:
        """Return True when an AI provider and credential (or explicit base URL) are configured."""
        provider = self.ai_provider.strip().lower()
        if not provider:
            return False
        if provider == "openai" and self.ai_base_url.strip():
            return bool(self.ai_model.strip())
        return bool(self.ai_api_key.strip() and self.ai_model.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
