"""Shared pytest fixtures."""

from __future__ import annotations

import pytest

from qa_agent.config import Settings


@pytest.fixture
def test_settings() -> Settings:
    """Return isolated Settings without reading user .env side effects."""
    return Settings(
        _env_file=None,
        ai_provider="",
        ai_model="",
        ai_api_key="",
        ai_base_url="",
        max_crawl_pages=5,
        max_crawl_depth=2,
        request_timeout_seconds=5.0,
        max_response_bytes=500_000,
        max_wire_bytes=1_000_000,
        max_redirects=3,
        max_concurrency=2,
        max_browser_pages=3,
    )
